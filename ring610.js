"use strict";
const $ = id => document.getElementById(id);
const all = q => [...document.querySelectorAll(q)];
const yuan = x => "¥" + Number(x).toFixed(2);
const element = (type,text="",style="") => {
  const node = document.createElement(type);
  node.textContent = text;
  if (style) node.className = style;
  return node;
};

function startFilm(){
  const film=$("film"), trigger=$("play"), box=film.parentElement;
  const chapters=all("#chapters button"), voice=$("voice-chapter");
  let tracks=all("#film track");
  const language=$("film-language");
  const status=$("film-status");
  let portrait=false, pending=null, fallback=null, request=0;
  let startup=null;
  const disarm=()=>{startup=null;};
  const voiceTime=()=>Number(portrait?voice.dataset.vertical:voice.dataset.time);
  const voiceLabel=()=>portrait?"00:25.4":"00:44";
  function showPlay(at=null,resume=false){
    disarm();
    fallback=at;
    trigger.hidden=false;
    film.controls=resume;
    if(resume){
      const stamp="00:"+(at??film.currentTime).toFixed(1).padStart(4,"0").replace(/\.0$/,"");
      trigger.querySelector(".play-label").textContent="继续播放";
      trigger.querySelector("b").textContent=stamp;
      status.textContent="播放已暂停，点击“继续播放”可从 "+stamp+" 继续。";
      return;
    }
    const chapter=at===voiceTime();
    trigger.querySelector(".play-label").textContent=chapter?"播放英语示例":"播放影片";
    trigger.querySelector("b").textContent=chapter?voiceLabel():(portrait?"00:38":"00:58");
  }
  // A source change can interrupt the first seek or pause immediately after "playing".
  // Only offer a button. Never call play() again without another gesture.
  function interrupted(){
    if(!startup || !film.paused || film.ended || film.error)return;
    const {at,locating}=startup;
    disarm();
    if(locating && (pending!==null || film.seeking))showPlay(at,true);
    else if(Math.abs(film.currentTime-at)<=.25)showPlay(null,true);
  }
  function highlight(){
    const now=film.currentTime;
    if(startup && pending===null && !film.seeking && now>startup.at+.25)disarm();
    chapters.forEach((node,i)=>{
      const start=node===voice?voiceTime():Number(node.dataset.time);
      const end=node===voice?start+10:Number(chapters[i+1].dataset.time);
      const active=(!portrait || node===voice) && now>=start && now<end;
      node.classList.toggle("current",active);
      node.setAttribute("aria-pressed",String(active));
    });
  }
  function seek(){
    if(pending!==null && film.readyState>=1){
      film.currentTime=pending;
      pending=null;
      highlight();
    }
  }
  function playAt(seconds=null){
    const ticket=++request;
    startup={at:seconds??(film.ended?0:film.currentTime),locating:seconds!==null};
    status.textContent="";
    pending=seconds;
    if(pending!==null && film.readyState===0) film.preload="metadata";
    seek();
    // Keep play() in the click handler. A pasted #voice link may need a gesture.
    film.play().catch(err=>{
      if(ticket!==request)return;
      if(err.name==="AbortError")return interrupted();
      disarm();
      if(err.name==="NotAllowedError"){
        showPlay(seconds);
        status.textContent=seconds===voiceTime()
          ?"点击“播放英语示例”，从 "+voiceLabel()+" 开始。":"请点击播放器中的播放按钮。";
      }else{
        trigger.hidden=true;
        film.controls=true;
        status.textContent="当前浏览器未能播放。可用单独播放入口打开 MP4。";
      }
    });
  }
  function playVoice(){
    if(location.hash!=="#voice")history.pushState(null,"","#voice");
    box.scrollIntoView({block:"start"});
    playAt(voiceTime());
  }
  function chooseLanguage(code){
    for(const track of tracks)track.track.mode=track.srclang===code?"showing":"disabled";
    language.value=code;
  }
  language.addEventListener("change",()=>chooseLanguage(language.value));
  film.textTracks?.addEventListener("change",()=>{
    language.value=tracks.find(t=>t.track.mode==="showing")?.srclang || "";
  });
  // Capture input before the click handler arms a new launch, including native controls.
  document.addEventListener("pointerdown",disarm,true);
  document.addEventListener("keydown",disarm,true);
  trigger.addEventListener("click",()=>playAt(fallback));
  film.addEventListener("play",()=>{
    if(film.paused)return;
    trigger.hidden=true;film.controls=true;status.textContent="";
  });
  film.addEventListener("pause",interrupted);
  film.addEventListener("seeked",()=>{
    if(startup && pending===null && !film.seeking)startup.locating=false;
    // Once a seek finishes, continue from the frame the user can see, even after scrubbing.
    if(!trigger.hidden && film.controls && film.paused && !film.ended && pending===null && !film.seeking)
      showPlay(null,true);
  });
  film.addEventListener("click",()=>{ if(!film.controls && (film.paused||film.ended)) playAt(fallback); });
  film.addEventListener("loadedmetadata",seek);
  film.addEventListener("ended",()=>showPlay());
  film.addEventListener("timeupdate",highlight);
  chapters.forEach(btn=>btn.addEventListener("click",()=>{
    if(btn===voice)return playVoice();
    if(location.hash==="#voice")history.replaceState(null,"","#product");
    playAt(Number(btn.dataset.time));
  }));
  $("vertical").addEventListener("click",()=>{
    ++request;
    disarm();
    pending=null;
    film.pause();
    const code=language.value;
    portrait=!portrait;
    const base="media/"+(portrait?"short":"promo")+"-v0.6.10-voice";
    box.classList.toggle("short",portrait);
    chapters.forEach(btn=>{btn.hidden=portrait && btn!==voice;});
    voice.querySelector("i").textContent=voiceLabel();
    film.poster="media/"+(portrait?"short":"cover")+"-v0.6.10.jpg";
    film.setAttribute("aria-label","Light Ring v0.6.10 "+(portrait?"竖版":"横版")+"宣传片");
    $("openfilm").href=base+".mp4";
    $("vertical").textContent=portrait?"切换横版 · 58 秒":"切换竖版 · 38 秒";
    // A disabled track can retain its old parsed cues after a src change.
    // Replace both nodes so the other cut never inherits the previous timeline.
    tracks=tracks.map(old=>{
      old.track.mode="disabled";
      const fresh=old.cloneNode(false);
      fresh.src=base+"."+fresh.srclang+".vtt";
      old.replaceWith(fresh);
      return fresh;
    });
    film.querySelector("source").src=base+".mp4";
    film.preload="none";
    film.load();
    chooseLanguage(code);
    showPlay(location.hash==="#voice"?voiceTime():null);
    status.textContent="";
    highlight();
    $("product").scrollIntoView();
  });
  $("chapters").hidden=false;
  $("vertical").hidden=false;
  $("subtitle-tools").hidden=false;
  showPlay();
  highlight();
  all('a[href="#voice"]').forEach(link=>link.addEventListener("click",event=>{
    if(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)return;
    event.preventDefault();
    playVoice();
    (trigger.hidden?film:trigger).focus({preventScroll:true});
  }));
  addEventListener("hashchange",()=>{if(location.hash==="#voice")playVoice();});
  if(location.hash==="#voice")playVoice();
}

function startAgent(){
  const film=$("agent-film"), product=$("film"), button=$("agent-play");
  if(!film)return;
  const jump=$("agent-jump"), status=$("agent-status"), language=$("agent-language");
  const tracks=all("#agent-film track");
  let pending=null, request=0;
  // Keep the concept clip independent of the product film's horizontal/vertical cuts.
  for(const [current,other] of [[film,product],[product,film]]){
    current.addEventListener("play",()=>{
      if(!current.paused && !other.paused)other.pause();
    });
  }
  addEventListener("hashchange",()=>{
    if(location.hash==="#agent" && !product.paused)product.pause();
  });
  function seek(){
    if(pending!==null && film.readyState>=1){
      film.currentTime=pending;
      pending=null;
    }
  }
  function sync(){
    button.textContent=film.ended?"重新播放":!film.paused?"暂停":film.currentTime?"继续播放":"播放演示";
    if(!film.paused)status.textContent="";
  }
  function play(){
    const ticket=++request;
    status.textContent="";
    if(!product.paused)product.pause();
    if(pending!==null && !film.readyState)film.preload="metadata";
    seek();
    film.play().catch(err=>{
      if(ticket!==request || err.name==="AbortError")return;
      sync();
      status.textContent=err.name==="NotAllowedError"
        ?"请点击播放器中的播放按钮。":"当前浏览器未能播放，可单独打开 1080p 影片。";
    });
  }
  film.addEventListener("loadedmetadata",seek);
  for(const event of ["play","pause","ended","seeked"])film.addEventListener(event,sync);
  button.addEventListener("click",()=>film.paused?play():film.pause());
  // Leave the selected option in place while navigating with the arrow keys.
  jump.addEventListener("blur",()=>{jump.value="";});
  jump.addEventListener("pointerdown",()=>{jump.value="";});
  jump.addEventListener("change",()=>{
    if(jump.value==="")return;
    pending=Number(jump.value);
    if(document.activeElement!==jump)jump.value="";
    play();
  });
  language.addEventListener("change",()=>{
    for(const t of tracks)t.track.mode=t.srclang===language.value?"showing":"disabled";
  });
  film.textTracks?.addEventListener("change",()=>{
    language.value=tracks.find(t=>t.track.mode==="showing")?.srclang || "";
  });
  button.hidden=jump.hidden=$("agent-subtitles").hidden=false;
  sync();
}

function initTiming(data){
  const select=$("timing-mode"), chart=$("timing");
  const ms=value=>(value/1000).toFixed(3)+" ms";
  for(const id of ["stock","voice"]){
    const group=document.createElement("optgroup");
    group.label=id==="stock"?"默认玩法":"可选语音";
    for(const mode of data.modes.filter(m=>m.profile===id)){
      group.append(new Option(mode.label,mode.id));
    }
    select.append(group);
  }
  function update(){
    const mode=data.modes.find(m=>m.id===select.value);
    $("timing-floor").textContent=ms(mode.floor_us);
    $("timing-extra").textContent=ms(mode.peak_us-mode.floor_us);
    $("timing-budget").textContent=ms(mode.slack_us);
    $("timing-peak").textContent=ms(mode.peak_us);
    $("timing-ops").textContent=Math.round(mode.events).toLocaleString("en-US");
    chart.style.setProperty("--peak",100*mode.peak_us/data.period_us+"%");
    chart.style.setProperty("--floor",100*mode.floor_us/data.period_us+"%");
    $("timing-open").href="compute/v0.6.10/?mode="+mode.id+"&load=loaded";
  }
  select.value="sound";
  select.addEventListener("change",update);
  update();
  chart.hidden=false;
}

function initParts(data) {
  const count=6, find=$("find"), scope=$("scope");
  let page=0;
  function matches(p,query) {
    if(scope.value && !(scope.value==="库存不足" ? p.missing>0 : p.lib===scope.value))return false;
    if(!query)return true;
    if(/^[a-z]{1,4}\d+$/i.test(query))return p.code===query || Object.hasOwn(p.loc,query);
    return [p.code,p.name,p.brand,p.package,p.catalog,p.note,p.lib,...Object.keys(p.loc)]
      .some(s=>s.toUpperCase().includes(query));
  }
  function detail(p,q){
    const wrapper=element("details","","part");
    const head=element("summary");
    const pins=Object.keys(p.loc), exact=Object.hasOwn(p.loc,q);
    const refs=exact?q:pins.length>4?pins[0]+" … "+pins.at(-1):pins.join(", ");
    const add=(a,b,c="")=>{
      const block=element("span",a,c);
      block.append(element("small",b));
      head.append(block);
    };
    add(p.name,p.brand+" · "+p.package);
    add(p.code,p.lib);
    add(refs,pins.length+" 位 / 板");
    add(p.qty+" / "+p.plan,"净需 / 备料");
    const supplied=p.code==="C543790";
    add(yuan(p.cost),supplied?"客供 · 公库 "+p.stock+" 颗":"库存 "+p.stock.toLocaleString("zh-CN"),p.missing?"low":"");
    const panel=element("div","","part-body");
    panel.append(element("p",[p.note,p.catalog?"原厂目录号 "+p.catalog:"", "五套计划备料 "+p.plan+" 件",
      (supplied?"公库净缺 "+(p.qty-p.stock)+" 颗，按同型号客供剪带 ":"备料档 ")+"¥"+p.price+"/件",
      supplied?"外购库存快照 "+p.pricingStock.toLocaleString("zh-CN")+" 颗，待核连续带及入库":""].filter(Boolean).join("　·　")));
    const links=element("div","","links");
    const sources=[["嘉立创 SMT ↗",p.smt],["立创商城 ↗",p.shop]];
    if(supplied) sources.unshift(["DigiKey 剪带 ↗",p.source]);
    for(const [title,url] of sources){
      const a=element("a",title);
      a.href=url;
      links.append(a);
    }
    panel.append(links);
    const t=element("table");
    const hr=t.createTHead().insertRow();
    for(const h of ["位号","面别","X / mm","Y / mm","角度","开口"])hr.append(element("th",h));
    const body=t.createTBody();
    for(const r of exact?[q]:pins){
      const [side,x,y,deg,paste]=p.loc[r];
      const row=body.insertRow();
      for(const v of [r,side==="Top"?"正面":"背面",Number(x).toFixed(3),Number(y).toFixed(3),Number(deg).toFixed(1)+"°",paste])row.append(element("td",v));
    }
    panel.append(t);
    if (exact && pins.length>1) {
      const btn=element("button","显示此料 "+pins.length+" 个位置","quiet");
      btn.addEventListener("click",()=>{ find.value=p.code; draw(0); });
      panel.append(btn);
    }
    wrapper.append(head,panel);
    return wrapper;
  }
  function draw(next=0) {
    const q=find.value.trim().toUpperCase();
    const matchesNow=data.filter(p=>matches(p,q));
    const n=matchesNow.length, pages=Math.ceil(n/count);
    page=Math.max(0,Math.min(pages-1,next));
    const rows=matchesNow.slice(page*count,(page+1)*count).map(p=>detail(p,q));
    if(n===1)rows[0].open=true;
    if(!n)rows.push(element("p","未找到匹配的贴片料。可检查筛选条件，后焊器件见含手装与选件的清单。","empty"));
    $("items").replaceChildren(...rows);
    $("found").textContent=n+" 种料 · 五套备料 "+matchesNow.reduce((sum,p)=>sum+p.plan,0).toLocaleString("zh-CN")+" 件";
    $("pager").hidden=pages<=1;
    $("page").textContent=(page+1)+" / "+pages;
    $("back").disabled=page===0;
    $("next").disabled=page+1>=pages;
  }
  find.addEventListener("input",()=>draw());
  scope.addEventListener("change",()=>draw());
  $("clear").addEventListener("click",()=>{scope.value="";find.value="";draw();find.focus();});
  for(const id of ["back","next"])$(id).addEventListener("click",()=>{
    draw(page+(id==="back"?-1:1));$("bom").scrollIntoView();
  });
  all("[data-part]").forEach(btn=>btn.addEventListener("click",()=>{
    scope.value=""; find.value=btn.dataset.part;draw();
  }));
  draw();
}

function initPrint({subtotal,prints}){
  function setHours(h){
    const price=k=>prints[k][h];
    const pieces=["rear-closed","front","button","baffle","upper"];
    pieces.forEach((id,i)=>{$("print-rows").rows[i].cells[3].textContent=yuan(subtotal[h][id]);});
    $("eta").textContent="5 套正式件 · "+h+" 小时";
    $("print-sum").textContent=yuan(price("five"));
    $("per-print").textContent="每套 "+yuan(price("five")/5);
    $("with-tools").textContent=yuan(price("tools"));
    $("with-tests").textContent=yuan(price("three"));
    $("receipt").href="v0.6.10/production/evidence/"+({"120":"five","72":"fast","48":"rush"})[h]+".png";
    all("[data-hours]").forEach(btn=>btn.setAttribute("aria-pressed",String(btn.dataset.hours===h)));
  }
  all("[data-hours]").forEach(btn=>btn.addEventListener("click",()=>setHours(btn.dataset.hours)));
  setHours("120");
}

function initHeat(data){
  const chart=$("chart"), ctx=chart.getContext("2d"), select=$("scenario"), cursor=$("cursor");
  const colors=["#77f1d2","#ffa975","#8bbcff"], names=["电芯","PCB","外壳"];
  const readings={
    desk:"满电起步。第 900 秒由中亮切到低亮，板温随即回落，电芯继续缓慢升温。",
    under:"厚电池包，两路板温都低读 0.5 °C。约第 880.1 秒热退档，电芯峰值出现在第 887 秒。",
    occluded:"厚包、接触降效和板温低读 0.5 °C 的基础上，桌面隔热，上表面局部遮挡。电芯热点距 40 °C 目标仅约 1.18 °C，需要重点做实物复测。",
    t30:"约第 288.1 秒退档，随后有三次保护性熄灯，实际发光时间合计约 50.91 分钟。",
    t35:"约第 83.1 秒退低亮，第 122.1 秒限至 30 mA，第 302.1 秒熄灯，约第 602 秒关机。电芯峰值出现在关机后。",
    t40:"启动时已经达到板温保护门限。约亮 26 秒，电芯峰值超过 40 °C。此工况仅用于观察保护逻辑。",
    usb:"初始电量 25%，USB-C 高电流广播下冷启动。第 21.1 秒进入 USB100 热锁。未确认电池可带载，灯保持熄灭。"
  };
  const temp=n=>(n/100).toFixed(2)+" °C";
  const fmt=t=>String(Math.floor(t/60)).padStart(2,"0")+":"+String(t%60).padStart(2,"0");
  const samples=()=>data[select.value].samples;
  const clamp=(x,lo,hi)=>Math.min(hi,Math.max(lo,x));
  function setTime(t) {
    cursor.value=String(t);
    $("clock").textContent=fmt(t);
    cursor.setAttribute("aria-valuetext",Math.floor(t/60)+" 分 "+t%60+" 秒");
    $("reading").replaceChildren(...samples()[t].map((value,i)=>{
      const span=element("span",names[i]+" "+temp(value));
      span.style.setProperty("--line",colors[i]);return span;
    }));
    paint();
  }
  function paint(){
    const W=chart.clientWidth,H=chart.clientHeight,dpr=Math.min(devicePixelRatio,3);
    if(!W||!H)return;
    chart.width=Math.round(W*dpr);chart.height=Math.round(H*dpr);
    ctx.scale(dpr,dpr);
    const a=samples(),lo=25,hi=50,L=34,R=16,T=29,B=33;
    const x=t=>L+t*(W-L-R)/3600, y=c=>T+(hi-c)*(H-T-B)/(hi-lo);
    const line=(x1,y1,x2,y2,c,dash=[])=>{
      ctx.strokeStyle=c;ctx.lineWidth=1;ctx.setLineDash(dash);
      ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke();ctx.setLineDash([]);
    };
    ctx.font="12px system-ui,sans-serif";ctx.textAlign="right";
    for(let c=lo;c<=hi;c+=5){
      line(L,y(c),x(3600),y(c),c===40?"#b58065":"#315061",c===40?[5,5]:[]);
      ctx.fillStyle=c===40?"#ffcfa5":"#b5cbd4";
      ctx.fillText(c,L-9,y(c)+4);
    }
    ctx.fillStyle="#b5cbd4";ctx.fillText("°C",L-9,15);ctx.textAlign="center";
    for(let t=0;t<=3600;t+=900)ctx.fillText(t/60,x(t),H-10);
    ctx.textAlign="right";ctx.fillText("分钟",W-R,15);
    if(select.value==="desk"){
      line(x(900),T,x(900),y(25),"#9bb2bb",[4,4]);
      ctx.fillStyle="#cee0e5";ctx.textAlign="left";ctx.fillText("退至低亮",x(900)+5,T+16);
    }
    const t=Number(cursor.value);
    line(x(t),T,x(t),y(lo),"#d3eaf0");
    for(const i of [1,2,0]){
      ctx.beginPath();ctx.lineWidth=i===0?2.9:2;ctx.strokeStyle=colors[i];ctx.lineJoin="round";
      for(let k=0;k<a.length;k++)ctx.lineTo(x(k),y(a[k][i]/100));
      ctx.stroke();
      ctx.fillStyle=colors[i];ctx.beginPath();ctx.arc(x(t),y(a[t][i]/100),4,0,Math.PI*2);ctx.fill();
    }
  }
  function load(){
    const key=select.value;
    const peaks=names.map((name,i)=>{
      const row=element("div");
      const peak=Math.max(...samples().map(a=>a[i]));
      row.style.setProperty("--line",colors[i]);
      row.append(element("small",name+" 峰值"),element("strong",temp(peak)));
      return row;
    });
    $("metrics").replaceChildren(...peaks);
    $("event").textContent=readings[key];$("deep").href="thermal/v0.6.10/#"+key;
    setTime(key==="desk"?900:data[key].peak);
  }
  $("plot-still").hidden=true;$("heat-panel").hidden=false;
  cursor.addEventListener("input",()=>setTime(Number(cursor.value)));
  chart.addEventListener("pointerdown",ev=>{
    setTime(Math.round(3600*clamp((ev.offsetX-34)/(chart.clientWidth-50),0,1)));
  });
  select.addEventListener("change",load);
  new ResizeObserver(paint).observe(chart);
  load();
}

function markLink(){
  const links=all("nav a");
  const limit=document.querySelector("header").getBoundingClientRect().height+85;
  let last=links[0];
  for(const a of links)if($(a.hash.slice(1)).getBoundingClientRect().top<=limit)last=a;
  if(scrollY+innerHeight>=document.documentElement.scrollHeight-3)last=links.at(-1);
  for(const a of links){
    if(a===last)a.setAttribute("aria-current","location");
    else a.removeAttribute("aria-current");
  }
}
startAgent();
startFilm();
if(window.ringData610){ initParts(ringData610.parts); initPrint(ringData610); }
if(window.temperatures610) initHeat(temperatures610);
if(window.ringData610?.compute) initTiming(ringData610.compute);
addEventListener("scroll",markLink,{passive:true});
addEventListener("resize",markLink);
markLink();
