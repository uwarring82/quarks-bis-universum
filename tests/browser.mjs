// Aufruf: node tests/browser.mjs http://localhost:8000/
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
const require = createRequire(process.env.PLAYWRIGHT_BASIS || import.meta.url);
const { chromium } = require('playwright');
const base = new URL(process.argv[2] || 'http://localhost:8000/');
if (!base.pathname.endsWith('/')) base.pathname += '/';
const browser = await chromium.launch({ headless:true, ...(process.env.CHROMIUM ? {executablePath:process.env.CHROMIUM} : {}) });
const errors = [];
const foreign = [];
const pages = new Set(['index.html','skalen.html','zeitreise.html','erzaehler.html','ueber.html']);
try {
  const context = await browser.newContext({serviceWorkers:'block'});
  await context.route('**/*', route => {
    if (new URL(route.request().url()).origin !== base.origin) {
      foreign.push(route.request().url());
      return route.abort();
    }
    return route.continue();
  });
  const newPage = async () => { const p = await context.newPage(); p.on('pageerror', e => errors.push(e.message)); return p; };
  const page = await newPage();
  await page.goto(new URL('skalen.html',base).href);
  for (const href of await page.locator('a[href^="skala-"]').evaluateAll(nodes => nodes.map(n=>n.getAttribute('href')))) pages.add(href);
  assert.equal(pages.size,34,'Alle 29 Skalen müssen auffindbar sein');
  const sizes = [[1180,820],[820,1180],[390,844],[320,640]];
  await Promise.all(sizes.map(async ([width,height]) => {
    const p = await newPage();
    await p.setViewportSize({width,height});
    for (const colorScheme of ['light','dark']) {
      await p.emulateMedia({colorScheme});
      for (const name of pages) {
        await p.goto(new URL(name,base).href, {waitUntil:'load'});
        const m = await p.evaluate(() => ({
          iframes: document.querySelectorAll('iframe').length,
          overflow: document.documentElement.scrollWidth - innerWidth,
          targets: document.querySelectorAll('button, nav a, header a, footer a, .primary, .ruler a, .ways a').length,
          low: [...document.querySelectorAll('button, nav a, header a, footer a, .primary, .ruler a, .ways a')].filter(e => e.offsetParent).map(e => [e.textContent, e.getBoundingClientRect().height]).filter(x => x[1] < 44),
          cut: [...document.querySelectorAll('.video-stage')].filter(e => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1).length
        }));
        assert.equal(m.iframes,0,`${name}: iframe vor Klick`);
        assert.ok(m.overflow <= 0,`${name}: Überlauf bei ${width}`);
        assert.ok(m.targets > 5,`${name}: keine Bedienelemente gefunden`);
        assert.deepEqual(m.low,[],`${name}: Ziel zu niedrig bei ${width}`);
        assert.equal(m.cut,0,`${name}: Videofeld abgeschnitten bei ${width}`);
      }
    }
    await p.waitForTimeout(500);
    await p.close();
  }));
  assert.deepEqual(foreign,[],'Fremde Anfragen vor Zustimmung');
  assert.deepEqual(errors,[],'JavaScript-Fehler');
  await context.close();

  const playback = await browser.newContext({serviceWorkers:'block'});
  const requests=[];
  await playback.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === base.origin) return route.continue();
    requests.push(url.href);
    if (url.origin === 'https://www.youtube-nocookie.com') return route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><html lang="de"><title>Testplayer</title><p>Lokaler Testplayer</p></html>'});
    return route.abort();
  });
  const p = await playback.newPage();
  p.on('pageerror',e=>errors.push(e.message));
  await p.goto(new URL('skala-m18.html',base).href);
  const boxes = p.locator('[data-video]');
  const expected = async box => `https://www.youtube-nocookie.com/embed/${await box.getAttribute('data-video')}?autoplay=1&rel=0&hl=de` + ((await box.getAttribute('data-cc'))==='1'?'&cc_load_policy=1&cc_lang_pref=de':'');
  const first=boxes.nth(0), second=boxes.nth(1);
  const url=await expected(first);
  await Promise.all([p.waitForRequest(url),first.locator('.load-video').click()]);
  assert.equal(await first.locator('iframe').getAttribute('src'),url);
  assert.equal(await first.locator('iframe').getAttribute('referrerpolicy'),'strict-origin-when-cross-origin');
  assert.equal(await p.evaluate(()=>document.activeElement.tagName),'IFRAME');
  assert.deepEqual(requests,[url]);
  await first.locator('.close-video').click();
  assert.equal(await p.locator('iframe').count(),0);
  assert.ok(await first.locator('.placeholder').isVisible());
  assert.ok(await first.locator('.load-video').evaluate(n=>n===document.activeElement));
  await first.locator('.load-video').click();
  const secondUrl=await expected(second);
  await Promise.all([p.waitForRequest(secondUrl),second.locator('.load-video').click()]);
  assert.equal(await p.locator('iframe').count(),1);
  assert.equal(await second.locator('iframe').getAttribute('src'),secondUrl);
  assert.ok(await first.locator('.placeholder').isVisible());
  await second.locator('.close-video').click();
  await playback.close();

  const nojs=await browser.newContext({javaScriptEnabled:false,serviceWorkers:'block'});
  await nojs.route('**/*',route=>{
    if(new URL(route.request().url()).origin!==base.origin){foreign.push(route.request().url());return route.abort();}
    return route.continue();
  });
  const plain=await nojs.newPage();
  await plain.goto(new URL('skala-m18.html',base).href);
  assert.ok(await plain.getByRole('link',{name:'Bei YouTube ansehen',exact:true}).first().isVisible());
  assert.equal(await plain.locator('.load-video:visible').count(),0);
  assert.deepEqual(foreign,[]);
  assert.deepEqual(errors,[]);
  await nojs.close();
  console.log(`${pages.size} Seiten, vier Größen, hell/dunkel, Videosteuerung und Betrieb ohne JavaScript: OK`);
} catch (error) {
  console.error(error);
  process.exitCode=1;
} finally {
  await browser.close();
}
