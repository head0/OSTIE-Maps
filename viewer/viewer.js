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
function compose(template, contourLayers, { world, map, relief, contours }) {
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
            'hillshade-exaggeration': 0.35,
            'hillshade-shadow-color': '#473B24',
            'hillshade-highlight-color': '#FFFFFF',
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
  const map = new maplibregl.Map({
    container: 'map',
    style: compose(template, contourLayers, chosen),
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
