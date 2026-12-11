// Shows a map package with the app's own style, as the phone does.
//
// Address parameters (all but `map` optional), each a file name of the served folder or a full address:
//   ?map=luxembourg.pmtiles          the region map
//   &world=world.pmtiles             the light world map drawn under it
//   &relief=luxembourg.relief.pmtiles    elevation tiles, drawn as hillshade
//   &contours=luxembourg.contours.pmtiles  contour lines (see `compose`)
//   &panel=0                         hides the form (for screenshots)
// The view is kept in the address after `#` (zoom/latitude/longitude).
import * as maplibregl from './node_modules/maplibre-gl/dist/maplibre-gl.mjs';

const params = new URLSearchParams(location.search);
const KEYS = ['map', 'world', 'relief', 'contours'];
const message = document.getElementById('message');
const fail = (text) => { message.textContent += text + '\n'; };

const fileAddress = (name) => new URL(name.includes('/') ? name : 'maps/' + name, location.href).href;
const pmtilesAddress = (name) => 'pmtiles://' + fileAddress(name);

// The same composition as MapStyle.compose in the app (app/src/main/kotlin/ostie/app/MapStyle.kt):
// the template describes one source, `base`; the world map and the region map each get their own
// copy of its layers, region on top; the hillshade goes under the region's water.
//
// Contours: the file becomes the source `contours` (vector tiles, one layer `contours` with
// `ele` and `index`). Its layers are the app's `contours-layers.json`, kept beside style.json
// because the app copies every layer of style.json onto each map file. They go just above the
// hillshade, under the region's water, roads and names (docs/formats/contours-file.md in OSTIE).
const SHADE_BELOW = 'water';
// Night (D-77): `?theme=night` or `?theme=red` puts the colours of style/night.json over the day ones, as
// MapNight.kt does in the app. Red night is the same colours turned into reds of the same lightness.
const toRed = (value) => {
  if (typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value)) {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(value.slice(i, i + 2), 16));
    const red = Math.min(255, Math.floor(255 * ((0.3 * r + 0.59 * g + 0.11 * b) / 255) ** 0.75));
    return `#${red.toString(16).padStart(2, '0')}0000`;
  }
  return Array.isArray(value) ? value.map(toRed) : value;
};
function recolour(layers, night, theme) {
  for (const layer of layers) {
    const paint = layer.paint;
    if (!paint) continue;
    Object.assign(paint, night[layer.id] || {});
    if (theme === 'red') for (const key of Object.keys(paint)) if (key.endsWith('-color')) paint[key] = toRed(paint[key]);
  }
}

function compose(template, contourLayers, { world, map, relief, contours }, night, theme) {
  template = structuredClone(template);
  contourLayers = structuredClone(contourLayers);
  if (night && theme) {
    recolour(template.layers, night, theme);
    recolour(contourLayers, night, theme);
  }
  const hill = night && theme ? night._hillshade : null;
  const style = structuredClone(template);
  const sources = {};
  const layers = template.layers.filter((layer) => !layer.source);
  for (const [name, file] of [['world', world], ['region', map]]) {
    if (!file) continue;
    sources[name] = { ...template.sources.base, url: pmtilesAddress(file) };
    for (const layer of template.layers) {
      if (layer.source !== 'base') continue;
      if (relief && name === 'region' && layer.id === SHADE_BELOW) {
        sources.relief = { type: 'raster-dem', url: pmtilesAddress(relief), encoding: 'terrarium', tileSize: 256 };
        layers.push({
          id: 'relief-hillshade', type: 'hillshade', source: 'relief',
          paint: {
            'hillshade-exaggeration': hill ? hill.exaggeration : 0.35,
            'hillshade-shadow-color': hill ? (theme === 'red' ? toRed(hill.shadow) : hill.shadow) : '#473B24',
            'hillshade-highlight-color': hill ? (theme === 'red' ? toRed(hill.highlight) : hill.highlight) : '#FFFFFF',
          },
        });
      }
      if (contours && name === 'region' && layer.id === SHADE_BELOW) {
        sources.contours = { type: 'vector', url: pmtilesAddress(contours) };
        layers.push(...contourLayers);
      }
      layers.push({ ...layer, id: `${name}-${layer.id}`, source: name });
    }
  }
  // The app reads the fonts from its assets; here they are the copy in viewer/style/fonts.
  style.glyphs = new URL('style/fonts/', location.href).href + '{fontstack}/{range}.pbf';
  return { ...style, sources, layers };
}

async function fillForm() {
  const names = await fetch('maps/').then((r) => (r.ok ? r.json() : [])).catch(() => []);
  for (const key of KEYS) {
    const select = document.forms.panel.elements[key];
    const chosen = params.get(key) || '';
    const options = new Set(['', chosen, ...names]);
    for (const name of options) select.add(new Option(name || '(none)', name, false, name === chosen));
  }
  if (params.get('panel') === '0') document.forms.panel.hidden = true;
}

async function show() {
  const chosen = Object.fromEntries(KEYS.map((key) => [key, params.get(key)]));
  if (!chosen.map) { fail('Choose a map file.'); return; }

  const protocol = new pmtiles.Protocol();
  maplibregl.addProtocol('pmtiles', protocol.tile);
  const header = await new pmtiles.PMTiles(fileAddress(chosen.map)).getHeader();
  // Tile type 1 is vector tiles. The app draws maps made of images as one plain layer; not done here.
  if (header.tileType !== 1) { fail(`${chosen.map} does not hold vector tiles: this page cannot show it.`); return; }

  const template = await fetch('style/style.json').then((r) => r.json());
  const contourLayers = (await fetch('style/contours-layers.json').then((r) => r.json())).layers;
  const theme = ['night', 'red'].includes(params.get('theme')) ? params.get('theme') : null;
  const night = theme ? await fetch('style/night.json').then((r) => r.json()) : null;
  const map = new maplibregl.Map({
    container: 'map',
    style: compose(template, contourLayers, chosen, night, theme),
    bounds: [header.minLon, header.minLat, header.maxLon, header.maxLat],
    hash: true,
    // Read by the screenshot script.
    canvasContextAttributes: { preserveDrawingBuffer: true },
  });
  map.addControl(new maplibregl.NavigationControl());
  map.addControl(new maplibregl.ScaleControl());
  map.on('error', (event) => fail(event.error?.message || String(event.error)));
  const position = () => {
    const c = map.getCenter();
    document.getElementById('position').textContent = `zoom ${map.getZoom().toFixed(1)} · ${c.lat.toFixed(4)}, ${c.lng.toFixed(4)}`;
  };
  map.on('move', position);
  position();
  window.ostieMap = map;
}

fillForm();
show().catch((error) => fail(error.message));
