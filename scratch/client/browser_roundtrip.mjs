// Task 30 section 2 check: open the confirmation page in headless Chrome (DevTools protocol, no extra package),
// answer a few items by clicking and typing, reload (answers must still be there), then print the page's own
// export JSON and text, every network request the page made, and every JS error.
//   node scratch/client/browser_roundtrip.mjs <page.html> <chrome binary> <out.json>
import { spawn } from "node:child_process";
import { writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const [page, chrome, out] = process.argv.slice(2);
const profile = mkdtempSync(join(tmpdir(), "t30-chrome-"));
const proc = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`,
  "--no-first-run", "--disable-gpu", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const wsUrl = await new Promise((ok, bad) => {
  let buf = "";
  proc.stderr.on("data", (d) => { buf += d; const m = buf.match(/DevTools listening on (ws:\/\/\S+)/); if (m) ok(m[1]); });
  setTimeout(() => bad(new Error("chrome did not start")), 20000);
});
const port = new URL(wsUrl).port;
const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((ok) => ws.addEventListener("open", ok));
let id = 0; const waiting = new Map(); const requests = []; const errors = []; let loaded = null;
ws.addEventListener("message", (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); }
  if (m.method === "Network.requestWillBeSent") requests.push(m.params.request.url);
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.text + " " + (m.params.exceptionDetails.exception?.description || ""));
  if (m.method === "Page.loadEventFired" && loaded) { loaded(); loaded = null; }
});
const send = (method, params = {}) => new Promise((ok) => { const i = ++id; waiting.set(i, ok); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails)); return r.result.result.value; };
const nav = async (url) => { const p = new Promise((ok) => { loaded = ok; }); await send("Page.navigate", { url }); await p; };
await send("Page.enable"); await send("Network.enable"); await send("Runtime.enable");
const url = "file://" + resolve(page);
await nav(url);
const before = await evaluate("document.getElementById('n-done').textContent");
// answer: rule A option 2, the first charge Needs change + comment, a kind Correct, a reason Not sure, a comment only
const plan = await evaluate(`(function(){
  const d = JSON.parse(document.getElementById("page-data").textContent);
  const ch = d.items.find(i => i.section === "charge"), kd = d.items.find(i => i.section === "kind"),
        rs = d.items.find(i => i.section === "reason"), ft = d.items.find(i => i.section === "flag_type"),
        ra = d.items.find(i => i.id === "rule:A");
  return {rule: ra.id, rule_choice: ra.choices[1][0], charge: ch.id, kind: kd.id, reason: rs.id, flag: ft.id};
})()`);
await evaluate(`(function(p){
  function pick(name, value){ const r = [...document.querySelectorAll('input[type=radio]')].find(x => x.name === name && x.value === value); r.click(); }
  function type(id, text){ const t = [...document.querySelectorAll('textarea')].find(x => x.dataset.comment === id); t.value = text; t.dispatchEvent(new Event('input', {bubbles: true})); }
  pick(p.rule, p.rule_choice); pick(p.charge, "NEEDS_CHANGE"); type(p.charge, "Synthetic comment: use the other entry.");
  pick(p.kind, "CORRECT"); pick(p.reason, "NOT_SURE"); type(p.flag, "Comment only, no choice");
  return true;
})(${JSON.stringify(plan)})`);
const afterAnswer = await evaluate("document.getElementById('n-done').textContent");
await nav(url);                         // reload: the answers must come back from local storage
const afterReload = await evaluate("document.getElementById('n-done').textContent");
const exported = await evaluate("JSON.stringify(window.buildAnswers())");
const text = await evaluate("window.buildText()");
// the page must not fail without local storage either
await evaluate("Object.defineProperty(window, 'localStorage', {get(){ throw new Error('blocked'); }}); true");
const noStorage = await evaluate("(function(){ try { window.buildAnswers(); return 'ok'; } catch(e) { return String(e); } })()");
writeFileSync(out, JSON.stringify({ plan, before, afterAnswer, afterReload, exported: JSON.parse(exported), text,
  requests, errors, noStorage }, null, 1));
ws.close(); proc.kill();
