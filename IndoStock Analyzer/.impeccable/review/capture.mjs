import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { mkdtempSync } from "node:fs";

const edge = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const profile = mkdtempSync(join(tmpdir(), "indostock-edge-"));
const browser = spawn(edge, ["--headless=new", "--disable-gpu", "--hide-scrollbars", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], { stdio: "ignore" });

try {
  const portFile = join(profile, "DevToolsActivePort");
  for (let attempt = 0; attempt < 100 && !existsSync(portFile); attempt += 1) await new Promise(resolveWait => setTimeout(resolveWait, 50));
  if (!existsSync(portFile)) throw new Error("Edge DevTools port did not become available");
  const port = readFileSync(portFile, "utf8").split(/\r?\n/)[0];
  const target = await fetch(`http://127.0.0.1:${port}/json/new?http://127.0.0.1:4173/dashboard/`, { method: "PUT" }).then(response => response.json());
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolveOpen, rejectOpen) => { socket.addEventListener("open", resolveOpen, { once: true }); socket.addEventListener("error", rejectOpen, { once: true }); });

  let nextId = 1;
  const pending = new Map();
  socket.addEventListener("message", event => {
    const message = JSON.parse(event.data);
    if (!message.id || !pending.has(message.id)) return;
    const { resolveCall, rejectCall } = pending.get(message.id);
    pending.delete(message.id);
    if (message.error) rejectCall(new Error(message.error.message));
    else resolveCall(message.result);
  });
  const call = (method, params = {}) => new Promise((resolveCall, rejectCall) => {
    const id = nextId++;
    pending.set(id, { resolveCall, rejectCall });
    socket.send(JSON.stringify({ id, method, params }));
  });

  await call("Page.enable");
  for (const capture of [
    { name: "desktop", width: 1440, height: 900 },
    { name: "mobile", width: 390, height: 844 }
  ]) {
    await call("Emulation.setDeviceMetricsOverride", { width: capture.width, height: capture.height, deviceScaleFactor: 1, mobile: false, screenWidth: capture.width, screenHeight: capture.height });
    await call("Page.navigate", { url: "http://127.0.0.1:4173/dashboard/" });
    await new Promise(resolveWait => setTimeout(resolveWait, 350));
    await call("Runtime.evaluate", { expression: "document.fonts.ready", awaitPromise: true, returnByValue: true });
    const metrics = await call("Runtime.evaluate", { expression: "({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,innerWidth:window.innerWidth})", returnByValue: true });
    if (metrics.result.value.width > capture.width) throw new Error(`${capture.name} overflows horizontally: ${JSON.stringify(metrics.result.value)}`);
    const screenshot = await call("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, fromSurface: true });
    writeFileSync(resolve(`.impeccable/review/${capture.name}.png`), Buffer.from(screenshot.data, "base64"));
    process.stdout.write(`${capture.name}: ${JSON.stringify(metrics.result.value)}\n`);
  }
  socket.close();
} finally {
  if (browser.exitCode === null) {
    spawnSync("taskkill", ["/PID", String(browser.pid), "/T", "/F"], { stdio: "ignore" });
    await Promise.race([
      new Promise(resolveExit => browser.once("exit", resolveExit)),
      new Promise(resolveWait => setTimeout(resolveWait, 2000))
    ]);
  }
  const resolvedTemp = resolve(tmpdir());
  const resolvedProfile = resolve(profile);
  if (resolvedProfile.startsWith(resolvedTemp)) rmSync(resolvedProfile, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}
