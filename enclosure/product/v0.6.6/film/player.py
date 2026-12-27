#!/usr/bin/env python3
"""Build the offline teaching player beside chapters.json and assembly.mp4.

    python3 player.py [--out path/to/index.html]

Only the HTML is written. Keep the video, poster and SRT alongside the result.
"""
import argparse
from html import escape
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def chapter_buttons(chapters):
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("chapters.json must be a non-empty array")

    def start(row):
        t = row["start"]
        if type(t) not in (int, float) or not math.isfinite(t) or t < 0:
            raise ValueError(f"Invalid start: {t!r}")
        return t

    def button(row, number=None):
        title = escape(row["title"].strip())
        if not title:
            raise ValueError("Empty chapter or shot title")
        t = start(row)
        minutes, seconds = divmod(int(t), 60)
        index = f'<b>{number:02d}</b>' if number else '<i aria-hidden="true"></i>'
        return (f'<button type="button" data-time="{t}">{index}'
                f'<span>{title}</span><time>{minutes:02d}:{seconds:02d}</time></button>')

    count = 0
    blocks = []
    for i, ch in enumerate(chapters):
        a = start(ch)
        end = start(chapters[i+1]) if i+1 < len(chapters) else math.inf
        steps = ch["steps"]
        if not isinstance(steps, list) or not steps or a >= end:
            raise ValueError(f"Check order and steps of chapter {i+1}")
        desc = escape(ch["description"].strip())
        rows = []
        for j, item in enumerate(steps):
            t = start(item)
            if not a <= t < end or (j and t <= start(steps[j-1])):
                raise ValueError(f"Check absolute time at chapter {i+1}, shot {j+1}")
            rows.append(button(item))
        count += len(steps)
        blocks.append(f'<section data-description="{desc}">{button(ch,i+1)}'
                      f'<div hidden>{"".join(rows)}</div></section>')
    return f'<small>{len(chapters)} 章　{count} 镜</small>', "\n".join(blocks)


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; media-src 'self' file:; img-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>Light Ring 装配教学 · v0.6.6</title>
<style>
:root{color-scheme:light;--ink:#133146;--quiet:#587181;--sea:#05685e;--pale:#dff4ed;--line:#d8e3e7;
 --navy:#0e2334;--mint:#6ae2ca;font:15px/1.55 "PingFang SC","Microsoft YaHei",system-ui,sans-serif;
 font-variant-numeric:tabular-nums;color:var(--ink);background:#f2f6f7;-webkit-text-size-adjust:100%}
*{box-sizing:border-box}body,h1,h2,h3,p{margin:0}[hidden]{display:none!important}
button,select,input,a{-webkit-tap-highlight-color:transparent;color:inherit;font:inherit;cursor:pointer;touch-action:manipulation}
button,select{border:0;padding:0;background:none}a{text-decoration:none}
:focus-visible{outline:3px solid #d8842f;outline-offset:-3px}
button:disabled{opacity:.37;cursor:default}
svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
header{border-bottom:1px solid var(--line);background:white}
.frame{max-width:1720px;padding:0 clamp(18px,3vw,55px);margin:auto}
.bar,nav,h1,nav a,.brand,.chapter,.barline,.toggle,footer,.panel{display:flex;align-items:center}
.bar,.chapter,footer,.panel{justify-content:space-between}
.bar{min-height:72px;gap:16px}.brand{font:700 22px "Avenir Next",Arial,sans-serif;letter-spacing:-.6px;gap:10px}
.brand svg{width:36px;height:36px;color:var(--sea);stroke-width:1.4}
h1{gap:12px;font-size:18px;font-weight:600}h1 small{font-weight:400;color:var(--quiet);font-size:14px}
.brand:after{content:"";width:1px;height:22px;background:var(--line);margin:0 5px}
nav{gap:20px}nav a{gap:7px;color:var(--sea);font-size:14px;font-weight:600;padding:10px 0}
main{display:grid;grid-template-columns:minmax(0,1fr) clamp(305px,25vw,398px);
 gap:clamp(16px,1.8vw,32px);margin-top:clamp(18px,2.3vw,36px);align-items:start}
article{min-width:0}
#theater{background:var(--navy);color:#eef7fb;border-radius:14px;overflow:hidden}
video{display:block;background:#0c2030;cursor:pointer;width:100%;height:auto;aspect-ratio:16/9;object-fit:contain}
#theater:fullscreen,#theater:-webkit-full-screen{width:100%;height:100%;display:flex;flex-direction:column;justify-content:center;border-radius:0;background:black}
#theater:fullscreen video,#theater:-webkit-full-screen video{flex:1;height:0;min-height:0}
#controls{padding:0 18px 11px;background:var(--navy)}
#rail{height:23px;display:flex;align-items:center;position:relative;--pct:0%}
#track{position:absolute;inset:auto 0;height:5px;border-radius:3px;background:linear-gradient(to right,var(--mint) var(--pct),#466173 var(--pct));overflow:hidden}
#track i{position:absolute;top:0;bottom:0;width:3px;background:var(--navy)}
#rail:after{content:"";position:absolute;left:var(--pct);transform:translateX(-50%);width:13px;height:13px;background:var(--mint);border-radius:50%;pointer-events:none}
#seek{position:relative;width:100%;height:23px;opacity:0;margin:0;touch-action:pan-y}
#rail:focus-within{outline:2px solid #ffc16d;outline-offset:2px}
.barline{gap:4px}#time{font-size:14px;color:#cde0e9;margin:0 auto 0 9px;white-space:nowrap}
.barline button,.barline select{display:grid;place-items:center;min-width:40px;height:40px;border-radius:8px}
.barline button svg{width:21px;height:21px}
#play{border-radius:50%;background:var(--mint);color:#102d3a;margin-right:6px}
#play svg{fill:currentColor;stroke:none}
.barline select{color:inherit;text-align:center;appearance:none;-webkit-appearance:none;font-weight:600;min-width:58px}
.barline option{color:var(--ink);background:white}
#problem{padding:14px 20px;color:#ffda9f}#problem a{text-decoration:underline}
#context{padding:20px 2px 0}
.panel{gap:10px;align-items:start}
h2{font-size:clamp(19px,1.55vw,26px);line-height:1.45;font-weight:650}
#number{color:var(--sea);margin-right:12px;font-weight:500}
#description{margin:8px 0;color:#405d6d;max-width:62em;line-height:1.72}
.toggle{gap:8px;flex-shrink:0;padding:6px 0;font-size:14px;white-space:nowrap}
.toggle i{position:relative;background:#8398a2;width:34px;height:20px;border-radius:20px}
.toggle i:before{content:"";background:white;width:14px;height:14px;border-radius:50%;position:absolute;left:3px;top:3px}
.toggle[aria-pressed=true] i{background:var(--sea)}.toggle[aria-pressed=true] i:before{left:17px}
#tip{color:var(--sea);font-size:14px;padding:5px 0}
#help{display:flex;align-items:center;gap:16px;flex-wrap:wrap;color:var(--quiet);font-size:13px;margin-top:13px}
kbd{font:inherit;display:inline-block;border:1px solid #c6d3da;border-radius:4px;min-width:21px;padding:0 5px;background:white;text-align:center}
aside{background:white;border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;
 flex-direction:column;max-height:calc(100vh - 138px);max-height:calc(100dvh - 138px);position:sticky;top:14px}
.chapter{padding:16px 19px;border-bottom:1px solid var(--line)}h3{font-size:18px}
.chapter small{color:var(--quiet);font-size:13px}
#list{overflow:auto;scrollbar-width:thin;scrollbar-color:#afc4c8 transparent}
#list section+section{border-top:1px solid #e0e9ec}
#list button{display:grid;grid-template-columns:23px 1fr 44px;gap:11px;align-items:center;
 width:100%;text-align:left;padding:14px 18px;line-height:1.52;font-size:15px}
#list b{font-weight:500;font-size:14px;color:var(--quiet)}
#list time{font-size:13px;justify-self:end;color:var(--quiet);font-weight:400}
#list section.active>button{background:var(--pale);color:var(--sea);font-weight:650;box-shadow:inset 4px 0 var(--sea)}
#list .active b,#list .active time{color:var(--sea)}
#list section div{padding:6px 0 9px;background:#f6fbfa}
#list section div button{padding:9px 18px;font-size:14px;color:#395867}
#list section div button[aria-current]{font-weight:600;color:var(--sea)}
#list i{justify-self:center;border-radius:50%;width:7px;height:7px;background:#a7bfc4}
#list [aria-current] i{background:var(--sea);box-shadow:0 0 0 4px #caeee5}
footer{gap:12px;margin:23px 0 30px;padding-top:16px;border-top:1px solid var(--line);font-size:13px;color:var(--quiet)}
footer span{display:flex;gap:20px}footer a{color:var(--sea);white-space:nowrap}
@media(hover:hover){a:hover{text-decoration:underline}#list button:not([aria-current]):hover{background:#edf5f6}
 .barline button:not(:disabled):hover,.barline select:hover{box-shadow:0 0 0 1px #84a5b5}}
@media(min-width:901px){
 .frame{max-width:clamp(920px,calc(177.78vh + 10px),1720px)}
 #theater:not(:fullscreen) video{max-height:max(310px,calc(100vh - 262px))}
}
@media(max-width:900px){
 .bar{min-height:62px}.brand{font-size:19px}.brand svg{width:32px;height:32px}
 main{display:block;margin-top:14px}aside{margin-top:16px;max-height:none;position:static}
 #list{max-height:68vh}.chapter{padding:11px 16px}
 #context{padding:13px 0 0}#description{font-size:14px;margin:6px 0}#help{display:none}
 .frame{padding:0 16px}nav{gap:14px}
 #list section div button{min-height:44px}
}
@media(max-width:600px){
 .frame{padding:0 12px}.bar{min-height:56px;gap:5px}.brand{font-size:0;gap:0}
 h1{font-size:16px;gap:7px}.brand:after{display:none}h1 small{font-size:12px}
 nav{gap:10px}nav a{font-size:13px;gap:4px}nav svg{width:16px;height:16px}
 #list{max-height:max(188px,calc(100dvh - 56.25vw - 314px))}
 main{margin-top:0}#theater{margin:0 -12px;border-radius:0}
 #controls{padding:1px 11px 6px}.barline{gap:0}#play{margin-right:3px;width:36px;height:36px;min-width:36px}
 .barline button{min-width:38px}.barline select{min-width:47px;font-size:14px}
 #time{font-size:12px;margin-left:4px}
 .toggle{font-size:13px;padding:4px 0;gap:6px}
 #list button{padding:12px 14px}footer{align-items:start;flex-direction:column;margin:18px 0}
}
@media(max-width:360px){nav svg{display:none}nav{gap:8px}.barline button{min-width:34px}#time span{display:none}}
@media(max-height:470px) and (orientation:landscape){header{display:none}main{display:block;margin-top:0}#theater{margin:auto;border-radius:0;max-width:calc(177.77vh - 125px)}aside{max-height:none;position:static}}
</style>
</head>
<body>
<header><div class="frame bar">
 <h1><span class="brand"><svg viewBox="0 0 36 36" aria-hidden="true"><circle cx="18" cy="18" r="15.5"/><circle cx="18" cy="18" r="11"/><circle cx="18" cy="18" r="6.6"/><circle cx="18" cy="18" r="2" fill="currentColor"/></svg>Light Ring</span>装配教学 <small>v0.6.6</small></h1>
 <nav><a href="../index.html"><svg viewBox="0 0 24 24"><path d="M3 11 12 3l9 8M5 10v10h14V10M10 20v-6h4v6"/></svg>结构首页</a>
 <a href="../preview/assembly.html"><svg viewBox="0 0 24 24"><path d="M2.6 6.8 12 2l9.4 4.8v10.4L12 22l-9.4-4.8ZM3 7l9 5 9-5M12 12v10"/></svg>三维预览</a></nav>
</div></header>
<div class="frame">
<main>
 <article>
  <div id="theater">
    <video id="movie" controls playsinline preload="metadata" poster="cover.png" src="assembly.mp4" aria-label="Light Ring 装配教学，无声，画面带中文字幕"></video>
    <div id="controls" hidden>
     <div id="rail"><div id="track"></div><input id="seek" type="range" min="0" max="0" step="0.01" value="0" aria-label="播放进度"></div>
     <div class="barline">
      <button id="play" aria-label="播放" title="播放或暂停（空格）"></button>
      <button id="prev" aria-label="上一镜" title="上一镜（←）"><svg viewBox="0 0 24 24"><path d="M5 5v14m14-13L9 12l10 6Z"/></svg></button>
      <button id="next" aria-label="下一镜" title="下一镜（→）"><svg viewBox="0 0 24 24"><path d="M19 5v14M5 6l10 6-10 6Z"/></svg></button>
      <div id="time"><output id="now">00:00</output><span> / <output id="length">--:--</output></span></div>
      <select id="rate" aria-label="播放速度" title="播放速度"><option>0.5×</option><option>0.75×</option><option selected>1×</option><option>1.25×</option><option>1.5×</option><option>2×</option></select>
      <button id="expand" aria-label="全屏" title="切换全屏（F）"><svg viewBox="0 0 24 24"><path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5"/></svg></button>
     </div>
    </div>
    <p id="problem" hidden>请将视频和网页保存在同一个文件夹中，再用浏览器打开。也可<a href="assembly.mp4">直接播放 MP4</a>。</p>
  </div>
  <div id="context">
    <div class="panel">
     <h2><span id="number"></span><span id="heading">装配教学</span></h2>
     <button class="toggle" id="review" aria-pressed="false" aria-describedby="tip"><i></i>逐镜暂停</button>
    </div>
    <p id="description"></p>
    <p id="tip" hidden>每镜结束会自动暂停。按播放继续下一镜。</p>
    <div id="help"><span><kbd>空格</kbd> 播放 / 暂停</span><span><kbd>←</kbd> <kbd>→</kbd> 切换镜头</span><span><kbd>Shift</kbd> + 方向键切换章节</span></div>
  </div>
 </article>
 <aside aria-label="章节和镜头">
   <div class="chapter"><h3>章节目录</h3>@@COUNT@@</div>
   <div id="list">@@BUTTONS@@</div>
 </aside>
</main>
<footer><p>无声影片，画面带中文字幕。拆装前先断开外部供电并隔离电池，用绝缘样块试装。</p>
 <span><a href="assembly.mp4">直接播放 MP4</a><a href="assembly.zh-CN.srt" download>下载中文字幕</a></span></footer>
</div>
<script>
"use strict";
const $=id=>document.getElementById(id), video=$("movie"), list=$("list"), seek=$("seek");
const sections=Array.from(list.children);
const chapters=sections.map(el=>el.firstElementChild);
const start=button=>Number(button.dataset.time);
// Keep the chapter intro as a separate stop only if the first shot starts later.
const shots=[];
for(const el of sections){
  const first=el.firstElementChild, rows=Array.from(el.lastElementChild.children);
  if(start(first)<start(rows[0]))shots.push(first);
  shots.push(...rows);
}
const pad=n=>String(n).padStart(2,"0");
const clock=t=>pad(Math.floor(t/60))+":"+pad(Math.floor(t%60));
const icon=path=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+path+'"/></svg>';
let current=-1,chapter=-1,review=false,held=-1,stopAt=Infinity,pending=null,frame=0;

function indexAt(items,t){
  let i=items.length-1;
  while(i>0&&start(items[i])>t+.0001)i--;
  return i;
}
function mark(t){
  const c=indexAt(chapters,t), i=indexAt(shots,t);
  if(c!==chapter){
    chapter=c;
    sections.forEach((el,j)=>{
      el.classList.toggle("active",j===c);
      el.firstElementChild.setAttribute("aria-expanded",j===c);
      el.lastElementChild.hidden=j!==c;
    });
    $("number").textContent=pad(c+1);
    $("heading").textContent=chapters[c].querySelector("span").textContent;
    $("description").textContent=sections[c].dataset.description;
  }
  if(i!==current){
    if(current>=0)shots[current].removeAttribute("aria-current");
    current=i;shots[i].setAttribute("aria-current","step");
    $("prev").disabled=i===0;$("next").disabled=i===shots.length-1;
    const b=shots[i].getBoundingClientRect(), bounds=list.getBoundingClientRect();
    if(b.top<bounds.top||b.bottom>bounds.bottom)list.scrollTop+=b.top-bounds.top-list.clientHeight/3;
  }
  const elapsed=clock(t);
  if($("now").textContent!==elapsed)$("now").textContent=elapsed;
  if(video.duration>0){
    seek.value=t;seek.setAttribute("aria-valuetext",elapsed);
    $("rail").style.setProperty("--pct",Math.min(100,t/video.duration*100)+"%");
  }
}
function arm(t){
  const next=shots[indexAt(shots,t)+1];
  stopAt=review&&next?start(next):Infinity;
}
function jump(t){
  held=-1;
  if(review)video.pause();
  pending=video.readyState?null:t;
  if(pending===null)video.currentTime=t;
  arm(t);mark(t);
}
function choose(item){
  if(!item)return;
  jump(start(item));
  if($("theater").getBoundingClientRect().top<0)$("theater").scrollIntoView({block:"start"});
}
function toggle(){
  if(!video.paused)return video.pause();
  if(video.ended)jump(0);
  else if(held>=0)jump(start(shots[held+1]));
  arm(pending===null?video.currentTime:pending);
  video.play().catch(e=>{if(e.name!=="AbortError")$("problem").hidden=false});
}
function refresh(){
  let t=pending===null?video.currentTime:pending;
  // A coarse timeupdate event may arrive after the cut. Seek back within the
  // preceding shot, and resume at the exact next timestamp on the next play.
  if(!video.paused&&!video.seeking&&t>=stopAt){
    video.pause();
    held=indexAt(shots,stopAt)-1;
    t=Math.max(start(shots[held]),stopAt-1/60);
    stopAt=Infinity;video.currentTime=t;
  }
  mark(t);
}
function tick(){
  refresh();
  if(!video.paused)frame=requestAnimationFrame(tick);
}
function playback(){
  cancelAnimationFrame(frame);
  $("play").innerHTML=icon(video.paused?"M6 3v18l15-9Z":"M5 4h5v16H5zM14 4h5v16h-5z");
  $("play").setAttribute("aria-label",video.paused?"播放":"暂停");
  if(!video.paused){$("problem").hidden=true;tick()}
}
function meta(){
  if(!Number.isFinite(video.duration)||video.duration<=0)return;
  const d=video.duration;
  seek.max=d;$("length").textContent=clock(Math.ceil(d));
  $("track").innerHTML=chapters.slice(1).map(el=>'<i style="left:'+start(el)/d*100+'%"></i>').join("");
  if(pending!==null)jump(pending);
  refresh();
}
async function expand(){
  const box=$("theater");
  try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else if(document.webkitFullscreenElement)document.webkitExitFullscreen();
    else if(box.requestFullscreen)await box.requestFullscreen();
    else if(box.webkitRequestFullscreen)box.webkitRequestFullscreen();
    else if(video.webkitEnterFullscreen)video.webkitEnterFullscreen();
    else window.location.href="assembly.mp4";
  }catch(e){if(video.webkitEnterFullscreen)video.webkitEnterFullscreen()}
}
list.onclick=e=>choose(e.target.closest("button[data-time]"));
$("prev").onclick=()=>choose(shots[current-1]);
$("next").onclick=()=>choose(shots[current+1]);
$("play").onclick=video.onclick=toggle;
$("expand").onclick=expand;
$("rate").onchange=e=>{video.playbackRate=parseFloat(e.currentTarget.value)};
$("review").onclick=()=>{
  review=!review;
  $("tip").hidden=!review;$("review").setAttribute("aria-pressed",review);
  arm(video.currentTime);
};
seek.oninput=()=>jump(Number(seek.value));
document.addEventListener("keydown",e=>{
  if(e.metaKey||e.ctrlKey||e.altKey||e.target.matches("input,select"))return;
  if(e.code==="Space"&&!e.target.matches("button,a"))toggle();
  else if(e.key==="ArrowLeft"||e.key==="ArrowRight"){
    const dir=e.key==="ArrowRight"?1:-1;
    choose(e.shiftKey?chapters[chapter+dir]:shots[current+dir]);
  }else if(e.key.toLowerCase()==="k")toggle();
  else if(e.key.toLowerCase()==="f")expand();
  else return;
  e.preventDefault();
});
// Keep the space bar available to the player after a pointer click.
document.addEventListener("mousedown",e=>{
  if(e.target.closest("button"))e.preventDefault();
});
video.onplay=video.onpause=video.onended=playback;
video.onloadedmetadata=video.ondurationchange=meta;
video.ontimeupdate=video.onseeked=refresh;
video.onerror=()=>{$("problem").hidden=false};
video.controls=false;$("controls").hidden=false;
mark(0);meta();playback();
if(video.error)video.onerror();
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "index.html")
    output = parser.parse_args().out
    source = output.parent / "chapters.json"
    if not source.is_file():
        source = HERE / "chapters.json"
    chapters = json.loads(source.read_text(encoding="utf8"))
    summary, rows = chapter_buttons(chapters)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(PAGE.replace("@@COUNT@@", summary).replace("@@BUTTONS@@", rows), encoding="utf8")
    print(output)


if __name__ == "__main__":
    main()
