// node cdp.js <out.png> [js to run before the shot]: opens the demo dashboard, runs setTab(process.env.TAB||"Folders"), saves a full-page screenshot
const fs = require('fs');
const [out, pre] = process.argv.slice(2);
(async () => {
  const targets = await (await fetch('http://127.0.0.1:9333/json/new?http://localhost:8765/', { method: 'PUT' })).json();
  const ws = new WebSocket(targets.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  let id = 0; const wait = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && wait.has(m.id)) { wait.get(m.id)(m.result); wait.delete(m.id); } };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  if (process.env.DARK) await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
  await sleep(3500);
  await send('Runtime.evaluate', { expression: 'setTab("' + (process.env.TAB || 'Folders') + '")' });
  await sleep(3500);
  if (pre) { await send('Runtime.evaluate', { expression: pre }); await sleep(800); }
  let h = (await send('Runtime.evaluate', { expression: 'document.documentElement.scrollHeight', returnByValue: true })).result.value; if (process.env.MAXH) h = Math.min(h, +process.env.MAXH);
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: h, deviceScaleFactor: 1, mobile: false });
  await sleep(500);
  const shot = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(out, Buffer.from(shot.data, 'base64'));
  const txt = await send('Runtime.evaluate', { expression: 'document.getElementById("panel").innerText.slice(0,300)', returnByValue: true });
  console.log(h, JSON.stringify(txt.result.value));
  ws.close(); process.exit(0);
})();
