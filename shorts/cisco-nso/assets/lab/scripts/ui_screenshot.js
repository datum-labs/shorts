// Log into NSO's web UI through the public URL and screenshot the device list.
// Runs in the mermaid-cli image (Chromium + Puppeteer): see README. Env: HOST, NSO_PW. Output dir: /data.
// The password comes from the environment and is never written anywhere; screenshots show the page only (no URL bar).
const puppeteer = require('/home/mermaidcli/node_modules/puppeteer');
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const host = process.env.HOST, pw = process.env.NSO_PW;
  const b = await puppeteer.launch({executablePath: '/usr/bin/chromium-browser', args: ['--no-sandbox', '--disable-setuid-sandbox']});
  const p = await b.newPage(); await p.setViewport({width: 1800, height: 640, deviceScaleFactor: 1.5});
  for (let attempt = 1; attempt <= 4; attempt++) {
    await p.goto(`https://${host}/login.html`, {waitUntil: 'networkidle2', timeout: 60000});
    await sleep(3000);
    await p.keyboard.type('admin', {delay: 60}); await p.keyboard.press('Tab'); await p.keyboard.press('Tab');
    await p.keyboard.type(pw, {delay: 30}); await sleep(500);
    await Promise.all([p.waitForNavigation({waitUntil: 'networkidle2', timeout: 30000}).catch(() => {}), p.keyboard.press('Enter')]);
    await sleep(4000);
    if (p.url().includes('webui-one')) { console.log('logged in on attempt', attempt); break; }
    console.log('login attempt', attempt, 'did not land on the UI');
  }
  if (!p.url().includes('webui-one')) { console.error('ERR could not log in'); process.exit(1); }
  // click the first visible element whose text is exactly t
  const clickText = async t => {
    const els = await p.$$('xpath/.//*[normalize-space(text())="' + t + '"]');
    for (const el of els) { if (await el.isVisible()) { await el.click(); return true; } }
    return false;
  };
  console.log('banner dismissed:', await clickText('Dismiss all'));   // see reference: the license warning it carries
  await sleep(1000);
  console.log('menu click Devices:', await clickText('Devices'));
  await sleep(800);
  console.log('menu click Device management:', await clickText('Device management'));
  await sleep(6000);
  console.log('title:', await p.title());
  console.log('text:', (await p.evaluate(() => document.body.innerText)).slice(0, 900).replace(/\s+/g, ' '));
  await p.screenshot({path: '/data/ui-devices.png'});
  await b.close();
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
