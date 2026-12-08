#!/usr/bin/env node
// Opens map files in the viewer with a headless browser, checks each one draws, saves pictures.
//
// Usage: node viewer/screenshot.js MAPS_FOLDER OUT_FOLDER FILE.pmtiles[,RELIEF[,CONTOURS]]... [--view ZOOM/LAT/LON]...
//   Without --view, one picture of the whole file. Pictures are named FILE-ZOOM.png.
// Fails if the page logs an error or if a picture shows nothing but the background colour.
// Requires Playwright with Chromium (`npm install playwright && npx playwright install chromium`).
const { spawn } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
const { chromium } = require('playwright');

const PORT = 8766;
const BACKGROUND = [0xf2, 0xef, 0xe9]; // the style's background colour
const MIN_DRAWN = 0.02; // share of pixels that must differ from the background

async function main() {
  const args = process.argv.slice(2);
  const views = [];
  const plain = [];
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--view') views.push(args[++i]);
    else plain.push(args[i]);
  }
  const [mapsFolder, outFolder, ...files] = plain;
  if (!files.length) throw new Error('Usage: screenshot.js MAPS_FOLDER OUT_FOLDER FILE.pmtiles... [--view ZOOM/LAT/LON]');
  fs.mkdirSync(outFolder, { recursive: true });

  const server = spawn('python3', [path.join(__dirname, 'serve.py'), mapsFolder, '--port', String(PORT)]);
  await new Promise((resolve, reject) => {
    server.stdout.once('data', resolve);
    server.stderr.once('data', (data) => reject(new Error(String(data))));
    server.once('exit', (code) => reject(new Error(`serve.py stopped (${code})`)));
  });

  const browser = await chromium.launch();
  let failed = false;
  try {
    for (const file of files) {
      const [map, relief, contours] = file.split(',');
      for (const view of views.length ? views : [null]) {
        const page = await browser.newPage({ viewport: { width: 1000, height: 800 }, deviceScaleFactor: 2 });
        const errors = [];
        page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
        page.on('pageerror', (e) => errors.push(e.message));
        page.on('requestfailed', (r) => errors.push(`${r.url()} ${r.failure()?.errorText}`));
        const query = new URLSearchParams({ map, panel: '0' });
        if (relief) query.set('relief', relief);
        if (contours) query.set('contours', contours);
        await page.goto(`http://127.0.0.1:${PORT}/?${query}${view ? '#' + view : ''}`);
        const message = () => document.getElementById('message').textContent.trim();
        // Either the map has drawn everything, or the page has said why it cannot.
        await page.waitForFunction(
          () => (window.ostieMap?.loaded() && window.ostieMap.areTilesLoaded()) || document.getElementById('message').textContent.trim(),
          null, { timeout: 60000 });
        const hasMap = await page.evaluate(() => Boolean(window.ostieMap));
        if (hasMap) await page.evaluate(() => new Promise((resolve) => window.ostieMap.once('idle', resolve) && window.ostieMap.triggerRepaint()));
        const shown = await page.evaluate(message);
        if (shown) errors.push(shown);
        const drawn = !hasMap ? 0 : await page.evaluate((background) => {
          const gl = window.ostieMap.getCanvas().getContext('webgl2');
          const pixels = new Uint8Array(gl.drawingBufferWidth * gl.drawingBufferHeight * 4);
          gl.readPixels(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
          let different = 0;
          for (let i = 0; i < pixels.length; i += 4) {
            if (Math.abs(pixels[i] - background[0]) + Math.abs(pixels[i + 1] - background[1]) + Math.abs(pixels[i + 2] - background[2]) > 12) different++;
          }
          return different / (pixels.length / 4);
        }, BACKGROUND);
        const name = `${path.basename(map, '.pmtiles')}-${view ? 'z' + view.split('/')[0] : 'whole'}.png`;
        await page.screenshot({ path: path.join(outFolder, name) });
        const ok = errors.length === 0 && drawn >= MIN_DRAWN;
        console.log(`${ok ? 'ok    ' : 'FAILED'} ${name}: ${(drawn * 100).toFixed(1)} % of the pixels drawn${errors.length ? '\n  ' + errors.join('\n  ') : ''}`);
        failed ||= !ok;
        await page.close();
      }
    }
  } finally {
    await browser.close();
    server.kill();
  }
  if (failed) process.exit(1);
}

main().catch((error) => { console.error(error.message); process.exit(1); });
