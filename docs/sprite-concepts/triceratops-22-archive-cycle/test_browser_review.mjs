// Run: CHROME=/path/to/google-chrome node test_browser_review.mjs
// LOCAL_PREVIEW_SCREENSHOTS=/tmp/... optionally saves two observed screenshots.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";

const root = "/docs/sprite-concepts/triceratops-22-archive-cycle/";
const files = new Map([
  [root + "browser-review.html", ["browser-review.html", "text/html"]],
  [root + "walk-single-cycle.gif", ["walk-single-cycle.gif", "image/gif"]],
  ["/docs/sprite-references/22/preview_walk.gif", ["../../sprite-references/22/preview_walk.gif", "image/gif"]],
]);
const server = createServer(async (req, res) => {
  const entry = files.get(req.url);
  if (req.method !== "GET" || !entry) return res.writeHead(404).end();
  try {
    const bytes = await readFile(fileURLToPath(new URL(entry[0], import.meta.url)));
    res.writeHead(200, {
      "Content-Type": entry[1],
      "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'",
    }).end(bytes);
  } catch { res.writeHead(404).end(); }
});
const profile = await mkdtemp(join(tmpdir(), "diypets-tri22-chrome-"));
let browser, socket, stderr = "";
const open = () => new Promise((resolve, reject) => {
  server.once("error", reject);
  server.listen(0, "127.0.0.1", resolve);
});
async function retry(operation, ms = 8000) {
  const deadline = Date.now() + ms;
  let last;
  do {
    try { const value = await operation(); if (value) return value; }
    catch (e) { last = e; }
    await sleep(35);
  } while (Date.now() < deadline);
  throw last ?? Error("Timed out waiting for local browser condition");
}
try {
  await open();
  browser = spawn(process.env.CHROME ?? "chromium", [
    "--headless", "--disable-dev-shm-usage", "--disable-background-networking",
    "--no-first-run", "--disable-default-apps", "--disable-extensions",
    "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
    "--user-data-dir=" + profile, "about:blank",
  ], { stdio: ["ignore", "ignore", "pipe"] });
  let exited = false, exitError;
  browser.on("error", error => { exitError = error; });
  browser.on("exit", () => { exited = true; });
  browser.stderr.on("data", chunk => { stderr = (stderr + chunk).slice(-3000); });
  const port = await retry(async () => {
    if (exited || exitError) throw exitError ?? Error("Chrome exited during launch");
    return Number((await readFile(join(profile, "DevToolsActivePort"), "utf8")).split("\n")[0]);
  });
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const target = targets.find(row => row.type === "page");
  assert(target, "Chrome has no original page target");
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  let next = 0;
  const pending = new Map();
  socket.addEventListener("message", event => {
    const data = JSON.parse(event.data);
    const reply = pending.get(data.id);
    if (!reply) return;
    pending.delete(data.id);
    if (data.error) reply.reject(Error(data.error.message));
    else reply.resolve(data.result);
  });
  async function rpc(method, params = {}) {
    const id = ++next;
    const respond = new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
    const timer = setTimeout(() => {
      pending.get(id)?.reject(Error("CDP timeout: " + method));
      pending.delete(id);
    }, 7000);
    try {
      socket.send(JSON.stringify({ id, method, params }));
      return await respond;
    } finally { clearTimeout(timer); }
  }
  async function evaluate(expression) {
    const result = await rpc("Runtime.evaluate", { expression, returnByValue: true });
    if (result.exceptionDetails) throw Error(result.exceptionDetails.text);
    return result.result.value;
  }
  async function activate(id) {
    await evaluate(`document.getElementById(${JSON.stringify(id)}).focus()`);
    const key = { key: " ", code: "Space", windowsVirtualKeyCode: 32 };
    await rpc("Input.dispatchKeyEvent", { type: "keyDown", ...key });
    await rpc("Input.dispatchKeyEvent", { type: "keyUp", ...key });
  }
  const label = id => evaluate(`document.getElementById('${id}-step').textContent`);
  const step = () => evaluate("+document.body.dataset.step");
  const equals = () => evaluate(`(() => {
    const images = ["old","clean"].map(id => document.getElementById(id)
      .getContext("2d").getImageData(0,0,128,128).data);
    return images[0].every((v,i) => v === images[1][i]);
  })()`);
  async function shot(theme) {
    if (!process.env.LOCAL_PREVIEW_SCREENSHOTS) return;
    const png = await rpc("Page.captureScreenshot", { format: "png" });
    await writeFile(join(process.env.LOCAL_PREVIEW_SCREENSHOTS, theme + ".png"), Buffer.from(png.data,"base64"));
  }

  await rpc("Page.enable");
  await rpc("Emulation.setDeviceMetricsOverride", { width: 860, height: 560, deviceScaleFactor: 1, mobile: false });
  await rpc("Page.navigate", { url: `http://127.0.0.1:${server.address().port}` + root + "browser-review.html" });
  await retry(async () => await evaluate("document.body?.dataset.ready") !== undefined);
  assert.equal(await evaluate("document.body.dataset.ready"), "true", await evaluate("document.getElementById('status').textContent"));
  assert.equal(await step(), 1);
  await sleep(330);
  assert.equal(await step(), 1, "Preview must not autoplay");
  assert.equal(await equals(), true);
  for (let expected = 2; expected <= 10; expected++) {
    await activate("next");
    assert.equal(await step(), expected);
    assert.equal(await equals(), true, "Both GIFs replay identical A/B at frames 9 and 10");
  }
  await activate("next");
  assert.equal(await step(), 11);
  assert.equal(await label("old"), "Frame 1 of 10 · Pose A");
  assert.equal(await label("clean"), "Frame 3 of 8 · Pose C");
  assert.equal(await equals(), false, "Different poses must also differ in real renderer output");
  await shot("light");
  await activate("stage");
  assert.equal(await evaluate("document.getElementById('stage').getAttribute('aria-pressed')"), "true");
  assert.equal(await evaluate("getComputedStyle(document.querySelector('canvas')).backgroundColor"), "rgb(51, 59, 68)");
  await shot("dark");
  await activate("prev");
  assert.equal(await step(), 10);
  assert.equal(await equals(), true);
  await activate("reset");
  assert.equal(await step(), 1);
  await activate("play");
  await retry(async () => (await step()) > 1, 1500);
  await activate("play");
  const paused = await step();
  await sleep(330);
  assert.equal(await step(), paused);
  await rpc("Emulation.setDeviceMetricsOverride", { width: 320, height: 770, deviceScaleFactor: 1, mobile: false });
  assert.equal(await evaluate("document.documentElement.scrollWidth <= innerWidth"), true, "No horizontal overflow at 320px");
  console.log(JSON.stringify({ browser: await evaluate("navigator.userAgent"), framesAndTimingVerified: true,
    pauseDefault: true, keyboardControls: true, seamAversusC: true, twoBackgrounds: true, noOverflow320px: true }));
} catch (error) {
  if (stderr) console.error(stderr);
  throw error;
} finally {
  socket?.close();
  if (browser?.pid && browser.exitCode === null && browser.signalCode === null) {
    const done = new Promise(resolve => browser.once("exit", resolve));
    browser.kill();
    await Promise.race([done, sleep(250)]);
  }
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
  await rm(profile, { recursive: true, force: true, maxRetries: 2 });
}
