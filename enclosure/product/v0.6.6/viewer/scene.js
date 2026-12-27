const $ = id=>document.getElementById(id), stage=$("stage"), view=$("view");
const D=Math.PI/180, dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2], add=(a,b,k=1)=>a.map((x,i)=>x+k*b[i]);
const limit=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));

const shapes=[...archive.parts,...archive.fixtures];
async function unpack(){
if(archive.compressed&&typeof DecompressionStream==="undefined"){
  throw Error("请用新版浏览器打开此文件，以读取内嵌的压缩模型。");
}
for(const m of shapes){
  const s=atob(m.data);delete m.data;
  let raw=new Uint8Array(s.length);
  for(let i=0;i<s.length;i++)raw[i]=s.charCodeAt(i);
  if(archive.compressed){
    const stream=new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate"));
    raw=new Uint8Array(await new Response(stream).arrayBuffer());
  }
  if(raw.length!==16*m.vertices+m.stride*m.triangles*3)throw Error("装配数据不完整，请重新打开。");
  m.v=raw.subarray(0,16*m.vertices);m.i=new (m.stride===2?Uint16Array:Uint32Array)(raw.buffer,m.v.length);
  if(m.name==="front")prepareArm(m);
  if(m.name==="lift"){
    const axis=[Math.cos(m.angle*D),Math.sin(m.angle*D)];
    m.flex=new Float32Array(2*m.vertices);
    for(let i=0;i<m.vertices;i++)m.flex.set(axis,2*i);
  }
  m.rgb=m.color.match(/../g).map(c=>parseInt(c,16)/255);
}
}
function basis(a,b,flip=false){
  a*=D;b*=D;const sign=flip?-1:1;
  right=[-Math.sin(a)*sign,Math.cos(a)*sign,0];
  up=[-Math.sin(b)*Math.cos(a)*sign,-Math.sin(b)*Math.sin(a)*sign,Math.cos(b)*sign];
  eye=[Math.cos(b)*Math.cos(a),Math.cos(b)*Math.sin(a),Math.sin(b)];
}
function spin(x,y){
  const turn=(a,b,t)=>[add(a.map(v=>v*Math.cos(t)),b,Math.sin(t)),add(b.map(v=>v*Math.cos(t)),a,-Math.sin(t))];
  [right,eye]=turn(right,eye,x);[up,eye]=turn(up,eye,-y);
}
function project(p){
  const d=add(p,center,-1);
  return [cx+scale*dot(right,d),cy-scale*dot(up,d)];
}
const {lock,mic,holes,vents}=archive;
const heads=lock.heads_xyz_mm,padPoints=lock.foam_centers_mm;
const filmGap=lock.screw_tip_z_mm-lock.film_face_z_mm;
const screwTop=lock.ear_top_mm+lock.screw_head_h_mm;
const seatThickness=lock.washer_od_id_t_mm[2];
const locations={bolt:0,pad:0};
const onTray=new Set(["cradle","pack","install","spacer","guide","fix","withdraw"]);
const nutBottom=lock.nut_z_mm-archive.nutHeight,nutCenter=nutBottom+archive.nutHeight*.5;
const nutFloat=nutBottom-lock.shell_floor_z_mm-lock.cradle_projection_mm;
const protrusion=nutBottom-(lock.ear_top_mm-lock.screw_length_mm);
const mainGap=lock.upper_base_mm-lock.lower_top_mm;
const peakStart=lock.clip_peak_mm-lock.clip_set_mm;
// The exported lid is seated. Deflect only the three cantilevers, never their sockets.
function weight(r,z){
  if(r<37||r>39||z>lock.arm_root_z_mm)return 0;
  const u=limit((lock.arm_root_z_mm-z)/(lock.arm_root_z_mm-lock.arm_neck_z_mm),0,1);
  return .5*u*u*(3-u);
}
function prepareArm(m){
  const xyz=new Float32Array(m.v.buffer,0,4*m.vertices);
  const axes=lock.angles_deg.map(a=>[Math.cos(a*D),Math.sin(a*D)]);
  m.flex=new Float32Array(2*m.vertices);
  const moved=[0,0,0];
  for(let i=0;i<m.vertices;i++){
    const x=xyz[4*i],y=xyz[4*i+1],z=xyz[4*i+2];
    for(let j=0;j<axes.length;j++){
      const [c,s]=axes[j];
      if(Math.abs(y*c-x*s)>lock.clip_width_mm/2+.0001)continue;
      const u=weight(x*c+y*s,z);
      if(!u)continue;
      m.flex[2*i]=-c*u;m.flex[2*i+1]=-s*u;
      moved[j]++;
    }
  }
  if(moved.some(n=>n<12))throw Error("上盖弹臂数据不完整。");
}
const deflection=s=>Math.max(0,Math.min(lock.clip_set_mm+s,lock.clip_peak_mm,lock.clip_clear_lift_mm-s));
const liftHeight=()=>shown.back?(distance("lid")-distance("back")):lock.clip_clear_lift_mm;
const freeTravel=lock.foam_thickness_mm-lock.foam_compressed_mm;
const padSeat=lock.foam_land_z_mm;
const padExpansion=()=>shown.lid?Math.min(freeTravel,distance("lid")):freeTravel;
const armOffset=()=>deflection(liftHeight())-lock.clip_set_mm;
// Same three-tool path as aids.py. q is outward distance from each depth stop.
const wedgeOut=()=>1.1*(1-spread);
const displacement=m=>m.group==="lift"?wedgeOut():m.group==="lid"?armOffset():0;
// Intersected profiles run 0.12 µm off the centre plane to avoid mesh edges.
// The camera sees the cut cap only when looking from the discarded side.
const atBolt=()=>mode==="screw"&&(tab===3||tab===4);
const cutting=()=>!custom&&(atBolt()||isClip()&&(tab===0||tab===3));
const cutKey=()=>tab===3?"pad":"bolt";
const profile=()=>archive.planes[cutKey()];
const cutIndex=()=>atBolt()?locations[cutKey()]:Number(mode.slice(-1))-1;
const cutAngle=()=>atBolt()?profile().angles[cutIndex()]:lock.angles_deg[cutIndex()];
function renderable(m){
  if(m.group==="lift")return !custom&&mode==="pry";
  if(m.group==="cradle")return !custom&&step>=0&&onTray.has(mode);
  return shown[m.group]&&(!cutting()||!atBolt()||m.name in profile().profiles);
}
const sectionColors={rear:"#6784a0",front:"#e79e58",baffle:"#33b9ac",upper:"#f4ae50",
  cushions:"#63aff7",screws:"#f7d28a",nuts:"#d89a40",pcb:"#167363",retainers:"#9abacc",spacers:"#88cff9"};
function cutPlane(){
  if(!cutting())return [0,0,1];
  const a=cutAngle()*D;
  return [Math.sin(a),-Math.cos(a),-archive.slicePlane];
}
function section(){
  const cut=$("cutArtwork");
  if(!cutting()){cut.replaceChildren();return}
  const s=liftHeight(),d=deflection(s),off=d-lock.clip_set_mm;
  const index=cutIndex(),axis=cutAngle();
  const [nx,ny,plane]=cutPlane(),caps=[];
  if(eye[0]*nx+eye[1]*ny>.001){
    const sections=atBolt()?profile().profiles:archive.sections;
    for(const [name,loops] of Object.entries(sections)){
      const m=shapes.find(o=>o.name===name);
      if(!renderable(m))continue;
      const color=atBolt()&&name==="front"?"#c6d3dd":sectionColors[name];
      const paths=loops[index];
      const p=paths.map(loop=>"M"+loop.map(([r,z])=>{
        const x=!atBolt()&&name==="front"?r-weight(r,z)*off:r;
        const h=z+offsetOf(m)+padGain(m)*(z-padSeat);
        const coord=add(at(axis,x,h),[nx,ny,0],plane);
        return project(coord).map(v=>v.toFixed(3)).join(",");
      }).join("L")+"Z").join("");
      caps.push('<path fill-rule="evenodd" fill="'+color+'" d="'+p+'"/>');
    }
  }
  cut.innerHTML=caps.join("");
  if(tab===0){
    for(const [name,id] of [["rear","sectBack"],["front","sectLid"]]){
      const paths=archive.sections[name][index];
      const p=paths.map(loop=>"M"+loop.map(([r,z])=>name==="front"?
        (r-weight(r,z)*off).toFixed(5)+","+(z+s).toFixed(5):r+","+z).join("L")+"Z").join("");
      $(id).setAttribute("d",p);
    }
    $("delta").value="向心位移 "+d.toFixed(2)+" mm";
  }
}
function gauge(){
  const t=lock.foam_compressed_mm+padExpansion();
  $("gauge").value=mode==="screw"&&tab===3?t.toFixed(2)+" mm · "+Math.round(100*(1-t/lock.foam_thickness_mm))+"%":
    mode==="pry"?"抬高 "+distance("lid").toFixed(2)+" mm":isClip()?distance("lid").toFixed(2)+" mm":Math.round(spread*100)+"%";
}

const palette={
  lid:"上盖",key:"按键帽",tube:"导音管",cushion:"弹性压垫",upper:"上环",
  fix:"半圆头螺钉",guide:"四耳下架",spacer:"绝缘垫",board:"主板",probe:"RT2 探头",
  pack:"电池样块",back:"底座",nuts:"六角螺母",tape:"防掉贴",pads:"防滑脚垫"
};
const all=Object.keys(palette), shown=Object.fromEntries(all.map(k=>[k,true]));
const lidSet=["lid","key"], pcbSet=["board","probe"];
const baseSet=["back","nuts","tape","pads"], loaded=[...baseSet,"pack",...pcbSet];
const locked=[...loaded,"spacer","guide","fix"];
const codes={
  fit:"M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0M18 12a6 6 0 1 1-12 0a6 6 0 1 1 12 0M6 12H2m16 0h4M12 6V2m0 16v4",
  face:"M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0M12 5v1m0 12v1M5 12h1m12 0h1M7 7l1 1m8 8l1 1M7 17l1-1m8-8l1-1",
  reverse:"M7 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M9 2v3m6-3v3M2 9h3m0 6H2M9 19v3m6 0v-3m4-4h3m0-6h-3M9 9h6v6H9z",
  shell:"M2 10v5c0 6 20 6 20 0v-5M22 10a10 5 0 1 1-20 0a10 5 0 1 1 20 0M16 10a4 2 0 1 1-8 0a4 2 0 1 1 8 0",
  explode:"M12 2l10 5-10 5L2 7zM2 12l10 5 10-5M2 17l10 5 10-5",
  screw:"M6 5h12v5H6zM10 10v10h4V10M10 14l4-1M10 17l4-1M10 20l4-1M10 5v2h4V5",
  xray:"M12 2v20M8 5H4v14h4M16 5h4v14h-4M17 9v6",
  ties:"M5 3v18h3V3zM16 3v18h3V3zM8 6h8v3H8z",
  mic:"M9 4v11h6V4zM3 20h18M3 4h4m10 0h4M12 2v16",
  rt:"M7 4h10v6l-5 5-5-5zM12 15v6M3 5h4m10 0h4M4 21h16",
  vent:"M3 6h18M3 18h18M7 10h10a2 2 0 1 1 0 4H7a2 2 0 1 1 0-4",
  usb:"M7 6h10a6 6 0 1 1 0 12H7A6 6 0 1 1 7 6M7 12h10",
  walk:"M9 6h12M9 12h12M9 18h12M2 5l2 2 2-3M2 11l2 2 2-3M2 17l2 2 2-3",
  close:"M6 6l12 12M6 18L18 6",less:"M5 12h14",more:"M5 12h14M12 5v14",
  reset:"M4 10a8.5 8.5 0 1 1 1.2 7M4 4v6h6",
  tag:"M4 17h2l8-9h6M6.5 17a2 2 0 1 1-4 0a2 2 0 1 1 4 0"
};
const icon=k=>'<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="'+codes[k]+'"/></svg>';
const views={fit:"隔光架",face:"PCB 灯面",reverse:"PCB 背面",shell:"整机",explode:"爆炸图"};
const closeups={screw:"四耳锁紧",ties:"上环配合",mic:"导音管",rt:"板温探头",vent:"侧槽挡片",usb:"USB-C"};
const steps=[
 ["nuts","底面嵌入螺母","先断电，翻转底座。四枚六角螺母分别嵌入深 "+(archive.baseDepth+lock.nut_z_mm).toFixed(2)+" 的底面凹位，核对方向和孔心，确认贴平。"],
 ["cradle","托住四枚螺母","首装须用紫色托具，以免螺母滑到窝底导致螺钉够不到。让缺口朝向 USB-C，四个高 "+lock.cradle_projection_mm.toFixed(2)+" 的托圈落入螺母窝，一起翻正。此时不能贴膜或装脚垫。"],
 ["pack","翻回底座试放电池","USB 开口朝自己。托圈将螺母下沉量限制在 "+nutFloat.toFixed(2)+"。用样块核对电池、两只电芯探头和引线空间，避开承板面，不得挤压电芯。"],
 ["install","从上方放入主板","确认板背 RT2 和引线固定。灯面朝上，USB 对准开口。主板落在支承面上，四孔对齐，不得强压。"],
 ["spacer","放置白色绝缘垫","四个安装孔各放一片 PA66 硬垫，内径 2.5、外径 5、厚 0.50。核对孔心和边缘，不得压住元件或焊点。禁用金属垫片。"],
 ["guide","对准下架的四个耳位","沿板面法向放入下架。四耳落在绝缘垫上，导音管定位圈对准进音孔。轻放检查，不要靠锁螺钉压平。"],
 ["fix","从灯面对角锁紧","M2 × 12 黄铜半圆头螺钉穿过下架耳位、硬垫和主板。手动起牙，试合后再对角分次拧紧。螺钉头内六角需试配平头细杆工具。"],
 ["withdraw","撤下托具","确认主板已固定，再翻转底座，沿轴向取下紫色托具。检查螺母贴平、螺尾未顶出，底窝内不能留下托圈。"],
 ["tape","封底并贴脚垫","托具已撤下。将四片绝缘防掉贴居中贴在平整外底，盖住六角窝，再把防滑脚垫贴入圆座。检查螺尾与贴膜的间隙。"],
 ["cushion","在上环底面贴四片软垫","翻转上环，清洁四个独立垫台。把 Ø3 软垫居中贴在垫台下表面，含胶自由厚 "+lock.foam_thickness_mm.toFixed(2)+"。不要贴在螺钉上。"],
 ["upper","让软垫落在下架平座上","将上环导音缺口朝左下，按四个平座对齐。轻放至软垫接触下架，检查环边无翘起，四片软垫均与螺钉头错开。"],
 ["tube","从上方装入导音管","上环就位后，把硅胶导音管放进下架的定位圈。下端对准主板进音孔，确认管口通畅。"],
 ["key","在上盖内放按键帽","翻转上盖，把按键帽放入中心导向环。检查声孔周围的密封面，扶住按键帽翻回。"],
 ["close","平行落下上盖","对齐定位唇、声孔和三处暗扣，再均匀下压。最后 "+freeTravel.toFixed(2)+" 行程由槽底压下上环。检查接缝和按键回弹，遇阻退回检查。"],
 ["pry","用三片塑料楔起盖","先断电。三处浅口轮流推进，保持上盖平行。楔片碰到止挡即停，此时上盖抬起 0.32，仍未完全脱扣。"],
 ["release","取盖、拔管、提上环","扶稳上盖沿轴向继续提起，退出三片工具，接住按键帽。从下架拔出导音管，再轻提上环。主板与下架保持锁紧。"]
];
const tints={guide:[.06,.52,.49],upper:[.89,.54,.17],cushion:[.23,.55,.94],spacer:[.91,.94,.98]};
const at=(a,r,z)=>[r*Math.cos(a*D),r*Math.sin(a*D),z];
let right,up,eye,center,sw,sh,scale,cx,cy,span;
let mode="fit",tab=0,step=-1,resume=-1,custom=false,spread=0,zoom=1,px=0,py=0;
let plain=false,labels=true,aligned=true,draw,travel={},solo="",xray=false,hiddenSet=[];
const isClip=()=>mode.startsWith("clip");
const paintOf=m=>!plain&&tints[m.group]||m.rgb;
function distance(group){
  // During removal the upper ring stays in place until the top cover is clear.
  const t=travel[group]||0;
  if(group==="nuts"&&step>=0){
    if(["pack","install","spacer","guide"].includes(mode))return -nutFloat;
    if(mode==="fix")return -Math.min(nutFloat,distance("fix"));
  }
  if(group==="lid"||group==="key"){
    if(mode==="pry")return limit(.8*(.52-wedgeOut()),0,.32);
    if(mode==="release")return .32+(t-.32)*spread;
    return t*spread;
  }
  const free=group==="upper"?padExpansion():0;
  if(mode==="release"){
    if(group==="upper"||group==="cushion")return free+t*limit((spread-.78)/.22,0,1);
    if(group==="tube")return t*limit((spread-.58)/.20,0,1);
  }
  return free+t*spread;
}
const offsetOf=m=>distance(m.group);
const padGain=m=>m.group==="cushion"?padExpansion()/lock.foam_compressed_mm:0;
const sumAt=(point,group)=>add(point,[0,0,distance(group)]);
function cutLayers(){
  // Hide the same layers in the right-hand portion of both rendering backends.
  const levels=[["lid","key",...(shown.lid?["back","tape","pads"]:[])],["upper","cushion"],
    ["tube"],["guide","fix","spacer"],["tape","pads"],["back"],["pack"],["probe"]];
  const active=all.filter(g=>shown[g]);
  hiddenSet=[];
  for(const level of levels){
    const picked=active.filter(k=>level.includes(k));
    if(picked.length&&picked.length<active.length){hiddenSet=picked;break}
  }
  if(cutting())hiddenSet=[];
  $("xray").hidden=!hiddenSet.length;
  if(!hiddenSet.length)xray=false;
  const title=hiddenSet.includes("back")&&hiddenSet.includes("lid")?"隐藏外壳":
    hiddenSet.includes("lid")?"隐藏上盖":hiddenSet.includes("back")?"隐藏底座":
    hiddenSet.map(k=>palette[k]).join("、");
  $("revealed").textContent="右侧 · "+(title.startsWith("隐藏")?"":"隐藏")+title;
  $("xray").setAttribute("aria-pressed",String(xray));
  $("toggle").setAttribute("aria-pressed",String(labels&&!xray));
  $("split").hidden=!xray;
}
const visibleWidth=(m,w)=>xray&&hiddenSet.includes(m.group)?Math.round(w*$("sweep").valueAsNumber/100):w;
function showParts(keys){
  for(const k of all)$("part-"+k).checked=shown[k]=keys.includes(k);
  tally();
}
function tally(){
  const active=all.filter(k=>shown[k]);
  $("tally").textContent=active.length+" / "+all.length;
  $("colorKey").hidden=!(shown.guide&&shown.upper)||plain;
  for(const b of document.querySelectorAll("[data-solo]"))
    b.setAttribute("aria-pressed",String(active.length===1&&active[0]===b.dataset.solo));
  cutLayers();
}
function switchTabs(list){
  const e=$("sub");
  if(e.dataset.tabs!==list.join("|")){
    e.replaceChildren();e.dataset.tabs=list.join("|");
    list.forEach((label,i)=>{
      const b=document.createElement("button"); b.textContent=label;
      b.onclick=()=>select(mode,i,step);e.append(b);
    });
  }
  [...e.children].forEach((b,i)=>b.setAttribute("aria-pressed",String(tab===i)));
}
// Positive Y points up on the LED face. Invert Y once for the SVG map.
function showLocations(){
  const visible=mode==="fit"||mode==="screw";
  $("locations").hidden=!visible;
  if(!visible)return;
  const selected=mode==="fit"?"":cutKey();
  const angle=selected?archive.planes[selected].angles[locations[selected]]:null;
  $("radial").textContent=angle===null?"灯面 · USB 向下":(selected==="pad"?"软垫":"螺钉")+" · "+(+angle.toFixed(2))+"°";
  $("ray").setAttribute("x2",angle===null?0:40*Math.cos(angle*D));
  $("ray").setAttribute("y2",angle===null?0:-40*Math.sin(angle*D));
  document.querySelectorAll("#sites [data-kind]").forEach(b=>{
    b.setAttribute("aria-pressed",String(selected===b.dataset.kind&&+b.dataset.n===locations[selected]));
  });
}
function initLocations(){
  let svg='<circle r="40" fill="#e8f1f3" stroke="#849ca5" stroke-width=".6"/>'+
    '<circle r="28.5" fill="none" stroke="#becfd5" stroke-width=".7"/>'+
    '<rect x="-5" y="36" width="10" height="4" rx="1.3" fill="#4e6772"/>'+
    '<text x="0" y="2.4" fill="#4e6772" font-size="7.5" text-anchor="middle">+</text>'+
    '<line id="ray" stroke="#385967" stroke-dasharray="2 1" stroke-width="1"/>';
  for(const [kind,positions] of [["bolt",holes],["pad",padPoints]]){
    positions.forEach(([x,y],i)=>{
      const angle=+archive.planes[kind].angles[i].toFixed(2);
      const hint=(kind==="bolt"?"螺钉":"软垫")+"剖面 "+angle+"°";
      svg+='<g tabindex="0" role="button" data-kind="'+kind+'" data-n="'+i+'" aria-label="'+hint+'" transform="translate('+x+' '+(-y)+')">'+
        '<title>'+hint+'</title><circle r="6.8" fill="transparent"/><circle r="3.65" class="dot"/></g>';
    });
  }
  $("sites").innerHTML=svg;
  for(const g of document.querySelectorAll("#sites [data-kind]")){
    g.onclick=()=>{
      const kind=g.dataset.kind;
      locations[kind]=+g.dataset.n;
      select("screw",kind==="pad"?3:4);
      if(innerWidth<=860)stage.scrollIntoView({block:"nearest"});
    };
    g.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();g.onclick()}};
  }
}
// User-initiated motion only. Every frame uses the same poses as the manual slider.
let playback=0;
function stopMotion(){
  if(playback)cancelAnimationFrame(playback);
  playback=0;$("play").textContent="演示";$("play").setAttribute("aria-pressed","false");
}
function setSpread(v,move=true){
  const slider=$("gap");
  slider.value=v*Number(slider.max);
  spread=slider.valueAsNumber/Number(slider.max);
  gauge();schedule(move);
}
function playMotion(){
  if(playback){stopMotion();return}
  const begin=performance.now(),start=mode==="release"&&spread===1?0:spread,end=start<=.5?1:0;
  const duration=mode==="release"?5200:isClip()?3400:2550;
  $("play").textContent="暂停";$("play").setAttribute("aria-pressed","true");
  function frame(now){
    const t=limit((now-begin)/duration,0,1);
    setSpread(start+(end-start)*t*t*(3-2*t),t<1);
    if(t===1)stopMotion();
    else playback=requestAnimationFrame(frame);
  }
  playback=requestAnimationFrame(frame);
}
function select(key,sub=0,n=-1){
  stopMotion();
  if(!key.startsWith("clip")&&key!=="pry")resume=-1;
  mode=key;step=n;tab=sub;spread=1;travel={};xray=false;
  aligned=true;custom=false;zoom=1;px=py=0;center=[0,0,0];span=0;
  let title,desc,tabs=[],caption="灯面朝上",parts=all,slider="";
  const lift=(keys,z)=>{for(const k of keys)travel[k]=z};
  basis(251,48);
  switch(mode){
    case "fit":{
      tabs=["分层","就位","下架"];
      parts=tab===2?locked:[...locked,"upper","cushion"];
      title=["双层隔光架","上环就位","下架锁紧"][tab];
      caption=["上盖已取下","上盖已取下","灯面朝上"][tab];
      desc=["四颗黄铜螺钉固定下架，四片软垫另有平座。拖动上环观察两组位置，选下方圆点查看剖面。",
        "上环与下架合拢。点击「透视」后拖动分界线，可对照上环下方的紧固位置。",
        "M2 × 12 半圆头螺钉从灯面穿入，四耳下方各有一片绝缘垫。上盖和上环拆下后，主板仍被固定。"][tab];
      if(tab===0){basis(250,33);lift(["upper","cushion"],22);slider="提起上环"}
      break;
    }
    case "nuts":case "cradle":case "withdraw":case "tape":
      basis(270,-65,true);caption="底座外侧";
      parts=mode==="tape"||mode==="withdraw"?locked:["back","nuts"];
      lift(mode==="nuts"?["nuts"]:mode==="tape"?["tape","pads"]:["cradle"],-8);
      slider=mode==="cradle"||mode==="withdraw"?"移出托具":"底面分离";spread=mode==="withdraw"?0:.83;break;
    case "pack":basis(270,57);parts=[...baseSet,"pack"];caption="底座内侧";break;
    case "install":basis(263,40);parts=loaded;lift(pcbSet,14);slider="主板抬高";spread=.65;break;
    case "spacer":parts=[...loaded,"spacer"];caption="绝缘垫就位";break;
    case "guide":parts=[...loaded,"spacer","guide"];lift(["guide"],11);slider="抬起下架";spread=.74;break;
    case "fix":parts=locked;lift(["fix"],13);slider="螺钉抬高";spread=.76;break;
    case "upper":parts=[...locked,"upper","cushion"];lift(["upper","cushion"],20);slider="提起上环";spread=.75;break;
    case "cushion":parts=["upper","cushion"];caption="上环底面";basis(270,-67,true);break;
    case "tube":parts=[...locked,"upper","cushion","tube"];center=[...mic,5.6];span=28;
      basis(232,46);lift(["tube"],8);slider="抬起导音管";caption="下架定位圈";spread=.92;break;
    case "key":basis(270,-57,true);parts=lidSet;caption="上盖内侧";break;
    case "close":basis(251,25);lift(lidSet,24);slider="提起上盖";spread=.68;break;
    case "release":basis(251,21);lift(lidSet,47);lift(["tube"],29);lift(["upper","cushion"],20);
      slider="提盖 → 拔管 → 提上环";caption="拆解顺序";break;
    case "face":
      basis(270,90);caption="灯面 · USB 向下";
      tabs=["灯珠","叠加下架","叠加双层"];
      parts=[...pcbSet,...(tab?["spacer","guide","fix"]:[]),...(tab===2?["upper","cushion"]:[])];
      title=tab?"隔光架与灯珠":"三圈灯珠";
      desc=tab?"观察灯珠与隔光架间的空间。使用右上角的透视开关，拖动分界线核对局部位置。":
        "主板直径 74。外、中、内三圈各有 36、24、16 颗 LED，中间是按键开关。保持 USB 朝下，便于核对正反面。";
      break;
    case "reverse":
      basis(270,-90,true);caption="板背 · USB 向下";
      tabs=["装有 RT2","移开探头"];parts=tab?["board"]:pcbSet;
      title="主板背面";desc="左右与灯面镜像。U7 为底进音麦克风，U9 为磁力计。器件为简化外形，未绘制铜线与丝印。";
      break;
    case "shell":
      tabs=["正面","外底","底座内","上盖内"];
      if(tab===0){
        basis(288,45);caption="灯面外侧";title="整机外观";
        desc="扩散上盖中央是按键帽。开启「透视」后左右拖动分界线，观察外壳内的组件。";
      }else if(tab===1){
        basis(244,-48,true);caption="底座外侧";title="绝缘贴与脚垫";
        desc="防掉贴覆盖四枚螺母。四枚防滑脚垫分别嵌入圆座内，承重后的实际离桌高度需测量。";
      }else if(tab===2){
        parts=["back"];basis(270,58);caption="底座内侧";title="底座与扣位";
        desc="底座周边有三处扣位，底部设有电池位和四处主板支承面。点数字放大暗扣。";
      }else{
        parts=lidSet;basis(270,-58,true);caption="上盖内侧";title="上盖组件";
        desc="上盖内放中心按键帽，导音管留在下架。检查声孔周围的平整密封面，观察上盖内的三只弹臂。";
      }
      break;
    case "pry":{
      const i=tab%3,a=lock.pry_angles_deg[i];
      tabs=["起盖口 1","起盖口 2","起盖口 3","三片同看"];
      if(tab===3){center=[0,0,0];basis(270,59);span=129;caption="三个浅口"}
      else{center=at(a,45,0);basis(a-75,18);span=23;caption="浅口 · "+a+"°"}
      title="沿浅口分步起盖";slider="三片楔同步推进";spread=0;
      desc="断电后，三片塑料楔沿底座平面轮流小步推进。每片最多伸入 0.92，碰到止挡即停。上盖只抬起 0.32，需扶稳后再直上取下。";
      break;
    }
    case "explode":
      basis(247,16);caption="沿主板法向分层";
      for(const m of shapes)travel[m.group]=m.lift;
      title="整机爆炸图";slider="分层距离";
      desc="拖动滑杆由整机切换至分解状态。位置沿主板法向拉开，仅供核对层次。按「装配步骤」查看实际顺序。";
      break;
    case "screw":{
      tabs=["层次","螺钉","螺母","软垫剖面","锁紧剖面"];
      parts=tab===2?["back","nuts","tape"]:locked;
      const [x,y]=holes[locations.bolt];
      const a=archive.planes.bolt.angles[locations.bolt];
      center=[x,y,tab===2?-13:-.3];span=tab===2?20:tab?16:29;
      basis(a+(tab===2?-100:22),tab===2?-50:28,tab===2);
      if(tab===0){lift(["fix"],15);lift(["guide"],5);lift(["spacer"],2.5);center[2]=7;slider="分层距离"}
      if(tab===2){lift(["tape"],-8);slider="移开防掉贴"}
      if(tab===3){
        parts=["board","guide","cushion","upper","lid","back"];
        basis(cutAngle()-93,4);center=[...padPoints[locations.pad],padSeat+lock.foam_compressed_mm/2];span=12;caption="软垫剖面";
        slider="上盖末段行程";lift(["lid"],freeTravel);spread=0;
        title="软垫压在下架平座上";
        desc="Ø"+lock.foam_d_mm+" 软垫贴在上环垫台下方。合盖厚 "+lock.foam_compressed_mm.toFixed(2)+"，松开回到 "+lock.foam_thickness_mm.toFixed(2)+"。沿轴向演示，压缩量和反力须以实物为准。";
        break;
      }
      if(tab===4){
        parts=["board","spacer","guide","fix","upper","lid","back","nuts","tape"];
        basis(cutAngle()-94,2);center=[x,y,-2.2];span=27;caption="螺钉剖面";
        title="由耳位锁至底座";
        desc="螺钉压住下架耳位，白色 PA66 硬垫将耳位与主板隔开。螺尾伸出螺母 "+protrusion.toFixed(2)+"，至防掉贴余 "+filmGap.toFixed(2)+"。本剖面不经过软垫。";
        break;
      }
      caption=tab===2?"底面近景":"灯面近景";title=["耳位装配顺序","黄铜半圆头螺钉","底座六角螺母"][tab];
      desc=["螺钉穿过耳位、PA66 硬垫和主板，旋入底座螺母。上环与软垫不参与锁紧。拖动滑杆查看各层。",
        "M2 × 12，模型头径 "+lock.screw_head_d_mm.toFixed(2)+"，头高 "+lock.screw_head_h_mm.toFixed(2)+"。内六角对边实物约 1.25–1.37，逐颗试配平头细杆，勿用球头强拧。",
        "黄铜 M2 螺母对边 4.00、厚 1.60。螺母应贴紧底座内肩，膜只防掉落。锁好后先撤托具再贴膜。"][tab];
      break;
    }
    case "ties":
      parts=tab===2?["guide","upper"]:[...pcbSet,"spacer","guide","fix","upper","cushion"];
      center=at(102,28.5,3.3);basis(283,34);span=22;
      tabs=["分层","开盖落位","双层单看"];caption="上环近景";title="上下层配合";
      if(tab!==1){lift(["upper","cushion"],6);slider="上环抬高";center[2]+=2}
      desc="下架主墙顶面 Z = "+lock.lower_top_mm.toFixed(2)+"。合盖时与上环底面间隔 "+mainGap.toFixed(2)+"，开盖后随压垫回弹增至 "+(mainGap+freeTravel).toFixed(2)+"。"+(tab===1?"":"滑杆可继续提起上环。");break;
    case "mic":
      tabs=["导音管","定位圈","上盖内"];
      parts=tab===2?lidSet:[...pcbSet,"guide","upper",...(tab?[]:["tube"])];
      center=[...mic,tab===0?5.6:3];span=tab?17:23;
      if(tab===0){basis(229,42);lift(["tube"],8);slider="抬起导音管";spread=.8}
      if(tab===1)basis(270,82);
      if(tab===2)basis(245,-56,true);
      caption=["从灯面装入","下架一体管座","上盖平整密封面"][tab];
      title="麦克风导音管";
      desc="下架定位圈内径 "+lock.tube_guide_id_mm.toFixed(2)+"。先装上环，再从上方放入硅胶管。下端对准 U7 的 0.50 进音孔，上端贴上盖声孔周围的平面。";break;
    case "rt":
      parts=tab?["board"]:pcbSet;center=[10,-23.8,-3.3];basis(295,-55,true);span=19;
      caption="板背近景";tabs=["探头贴合","移开探头"];title="U2 与 RT2";
      desc="板温探头贴在充电芯片 U2 的塑封顶面中央。引线分别接 J6、J7，胶区与支点为简化示意。";break;
    case "usb":
      center=[0,-36,-3];basis(260,-9);span=33;caption="接口近景";title="USB-C 开口";
      desc="核对接口与底座开口、上盖边缘的位置。实际插头需试插到底，检查插拔空间与壳体间隙。";break;
    case "vent":{
      const v=vents[tab%2],inside=tab<2,a=v.angle;
      parts=inside?["back"]:all;center=at(a,inside?36.1:39,v.z);span=27;
      basis(inside?a+151:a+12,inside?39:-9);
      tabs=["上槽内","下槽内","上槽外","下槽外"];caption=inside?"底座内侧":"底座外侧";
      title=(tab%2?"下槽":"上槽")+(inside?"挡片":"开口");
      desc="开口 6 × 1.2，中心高度 Z = "+v.z.toFixed(2)+"。内侧挡片保留顶部与两端通道。气流和漏光需实测。";break;
    }
    case "solo":{
      parts=[solo];caption="部件单独查看";title=palette[solo];
      const bounds=shapes.filter(m=>m.group===solo).map(m=>m.bounds);
      const extents=[0,1,2].map(i=>[Math.min(...bounds.map(a=>a[i][0])),Math.max(...bounds.map(a=>a[i][1]))]);
      center=extents.map(([a,b])=>(a+b)/2);
      span=Math.max(6,Math.hypot(...extents.map(([a,b])=>b-a))*1.32);
      if(span>76)span=0;
      desc="按住拖动旋转。勾选其他零件可按原装配坐标叠加，按「全部显示」返回整机。";
      if(["probe","tape","nuts","lid","pads"].includes(solo))basis(253,-48,true);
      break;
    }
    default:{
      const i=Number(key.slice(-1))-1,a=lock.angles_deg[i];
      center=heads[i];basis(a+204,tab===2?-38:34,tab===2);span=17;
      tabs=["行程","底座","上盖","分开"];parts=tab===1?["back"]:tab===2?["lid"]:["back","lid"];
      if(tab===0){
        // Leave some free travel beyond the ramp to make release clearly visible.
        lift(["lid"],lock.clip_clear_lift_mm+.32);slider="抬升上盖";spread=0;
        basis(a+228,14);
      }
      if(tab===3){lift(["lid"],6);slider="分离上盖";center=add(center,[0,0,3]);basis(a+228,12)}
      caption="暗扣 "+(i+1)+(cutting()?" 剖面":"")+" · "+a+"°";
      title=["暗扣行程","底座扣位","上盖弹臂","对照上下件"][tab];
      desc=tab===0?"拖动滑杆提盖，观察斜面引导挂钩向圆心让位。扣合时内收 "+lock.clip_set_mm.toFixed(2)+"，提盖 "+peakStart.toFixed(2)+" 后达到最大内收量 "+lock.clip_peak_mm.toFixed(2)+"。":
        "上盖挂钩朝外，扣入底座内壁。仅在接缝浅口分步起盖，遇阻先落回检查。";
    }
  }
  if(step>=0){[,title,desc]=steps[step];if(mode!=="pry")tabs=[]}
  if(step>=0&&onTray.has(mode))parts=parts.filter(k=>k!=="tape"&&k!=="pads");
  showParts(parts);switchTabs(tabs);
  showLocations();
  $("angle").textContent=caption;
  $("origin").hidden=!isClip();
  $("title").textContent=title;$("desc").textContent=desc;
  $("gap").max=isClip()||mode==="screw"&&tab===3?Math.round((travel.lid||1)*100):100;
  $("gap").step=mode==="screw"&&tab===3 ? .1 : 1;
  $("gap").value=spread*$("gap").max;gauge();
  $("mechanism").hidden=!isClip()||tab!==0;
  $("gapLabel").textContent=slider;
  $("separate").hidden=!slider;
  $("walk").innerHTML=step>=0?icon("close")+"退出步骤":icon("walk")+(resume>=0?"返回步骤":"装配步骤");
  $("walk").setAttribute("aria-pressed",String(step>=0));
  $("progress").hidden=$("steps").hidden=step<0;
  $("prev").disabled=step===0;
  $("next").textContent=step===steps.length-1?"完成":"下一步";
  [...$("progress").children].forEach((b,i)=>b.setAttribute("aria-pressed",String(i===step)));
  for(const btn of document.querySelectorAll("[data-mode]")){
    btn.setAttribute("aria-pressed",String(step<0&&btn.dataset.mode===mode));
  }
  schedule();
}
function fit(){
  sw=stage.clientWidth;sh=stage.clientHeight;
  const tiny=sw<630;
  const top=tiny?48:60, bottom=tiny?55:70;
  let w=span,h=span*.8;
  if(!span){
    // Bound all visible parts, including negative Z travel at the bottom.
    const active=shapes.filter(renderable);
    const zmin=Math.min(...active.map(m=>m.bounds[2][0]+offsetOf(m)));
    const zmax=Math.max(...active.map(m=>m.bounds[2][1]+offsetOf(m)+(m.group==="cushion"?padExpansion():0)));
    const diameter=shown.lid||shown.back?80:shown.board?78:74;
    center=[0,0,(zmin+zmax)*.5];
    const extent=v=>diameter*Math.hypot(v[0],v[1])+(zmax-zmin)*Math.abs(v[2]);
    w=extent(right)+6; h=Math.max(54,extent(up)+6);
  }
  scale=Math.min((sw-(tiny?12:54))/w,Math.max(sh-top-bottom,180)/h)*zoom;
  cx=sw/2+px;cy=top+(sh-top-bottom)/2+py;
  stage.classList.toggle("detail",span>0||zoom>1.05||!aligned||Math.abs(py)>10);
}
function annotate(){
  const svg=$("notes"), hotspots=$("hotspots");
  if(xray||!labels||!aligned||custom){
    svg.replaceChildren();hotspots.replaceChildren();return;
  }
  const art=[],tiny=sw<630;
  const ink="#126e6a",rust="#b34817",markup=[];
  function guide(x,y,X,Y,color){
    const path="M"+x+" "+y+" L"+(.47*x+.53*X)+" "+Y+" H"+X;
    art.push('<path d="'+path+'" stroke="white" stroke-width="3.5" fill="none"/><path d="'+path+'" stroke="'+color+'" stroke-width="1.6" fill="none"/>'+
      '<circle cx="'+x+'" cy="'+y+'" r="4.3" stroke="white" stroke-width="1.8" fill="'+color+'"/>');
  }
  function label(p,text,dir=1,dy=-1){
    const [x,y]=project(p);
    if(x<4||x>sw-4||y<45||y>sh-52)return;
    const width=22+Array.from(text).reduce((n,c)=>n+(c.charCodeAt(0)>127?14:8.2),0);
    const X=limit(x+dir*(tiny?53:110),width/2+7,sw-width/2-7);
    const Y=limit(y+dy*(tiny?37:59),tiny?62:81,sh-(tiny?67:80));
    if(Math.hypot(x-X,y-Y)<Math.min(width/2+6,36))return;
    guide(x,y,X,Y,ink);
    art.push('<rect x="'+(X-width/2)+'" y="'+(Y-15)+'" width="'+width+'" height="30" rx="6" fill="white" stroke="#b6cdcf"/>'+
      '<text text-anchor="middle" x="'+X+'" y="'+(Y+4.8)+'">'+text+'</text>');
  }
  const tooClose=zoom>1.24;
  if(!tooClose&&(mode==="fit"||mode==="close"||mode==="release"||mode==="shell"&&tab>=2)){
    if(mode==="shell")heads.forEach((p,i)=>{
      const [x,y]=project(p);
      if(x<5||x>sw-5||y<45||y>sh-49)return;
      const dx=x-sw/2,dy=y-sh/2,dist=Math.max(Math.hypot(dx,dy),1);
      const X=limit(x+(tiny?39:66)*dx/dist,23,sw-23);
      const Y=limit(y+(tiny?30:50)*dy/dist,64,sh-70);
      guide(x,y,X,Y,rust);
      markup.push('<button type="button" data-clip="'+(i+1)+'" style="left:'+X+'px;top:'+Y+'px" aria-label="查看暗扣 '+(i+1)+'">'+(i+1)+'</button>');
    });
    if(mode==="fit"&&!tiny){
      if(tab!==2)label(sumAt(at(139,28.5,6),"upper"),"上环",-1.15,-.7);
      label(at(294,28.5,1.3),"下架",1.26,.6);
    }
  }else if(isClip()){
    const i=Number(mode.slice(-1))-1,p=heads[i];
    if(tab===1)label(at(lock.angles_deg[i],38.53,p[2]+peakStart),"底座扣位",-1);
    else if(tab!==0)label(sumAt(at(lock.angles_deg[i],Math.hypot(p[0],p[1])-armOffset(),p[2]),"lid"),"上盖挂钩",-1,.6);
    else{
      const a=lock.angles_deg[i],off=armOffset(),s=distance("lid");
      label(at(a,Math.hypot(p[0],p[1])-.83-off,p[2]+s),"上盖挂钩",-1,.9);
      label(at(a,39.48,-3.9),"底座扣位",1,-1);
    }
  }else if(mode==="ties"){
    label(at(102,28.5,1.4),"下架",-1,.4);
    label(sumAt(at(102,28.5,5.6),"upper"),"上环",1,-.4);
  }else if(mode==="screw"){
    const p=holes[locations.bolt],a=archive.planes.bolt.angles[locations.bolt],r=Math.hypot(...p);
    if(tab===4){
      label(at(a,r-1.5,lock.ear_top_mm+.35),"螺钉",-1,-1.2);
      label(at(a,r+1.8,seatThickness/2),"PA66 硬垫",1,-.6);
      label(at(a,r+1.55,nutCenter),"螺母",1,.35);
      if(!tiny)label(at(a,r,lock.screw_tip_z_mm),"螺尾",-1,-.3);
    }else if(tab===3){
      const q=padPoints[locations.pad],h=padExpansion();
      label([...q,padSeat+(lock.foam_compressed_mm+h)*.5],"软垫",-1,.85);
      label([...q,lock.upper_base_mm+.38+h],"上环垫台",1,-1);
      label([...q,padSeat-.26],"下架平座",1,1.3);
    }
    else if(tab===2)label([...p,nutBottom],"六角螺母",1);
    else{
      label(sumAt([...p,screwTop-.75],"fix"),"螺钉",1,-.6);
      if(!tab&&spread>.6)label(sumAt(at(a,r+1.8,.35),"spacer"),"硬垫",-1,1.25);
    }
  }else if(mode==="pry"){
    if(tab===3)lock.pry_angles_deg.forEach((a,i)=>label(at(a,48+wedgeOut(),1),"浅口 "+(i+1),[1,-1.1,tiny?-1:1.1][i],[-.3,-.8,.95][i]));
    else label(at(lock.pry_angles_deg[tab],45+wedgeOut(),1),"起盖片",1,-1.4);
  }
  else if(mode==="mic"||mode==="tube"){
    if(tab===0)label(sumAt([...mic,4.9],"tube"),"导音管",1);
    else label([...mic,tab===1?.1:5.84],tab===1?"进音孔":"密封面",1);
  }
  else if(mode==="rt")label([10,-23.8,tab?-2.6:-3.5],tab?"U2":"RT2",1);
  else if(mode==="usb")label([0,-38.5,-3.3],"USB-C",1);
  else if(mode==="vent"){
    const v=vents[tab%2];
    label(at(v.angle,tab<2?36.1:40,tab<2?v.guard_top:v.z),tab<2?"内挡片":"6 × 1.2",1);
  }else if(!tooClose){
    switch(mode){
      case "face":
        label([0,0,1.5],"主按键",.70,-.46);
        if(!tab)label([...mic,0],"进音孔",-1.75,.90);
        break;
      case "reverse":
        label([-29.5,0,-2],"U9 磁力计",1);
        label([31,0,-2.6],"U8 惯性传感器",-1);
        label([-9.7476,-27.4912,-2.58],"U7 麦克风",1,.65);
        label([10,-23.8,tab?-2.6:-3.45],tab?"U2":"RT2",-1,.7);
        break;
      case "shell":
        if(tab===0)label([0,0,8.34],"按键帽");
        if(tab===1){
          label([28,16,lock.shell_floor_z_mm-2.5],"防滑脚垫",-1);
          label([...holes[2],lock.film_face_z_mm-.15],"防掉贴",1,1);
        }
        break;
      case "pack":label([13,4,-2.1],"电池样块",-1);break;
      case "nuts":label(sumAt([...holes[1],nutBottom],"nuts"),"六角螺母",1);break;
      case "cradle":case "withdraw":label(sumAt(at(315,28.5,lock.shell_floor_z_mm-2),"cradle"),"托具",1);break;
      case "tape":label(sumAt([...holes[1],lock.film_face_z_mm-.15],"tape"),"防掉贴",1);break;
      case "key":label([0,0,1.5],"按键帽");label([...mic,5.84],"声孔",1,1);break;
      case "install":label(sumAt([0,-36,-2.8],"board"),"USB-C",1,.8);break;
      case "spacer":label(at(50,30.2,seatThickness),"硬垫",1);break;
      case "guide":label(sumAt([...holes[0],1.3],"guide"),"下架耳位",1);break;
      case "fix":label(sumAt([...holes[0],screwTop],"fix"),"半圆头螺钉",1);break;
      case "upper":label(sumAt(at(135,28.5,6),"upper"),"上环",-1);break;
      case "cushion":label([...padPoints[0],padSeat],"软垫",-1);break;
      case "explode":
        if(spread>.78&&sh>430){
          label(sumAt([-20,5,7.34],"lid"),"上盖",-1,0);
          label(sumAt(at(320,28.5,5),"upper"),"上环",1,-.35);
          label(sumAt(at(201,28.5,1.3),"guide"),"下架",-1,-.48);
          label([30,-9,0],"主板",1,0);
          label(sumAt([-21,-11,-2.1],"pack"),"电池",-1,0);
          label(sumAt([25,-16,-6],"back"),"底座",1,.1);
        }
        break;
    }
  }
  svg.innerHTML=art.join("");
  hotspots.innerHTML=markup.join("");
}
function render(move=false){
  fit();draw(move);section();
  $("load").hidden=true;
  $("zoom").textContent=Math.round(zoom*100)+"%";
  const unit=[.1,.2,.5,1,2,5,10,20,50,100].filter(v=>v*scale<(sw<650?71:107)).pop()||.05;
  $("scale").querySelector("span").textContent=unit+" mm";
  $("scale").querySelector("i").style.width=unit*scale+"px";
  const delta=35*Math.hypot(up[0],up[1])+(8+spread*53)*Math.abs(up[2]);
  $("shadow").style.cssText="left:"+cx+"px;top:"+(cy+scale*delta)+"px;width:"+(91*scale)+"px;height:"+(19*scale)+"px";
  $("shadow").hidden=!!span||zoom>1.2||custom||!aligned;
  annotate();
}
let frameId=0,lastMove=0,settle;
function schedule(move=false){
  if(move){lastMove=performance.now();clearTimeout(settle);settle=setTimeout(()=>schedule(),180)}
  if(frameId)return;
  frameId=requestAnimationFrame(()=>{
    frameId=0;
    render(lastMove>0&&performance.now()-lastMove<140);
  });
}
function magnify(factor,x=sw*.5,y=sh*.5,move=false){
  const next=limit(zoom*factor,.38,10),rel=next/zoom;
  px+=(x-cx)*(1-rel);py+=(y-cy)*(1-rel);
  zoom=next;fit();schedule(move);
}
function moveTo(k){
  select(k);
  if(innerWidth<=860)$("stage").scrollIntoView({block:"nearest"});
  else document.querySelector("aside").scrollTop=0;
}
function walkthrough(n){
  if(n<0||n>=steps.length)moveTo("fit");
  else{
    select(steps[n][0],0,n);
    if(innerWidth>860)document.querySelector("aside").scrollTop=0;
    else $("stage").scrollIntoView({block:"nearest"});
  }
}
function controls(){
  initLocations();
  let logo="";
  for(const [n,r] of [[36,20],[24,14],[16,8.7]]){
    for(let i=0;i<n;i++){
      const [x,y]=at((i+.5)*360/n,r,0);
      logo+='<circle cx="'+x+'" cy="'+y+'" r="1.29"/>';
    }
  }
  $("mark").innerHTML=logo;
  for(const [labels,id] of [[views,"views"],[closeups,"closeups"]]){
    for(const [k,label] of Object.entries(labels)){
      const b=document.createElement("button");
      b.innerHTML=icon(k)+label;b.dataset.mode=k;b.onclick=()=>moveTo(k);$(id).append(b);
    }
  }
  const openClip=i=>{
    if(step>=0)resume=step;
    moveTo("clip"+i);
  };
  heads.forEach((_,i)=>{
    const b=document.createElement("button");
    b.dataset.mode="clip"+(i+1);
    b.innerHTML="<i>"+(i+1)+"</i>暗扣";
    b.setAttribute("aria-label","暗扣 "+(i+1)+" 的配合");
    b.onclick=()=>openClip(i+1);$("clips").append(b);
  });
  $("hotspots").onclick=e=>{if(e.target.dataset.clip)openClip(e.target.dataset.clip)};
  const toggleWalk=()=>walkthrough(step>=0?-1:resume>=0?resume:0);
  $("walk").onclick=toggleWalk;
  $("openPry").onclick=()=>{if(step>=0)resume=step;moveTo("pry")};
  steps.forEach((s,i)=>{
    const b=document.createElement("button");b.textContent=i+1;
    b.setAttribute("aria-label","第 "+(i+1)+" 步，"+s[1]);b.title=s[1];
    b.onclick=()=>walkthrough(i);$("progress").append(b);
  });
  $("prev").onclick=()=>walkthrough(step-1);
  $("next").onclick=()=>walkthrough(step+1);
  $("play").onclick=playMotion;
  $("gap").oninput=e=>{stopMotion();setSpread(e.target.valueAsNumber/Number(e.target.max))};
  for(const [k,t] of Object.entries(palette)){
    const l=document.createElement("label");
    l.innerHTML='<input type="checkbox" id="part-'+k+'" checked>'+t;
    const el=l.firstChild;
    el.onchange=()=>{
      shown[k]=el.checked;
      if(!Object.values(shown).some(Boolean)){shown[k]=true;el.checked=true;return}
      if(mode==="solo"){span=0;zoom=1;px=py=0;$("title").textContent="自选零件"}
      custom=true;$("mechanism").hidden=true;$("locations").hidden=true;tally();schedule();
    };
    const row=document.createElement("div"),b=document.createElement("button");
    b.dataset.solo=k;b.textContent="单看";b.setAttribute("aria-label","单看"+t);
    b.onclick=()=>{solo=k;moveTo("solo")};
    row.append(l,b);$("layerList").append(row);
  }
  $("all").onclick=()=>{
    if(mode!=="explode")select("shell");
    else{showParts(all);custom=false;schedule()}
  };
  $("plain").onclick=()=>{
    plain=!plain;$("plain").setAttribute("aria-pressed",String(plain));
    $("plain").textContent=plain?"区分上下层":"还原模型色";tally();schedule();
  };
  $("xray").insertAdjacentHTML("afterbegin",icon("xray"));
  $("xray").onclick=()=>{xray=!xray;cutLayers();schedule()};
  const sweep=$("sweep"),knob=$("compare").firstChild;
  function sweepAt(v){
    sweep.value=v;
    $("split").style.setProperty("--cut",sweep.value+"%");
    schedule(true);
  }
  sweep.oninput=()=>sweepAt(sweep.valueAsNumber);
  knob.onpointerdown=e=>knob.setPointerCapture(e.pointerId);
  knob.onpointermove=e=>{
    if(knob.hasPointerCapture(e.pointerId)){
      const box=stage.getBoundingClientRect();
      sweepAt(100*(e.clientX-box.left)/box.width);
    }
  };
  $("less").innerHTML=icon("less");$("more").innerHTML=icon("more");
  $("reset").insertAdjacentHTML("afterbegin",icon("reset"));
  $("more").onclick=()=>magnify(1.25);$("less").onclick=()=>magnify(.8);
  const reset=()=>select(mode,tab,step);
  $("reset").onclick=reset;
  $("toggle").insertAdjacentHTML("afterbegin",icon("tag"));
  $("toggle").onclick=()=>{
    if(xray){xray=false;labels=true;cutLayers();schedule();return}
    labels=!labels;
    $("toggle").setAttribute("aria-pressed",String(labels));
    if(labels&&(!aligned||custom||zoom>1.2))reset();
    else annotate();
  };
  const pointers=new Map();
  function pair(){
    const [a,b]=[...pointers.values()];
    return [(a.x+b.x)*.5,(a.y+b.y)*.5,Math.max(2,Math.hypot(b.x-a.x,b.y-a.y))];
  }
  const pointer=e=>{const box=view.getBoundingClientRect();return {x:e.clientX-box.left,y:e.clientY-box.top}};
  view.oncontextmenu=e=>e.preventDefault();
  view.onpointerdown=e=>{view.setPointerCapture(e.pointerId);pointers.set(e.pointerId,pointer(e))};
  view.onlostpointercapture=view.onpointerup=view.onpointercancel=e=>{pointers.delete(e.pointerId);if(!pointers.size)schedule()};
  view.onpointermove=e=>{
    if(!pointers.has(e.pointerId))return;
    const before=pointers.size===2?pair():null,cur=pointer(e),old=pointers.get(e.pointerId);
    pointers.set(e.pointerId,cur);
    if(before){
      const after=pair();magnify(after[2]/before[2],before[0],before[1],true);
      px+=after[0]-before[0];py+=after[1]-before[1];
    }else if(pointers.size===1){
      const x=cur.x-old.x,y=cur.y-old.y;
      if(e.buttons===2||e.buttons===4||e.shiftKey){px+=x;py+=y}
      else if(x||y){const speed=2.85/Math.max(310,Math.min(sw,sh));spin(x*speed,y*speed);aligned=false}
    }
    schedule(true);
  };
  view.addEventListener("wheel",e=>{
    e.preventDefault();const {x,y}=pointer(e);magnify(Math.exp(-limit(e.deltaY*(e.deltaMode?14:1),-200,200)*.0025),x,y,true);
  },{passive:false});
  view.ondblclick=()=>reset();
  view.onkeydown=e=>{
    if(e.key.startsWith("Arrow")){
      spin(({ArrowLeft:-1,ArrowRight:1}[e.key]||0)*.18,({ArrowUp:-1,ArrowDown:1}[e.key]||0)*.18);
      aligned=false;schedule();
    }else if(e.key.toLowerCase()==="r")reset();
    else if(e.key==="+"||e.key==="=")magnify(1.25);
    else if(e.key==="-")magnify(.8);
    else return;
    e.preventDefault();
  };
  new ResizeObserver(()=>schedule()).observe(stage);
}
function start(){
  const gl=view.getContext("webgl2",{antialias:false,depth:false,alpha:true});
  draw=gl?hardware(gl):software(view.getContext("2d"));
  view.addEventListener("webglcontextlost",e=>{e.preventDefault();$("load").hidden=false;$("load").textContent="显卡资源暂不可用，正在恢复…"});
  view.addEventListener("webglcontextrestored",()=>{draw=hardware(gl);schedule()});
  controls();select("fit");
}
unpack().then(start).catch(err=>{
  $("load").hidden=false;$("load").textContent="预览无法启动。"+err.message; console.error(err);
});
