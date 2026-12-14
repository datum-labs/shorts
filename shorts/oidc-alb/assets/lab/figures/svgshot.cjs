const puppeteer = require('/home/mermaidcli/node_modules/puppeteer');
(async () => {
  const b = await puppeteer.launch({executablePath: '/usr/bin/chromium-browser', args: ['--no-sandbox']});
  const p = await b.newPage(); await p.setViewport({width: 420, height: 90, deviceScaleFactor: 2});
  await p.goto('file://' + process.argv[2]); await p.screenshot({path: process.argv[3]}); await b.close();
})();
