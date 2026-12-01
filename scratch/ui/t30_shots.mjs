// Task 30: screenshots of the local review page in headless Chrome (DevTools protocol, no extra package).
//   node scratch/ui/t30_shots.mjs <chrome> <out dir> <base url> <name>=<hash>[;<js to run after load>] ...
// Before the first page, the ledger box is opened (page preference). Prints JS errors and non-local requests.
import { spawn } from "node:child_process";
import { writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [chrome, outDir, base, ...shots] = process.argv.slice(2);
const profile = mkdtempSync(join(tmpdir(), "t30-shots-"));
const proc = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run",
  "--disable-gpu", "--window-size=1500,1900", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const wsUrl = await new Promise((ok, bad) => { let b = ""; proc.stderr.on("data", (d) => { b += d; const m = b.match(/DevTools listening on (ws:\/\/\S+)/); if (m) ok(m[1]); }); setTimeout(() => bad(new Error("no chrome")), 20000); });
const port = new URL(wsUrl).port;
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((ok) => ws.addEventListener("open", ok));
let id = 0; const wait = new Map(); const errors = []; const foreign = [];
ws.addEventListener("message", (ev) => { const m = JSON.parse(ev.data);
  if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); }
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.text);
  if (m.method === "Network.requestWillBeSent" && !m.params.request.url.startsWith(base)) foreign.push(m.params.request.url); });
const send = (method, params = {}) => new Promise((ok) => { const i = ++id; wait.set(i, ok); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const ev = async (e) => (await send("Runtime.evaluate", { expression: e, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send("Page.enable"); await send("Runtime.enable"); await send("Network.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1500, height: 1900, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: base + "/" }); await sleep(1500);
await ev(`localStorage.setItem("t29.ledger", "true"); true`);
for (const s of shots) {
  const name = s.slice(0, s.indexOf("=")), rest = s.slice(s.indexOf("=") + 1);
  const cut = rest.indexOf(";");
  const hash = cut < 0 ? rest : rest.slice(0, cut), js = cut < 0 ? "" : rest.slice(cut + 1);
  await send("Page.navigate", { url: base + "/" + hash }); await sleep(1800);
  if (js) { console.log(name, JSON.stringify(await ev(js))); await sleep(1500); }
  const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
  writeFileSync(join(outDir, name + ".png"), Buffer.from(shot.result.data, "base64"));
}
console.log(JSON.stringify({ errors, foreign }));
ws.close(); proc.kill();
