#!/usr/bin/env node
// Renders the docs tour: short terminal videos and screenshots built from
// captured ShiftMule output (tools/tour/captures/*.ansi, names already masked).
//
//   npm i playwright-core   (or point NODE_PATH at an existing install)
//   node tools/tour/render.cjs            -> docs/assets/tour/*.mp4, *.png
//
// Needs ffmpeg on PATH. Nothing here contacts a host: it replays the captures.
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");
const { chromium } = require("playwright-core");

const here = __dirname;
const outDir = path.resolve(here, "../../docs/assets/tour");
const scenes = JSON.parse(fs.readFileSync(path.join(here, "scenes.json"), "utf8"));
const W = 1280, H = 720;

const COLORS = { 32: "ok", 33: "warn", 34: "info", 36: "head", 31: "bad" };
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function ansiToHtml(text) {
  let cls = new Set(), out = "";
  for (const part of text.split(/(\x1b\[[0-9;]*m)/)) {
    const m = /^\x1b\[([0-9;]*)m$/.exec(part);
    if (!m) {
      if (part) out += cls.size ? `<span class="${[...cls].join(" ")}">${esc(part)}</span>` : esc(part);
      continue;
    }
    for (const code of (m[1] || "0").split(";").map(Number)) {
      if (code === 0) cls = new Set();
      else if (code === 1) cls.add("b");
      else if (code === 2) cls.add("dim");
      else if (COLORS[code]) cls.add(COLORS[code]);
    }
  }
  return out;
}

function page(title) {
  return `<!doctype html><meta charset="utf-8"><style>
  html,body{margin:0;width:${W}px;height:${H}px;background:#faf5ea;overflow:hidden}
  .win{position:absolute;inset:22px;border-radius:14px;background:#14213d;box-shadow:0 8px 28px #14213d55;display:flex;flex-direction:column;overflow:hidden}
  .bar{height:40px;flex:none;background:#0d1730;display:flex;align-items:center;padding:0 16px;gap:8px;font:600 14px "Fira Sans","DejaVu Sans",sans-serif;color:#faf5eacc}
  .dot{width:12px;height:12px;border-radius:50%;background:#ff6a13}.dot+.dot{background:#faf5ea66}.dot+.dot+.dot{background:#faf5ea33}
  .bar span{margin-left:10px}
  #t{flex:1;overflow:hidden;padding:14px 20px;font:15px/1.42 "Fira Mono","DejaVu Sans Mono",monospace;color:#f3ecdc;white-space:pre-wrap;word-break:break-all}
  .p{color:#ff8a3d;font-weight:700}.b{font-weight:700}.dim{opacity:.6}
  .ok{color:#7ddc8a}.warn{color:#ffc857}.info{color:#7cb7ff}.head{color:#5fd7e0}.bad{color:#ff6b6b}
  .cur{display:inline-block;width:9px;height:18px;background:#f3ecdc;vertical-align:-3px}
  </style><div class="win"><div class="bar"><i class="dot"></i><i class="dot"></i><i class="dot"></i><span>${esc(title)}</span></div><div id="t"></div></div>
  <script>
  const t=document.getElementById("t"),sleep=(ms)=>new Promise(r=>setTimeout(r,ms));
  const bottom=()=>{t.scrollTop=t.scrollHeight};
  const PROMPT='<span class="p">ops@control:~/ops$</span> ';
  async function play(steps,fast){
    for(const s of steps){
      const line=document.createElement("div");line.innerHTML=PROMPT+'<span class="c"></span><span class="cur"></span>';t.appendChild(line);bottom();
      const c=line.querySelector(".c");
      if(!fast)await sleep(500);
      for(const ch of s.cmd){c.textContent+=ch;if(!fast)await sleep(28)}
      if(!fast)await sleep(450);
      line.querySelector(".cur").remove();
      for(const l of s.lines){const d=document.createElement("div");d.innerHTML=l||"&nbsp;";t.appendChild(d);bottom();if(!fast)await sleep(55)}
      if(!fast)await sleep(1500);
    }
    const end=document.createElement("div");end.innerHTML=PROMPT+'<span class="cur"></span>';t.appendChild(end);bottom();
    if(!fast)await sleep(1800);
  }
  </script>`;
}

function load(scene) {
  return scene.steps.map((s) => ({
    cmd: s.cmd,
    lines: fs.readFileSync(path.join(here, "captures", s.out + ".ansi"), "utf8")
      .replace(/^\n+|\n+$/g, "").split("\n").map(ansiToHtml),
  }));
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(require("os").tmpdir(), "tour-"));
  const browser = await chromium.launch();
  for (const [name, scene] of Object.entries(scenes)) {
    const steps = load(scene);
    // Video.
    const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: tmp, size: { width: W, height: H } } });
    const p = await ctx.newPage();
    await p.setContent(page(scene.title));
    await p.evaluate((s) => play(s, false), steps);
    const video = await p.video().path();
    await ctx.close();
    const mp4 = path.join(outDir, name + ".mp4");
    execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", video, "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "30",
      "-pix_fmt", "yuv420p", "-r", "15", "-movflags", "+faststart", mp4]);
    // Poster: the finished terminal. Per-step screenshots, cropped to content.
    const sctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 2 });
    const sp = await sctx.newPage();
    await sp.setContent(page(scene.title));
    await sp.evaluate((s) => play(s, true), steps);
    await sp.screenshot({ path: path.join(outDir, name + ".png") });
    for (const step of steps) {
      const one = await sctx.newPage();
      await one.setContent(page(step.cmd));
      await one.addStyleTag({ content: `html,body{height:auto;overflow:visible;background:transparent}.win{position:relative;inset:auto;box-shadow:none}#t{overflow:visible}` });
      await one.evaluate((s) => play(s, true), [step]);
      await one.evaluate(() => t.lastChild.remove());
      const shot = scene.steps[steps.indexOf(step)].out;
      await one.locator(".win").screenshot({ path: path.join(outDir, "shot-" + shot + ".png"), omitBackground: true });
      await one.close();
    }
    await sctx.close();
    console.log(name, (fs.statSync(mp4).size / 1024).toFixed(0) + " KB");
  }
  await browser.close();
  fs.rmSync(tmp, { recursive: true, force: true });
})();
