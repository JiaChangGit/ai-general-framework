// 把每一步都走過一遍：手機、小手機、電腦三種寬度。node walk.mjs [資料夾] [頁面，像 steps.html#2] [--shots 資料夾]
// 找的是：程式錯誤、一打開就捲走標題、一步說太多話、超出畫面、undefined、文字還在但看不到（被固定在下面的說明擋住）。用電腦上有的 Chrome 或 Chromium。
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:http";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { extname, join, resolve, sep } from "node:path";

const args = process.argv.slice(2), spot = args.indexOf("--shots"), shots = spot < 0 ? "" : args.splice(spot, 2)[1], folder = resolve(args[0] ?? "."), place = args[1] ?? "";
const cache = join(homedir(), ".cache/ms-playwright");
const found = [process.env.BROWSER_PATH, ...["google-chrome", "chromium", "chromium-browser", "chrome"].map((name) => spawnSync(process.platform === "win32" ? "where" : "which", [name], { encoding: "utf8" }).stdout?.split(/\r?\n/)[0]),
  ...(existsSync(cache) ? readdirSync(cache).flatMap((name) => ["chrome-headless-shell-linux64/chrome-headless-shell", "chrome-linux64/chrome", "chrome-linux/chrome"].map((end) => join(cache, name, end))) : []),
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find((path) => path && existsSync(path));
if (!found) { console.log("找不到 Chrome 或 Chromium。裝一個，或用 BROWSER_PATH 指定。這一頁還沒有檢查過。"); process.exit(2); }

const types = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml" };
const server = createServer((ask, reply) => {
  const path = resolve(join(folder, decodeURIComponent(new URL(ask.url, "http://x").pathname).replace(/\/$/, "/index.html")));
  if (!path.startsWith(folder + sep) || !existsSync(path)) return reply.writeHead(404).end();
  reply.writeHead(200, { "Content-Type": types[extname(path)] ?? "application/octet-stream" }).end(readFileSync(path));
}).listen(0, "127.0.0.1");
await new Promise((ready) => server.once("listening", ready));
const page = `http://127.0.0.1:${server.address().port}/${place}`;

const chrome = spawn(found, ["--headless", "--no-first-run", "--hide-scrollbars", "--remote-debugging-port=0", `--user-data-dir=${mkdtempSync(join(tmpdir(), "walk-"))}`, "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const port = await new Promise((ready, fail) => {
  let said = "";
  chrome.stderr.on("data", (part) => { const line = /127\.0\.0\.1:(\d+)/.exec(said += part); if (line) ready(line[1]); });
  chrome.on("exit", () => fail(new Error(`瀏覽器沒有打開：${said.slice(0, 300)}`)));
});
const walk = (width) => `(async () => {
  const wait = (ms) => new Promise((go) => setTimeout(go, ms)), get = (id) => document.getElementById(id), bad = [];
  if (!get("next") || !get("runs")) return { steps: 0, bad: ["這一頁沒有 id 是 next 的按鈕，或沒有 id 是 runs 的分頁"] };
  if (scrollY > 0) bad.push("一打開就自己往下捲，看不到標題");
  let steps = 0;
  const runs = [...get("runs").children], seen = new Set(); // 走完一段會自己接到下一段，走過的不再走
  for (const run of runs.length ? runs : [null]) {
    if (seen.has(run)) continue;
    if (run !== runs[0]) run?.click();
    scrollTo(0, 0); await wait(80);
    for (let n = 1; n < 500; n++) {
      steps++;
      const part = runs.find((one) => one.getAttribute("aria-pressed") === "true");
      seen.add(part);
      const here = (part?.textContent ?? "") + " 第 " + n + " 下：";
      const wide = document.documentElement.scrollWidth - ${width};
      if (wide > 0) bad.push(here + "比畫面寬 " + wide + " 點");
      if (/undefined|NaN|\\[object/.test(document.body.innerText)) bad.push(here + "出現 undefined、NaN 或 [object");
      const said = get("say")?.textContent ?? "";
      if (said.length > 40 || (said.match(/[。！？]/g) ?? []).length > 1) bad.push(here + "話太長，一步只放一句短的，原因收在「為什麼」裡");
      const now = document.querySelector("[data-now]")?.getBoundingClientRect(), panel = get("panel")?.getBoundingClientRect();
      if (now && steps > 1 && (now.top < 0 || now.bottom > innerHeight || (${width} < 760 && panel && now.bottom > panel.top && now.top < panel.bottom))) bad.push(here + "現在這一步的東西看不到");
      if (get("next").disabled) break;
      get("next").click(); await wait(60);
    }
  }
  return { steps, bad };
})()`;
let problems = 0;
for (const [width, height] of [[390, 740], [360, 640], [1280, 860]]) {
  const tab = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json(), socket = new WebSocket(tab.webSocketDebuggerUrl), waiting = new Map(), errors = [];
  await new Promise((ready) => { socket.onopen = ready; });
  let count = 0;
  const call = (method, params = {}) => new Promise((ready) => { waiting.set(++count, ready); socket.send(JSON.stringify({ id: count, method, params })); });
  socket.onmessage = ({ data }) => {
    const { id, result, method, params } = JSON.parse(data);
    if (id) waiting.get(id)?.(result);
    if (method === "Runtime.exceptionThrown") errors.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text);
    if (method === "Log.entryAdded" && params.entry.level === "error") errors.push(`${params.entry.text} ${params.entry.url ?? ""}`);
  };
  for (const part of ["Page", "Runtime", "Log"]) await call(`${part}.enable`);
  await call("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 760 });
  await call("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await call("Page.navigate", { url: page });
  await new Promise((go) => setTimeout(go, 900));
  const { result } = await call("Runtime.evaluate", { expression: walk(width), awaitPromise: true, returnByValue: true }), { steps, bad } = result.value ?? { steps: 0, bad: [result.description ?? "走不完"] };
  if (shots) { mkdirSync(shots, { recursive: true }); writeFileSync(join(shots, `${width}.png`), Buffer.from((await call("Page.captureScreenshot")).data, "base64")); }
  const all = [...errors, ...bad];
  problems += all.length;
  console.log(`寬 ${width}：走了 ${steps} 步，${all.length ? `${all.length} 個問題\n  ${all.slice(0, 12).join("\n  ")}` : "沒有問題"}`);
  socket.close();
}
chrome.kill();
server.close();
process.exit(problems ? 1 : 0);
