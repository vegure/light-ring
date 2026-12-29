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
const {lock,mic,holes}=archive;
const heads=lock.heads_xyz_mm,padPoints=lock.foam_centers_mm;
const filmGap=lock.screw_tip_z_mm-lock.film_face_z_mm;
const screwTop=lock.ear_top_mm+lock.screw_head_h_mm;
const [washerOD,washerID,seatThickness]=lock.washer_od_id_t_mm;
const [,ringRadius]=lock.nominal_radii_mm;
const locations={bolt:0,pad:0};
const onTray=new Set(["cradle","install","turn","unseat","extract","spacer","guide","fix","withdraw","boarddrop","remove"]);
const onCradle=()=>onTray.has(mode)||(mode==="bond"&&route==="B");
const onReceiver=new Set(["seat","sheets","bundle","install","turn","unseat","remove"]);
const withPacking=new Set(["sheets","bundle","install","turn","unseat","extract","remove"]);
const rework=new Set(["peel","unfasten","boardlift"]);
const turning=()=>mode==="turn";
// Orbit around the inverted, guided stack. Only the nut clearance is
// illustrated separately. Gravity, adhesive creep and holding force are not solved.
function rotateFixture(){
  basis(255,24);
  const a=Math.PI*(1-spread),c=Math.cos(a),s=Math.sin(a);
  const rot=([x,y,z])=>[c*x+s*z,y,-s*x+c*z];
  right=rot(right);up=rot(up);eye=rot(eye);
  aligned=true;
}
const nutBottom=lock.nut_z_mm-archive.nutHeight,nutCenter=nutBottom+archive.nutHeight*.5;
const nutFloat=nutBottom-lock.shell_floor_z_mm-lock.cradle_projection_mm;
const protrusion=nutBottom-(lock.ear_top_mm-lock.screw_length_mm);
const mainGap=lock.upper_base_mm-lock.lower_top_mm;
const peakStart=lock.clip_peak_mm-lock.clip_set_mm;
// The exported lid is seated. Deflect only the three cantilevers, never their sockets.
function weight(r,z){
  if(r<Math.min(lock.arm_stem_r_mm,lock.toe_r_mm)-lock.clip_peak_mm-.001||r>=lock.window_r_mm-.001||z>lock.arm_root_z_mm)return 0;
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
      if(Math.abs(y*c-x*s)>lock.arm_half_width_mm+.0001)continue;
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
const padExpansion=()=>shown.lid?limit(distance("lid")-(shown.back?distance("back"):0),0,freeTravel):freeTravel;
const armOffset=()=>deflection(liftHeight())-lock.clip_set_mm;
// Same three-tool path as aids.py. q is outward distance from each depth stop.
const wedgeOut=()=>1.1*(1-spread);
const displacement=m=>m.group==="lift"?wedgeOut():m.group==="lid"?armOffset():0;
// Intersected profiles run 0.12 µm off the centre plane to avoid mesh edges.
// The camera sees the cut cap only when looking from the discarded side.
const atBolt=()=>mode==="screw"&&(tab===3||tab===4);
const atKey=()=>mode==="button";
const cutting=()=>!custom&&(armature()||atBolt()||atKey()||isClip()&&[0,3,4].includes(tab));
const cutKey=()=>atBase()?(tab===3?"floor":"foot"):atCell()?"cell":atEdge()?"bridge":atKey()?"button":tab===3?"pad":"bolt";
const profile=()=>archive.planes[cutKey()];
const cutIndex=()=>atBase()?sectionRay:atEdge()?tab-1:atCell()||atKey()?0:atBolt()?locations[cutKey()]:Number(mode.slice(-1))-1;
const cutAngle=()=>armature()||atKey()||atBolt()?profile().angles[cutIndex()]:lock.angles_deg[cutIndex()];
let interior=false;
function renderable(m){
  if(interior&&hiddenSet.includes(m.group))return false;
  if(!custom&&mode==="battery"&&tab===4&&m.group==="board")return m.name==="cell_terminations";
  if(m.group==="lift")return !custom&&mode==="pry";
  if(m.group==="receiver")return !custom&&step>=0&&onReceiver.has(mode);
  if(m.group==="packing")return !custom&&step>=0&&route!=="B"&&withPacking.has(mode);
  if(m.group==="cradle")return !custom&&step>=0&&onCradle();
  return shown[m.group]&&(!cutting()||(!armature()&&!atBolt()&&!atKey())||m.name in profile().profiles);
}
const sectionColors={
  ...Object.fromEntries(base.centers.map((_,i)=>["foot_"+(i+1),"#27b6b5"])),
  battery:"#a7bac8",insulator:"#eeae49",cell_bond:"#55c5bd",
  ...Object.fromEntries(bridges.map(e=>[e.name,"#26b8a3"])),button:"#5bcbc4",switch:"#37546c",rear:"#6784a0",front:"#e79e58",baffle:"#33b9ac",upper:"#f4ae50",
  cushions:"#63aff7",screws:"#f7d28a",nuts:"#d89a40",pcb:"#167363",retainers:"#9abacc",spacers:"#88cff9"};
function cutPlane(){
  if(!cutting())return [0,0,1];
  const a=cutAngle()*D;
  return [Math.sin(a),-Math.cos(a),-archive.slicePlane-(atCell()?profile().offset:0)];
}
function section(){
  const cut=$("cutArtwork");
  if(!cutting()){cut.replaceChildren();return}
  const s=liftHeight(),d=deflection(s),off=d-lock.clip_set_mm;
  const index=cutIndex(),axis=cutAngle();
  const [nx,ny,plane]=cutPlane(),caps=[];
  if(eye[0]*nx+eye[1]*ny>.001){
    const sections=armature()||atBolt()||atKey()?profile().profiles:archive.sections;
    for(const [name,loops] of Object.entries(sections)){
      const m=shapes.find(o=>o.name===name);
      if(!renderable(m))continue;
      const color=(atBolt()||atKey())&&name==="front"?"#c6d3dd":sectionColors[name];
      const paths=loops[index];
      if(!paths.length)continue;
      const p=paths.map(loop=>"M"+loop.map(([r,z])=>{
        const x=isClip()&&name==="front"?r-weight(r,z)*off:r;
        const h=z+offsetOf(m)+padGain(m)*(z-padSeat);
        const coord=add(at(axis,x,h),[nx,ny,0],plane);
        return project(coord).map(v=>v.toFixed(3)).join(",");
      }).join("L")+"Z").join("");
      caps.push('<path fill-rule="evenodd" fill="'+color+'" d="'+p+'"/>');
    }
  }
  cut.innerHTML=caps.join("");
  if(isClip()&&tab===0){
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
  const compression=Number((100*(1-t/lock.foam_thickness_mm)).toFixed(1));
  $("gauge").value=turning()?Math.round(180*spread)+"°":atKey()?"余隙 "+(lock.button_air_mm*(1-spread)).toFixed(2)+" mm":
    mode==="screw"&&tab===3?t.toFixed(2)+" mm · "+compression+"%":
    mode==="pry"?"抬高 "+distance("lid").toFixed(2)+" mm":
    isClip()?distance("lid").toFixed(2)+" mm":Math.round(spread*100)+"%";
}

const palette={
  lid:"上盖",key:"按键帽",tube:"导音管",cushion:"弹性压垫",upper:"上环",
  fix:"半圆头螺钉",guide:"四耳下架",spacer:"绝缘垫",board:"主板",probe:"RT2 探头",
  pack:"电池包",thermistors:"电池探头",leads:"电池引线",film:"上绝缘膜",bond:"绝缘导热胶",
  ...Object.fromEntries(bridges.map((e,i)=>[edgeSet[i],"导热件 "+(i+1)])),
  back:"底座",nuts:"六角螺母",tape:"防掉贴",pads:"防滑脚垫"
};
const all=Object.keys(palette), shown=Object.fromEntries(all.map(k=>[k,true]));
const lidSet=["lid","key"], pcbSet=["board","probe"];
const baseSet=["back","nuts","tape","pads"];
const bundle=["bond",...cellSet,...pcbSet,...edgeSet],loaded=[...baseSet,...bundle];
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
  battery:"M3 6h16v12H3zM22 10v4M6 9v6m4-6v6m4-6v6",
  bridge:"M2 5h12v8H2zM6 13v4h12V8h-4M21 3v18M5 8v2m3-2v2",
  base:"M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0M7 8h1M7 16h1M16 8h1M16 16h1",
  usb:"M7 6h10a6 6 0 1 1 0 12H7A6 6 0 1 1 7 6M7 12h10",
  button:"M5 7h14v6H5zM3 17h18M10 7V3h4v4",
  walk:"M9 6h12M9 12h12M9 18h12M2 5l2 2 2-3M2 11l2 2 2-3M2 17l2 2 2-3",
  close:"M6 6l12 12M6 18L18 6",less:"M5 12h14",more:"M5 12h14M12 5v14",
  reset:"M4 10a8.5 8.5 0 1 1 1.2 7M4 4v6h6",
  tag:"M4 17h2l8-9h6M6.5 17a2 2 0 1 1-4 0a2 2 0 1 1 4 0"
};
const icon=k=>'<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="'+codes[k]+'"/></svg>';
const views={shell:"整机",explode:"爆炸图",base:"封闭底座",battery:"电池仓",bridge:"导热件",fit:"隔光架",face:"PCB 灯面",reverse:"PCB 背面"};
const closeups={screw:"四耳锁紧",ties:"上环配合",mic:"导音管",rt:"板温探头",usb:"USB-C",button:"按键剖面"};
const steps=[
 ["nuts","底面嵌入螺母","先断电，翻转底座。四枚六角螺母分别嵌入深 "+(archive.baseDepth+lock.nut_z_mm).toFixed(2)+" 的底面凹位，核对方向和孔心，确认贴平。"],
 ["cradle","托住四枚螺母","首装须用紫色托具，以免螺母滑到窝底导致螺钉够不到。让缺口朝向 USB-C，四个高 "+lock.cradle_projection_mm.toFixed(2)+" 的中空托台对准开口直径 "+lock.counterbore_d_depth_mm[0].toFixed(2)+" 的沉孔，先固定住，保持底朝上。此时不能贴膜或装脚垫。"],
 ["seat","灯面朝下，托住主板","将蓝色接板治具放在架高至少 8 mm 的平稳台座上，两根定位销对准对角孔。托台仅接触安装孔周围，不压灯珠或按键。支承保持在半径 32.1 mm 以内，为两侧片尾留空。台座与夹持工具未显示。"],
 ["sheets","预留两条临时支承通道","橙色为两叠无胶工艺薄片的空间包络，沿 Y ±5.80 分列，片尾从相反两侧绕出。按实测净空配厚，保证可抽出。图示包络不作为零件加工，不对应单片厚度。"],
 ["bond","核对绝缘导热胶位置","在电池背面确认 "+cell.length+" × "+cell.width+" × "+mm(cell.tape)+" 胶片的位置。C 路仅在可牺牲的无电样块上试粘候选胶。先验树脂平整度、外膜相容性和低载贴合能力，禁止反复揭贴软包。"],
 ["bundle","板背朝上，核对预装位置","先用无电样块确认两条临时支承、上膜、两颗探头与六条假线。最后一次对位检查后再揭下胶片的底侧离型纸。板背四段预贴绝缘导热胶泥。"],
 ["install","倒装底座，保持主板受托","用夹持工具固定螺母托具与底壳。将底座从上方平行放下，USB 缺口对准接口。主板保持在接板治具上。确认线束与片尾没有被夹住。禁止借螺钉压紧电池。"],
 ["turn","托稳两面，翻回灯面朝上","确认紫色螺母托具与蓝色接板治具均受控，支承样块和主板。确认胶材已按工艺保位后，保持整组贴合，缓慢翻正。演示仅表示姿态变化，不模拟重力、夹持和胶层受力。"],
 ["unseat","向上移开接板治具","保持紫色螺母托具不动。垂直撤下蓝色接板治具，注意不得带起主板。两侧临时薄片仍在仓内。"],
 ["extract","逐片抽尽并清点","确认假包贴稳、板件固定且薄片已卸载。从贴近包顶膜的最外片开始，交替抽出两侧薄片。遇阻即停，确认无残留后再装硬垫。橙色只表示抽片前的通道，不模拟软片弯曲或抽出力。"],
 ["spacer","放置白色绝缘垫","四个安装孔各放一片 PA66 硬垫，内径 "+washerID+"、外径 "+washerOD+"、厚 "+seatThickness.toFixed(2)+"。核对孔心和边缘，不得压住元件或焊点。禁用金属垫片。"],
 ["guide","对准下架的四个耳位","从灯面看，USB 朝下，导音管定位圈须对准左下进音孔。下架转反 180° 也能穿入四颗螺钉。轻放到四片绝缘垫上，先检查方向再锁紧。"],
 ["fix","从灯面对角锁紧","M2 × 12 黄铜半圆头螺钉穿过下架耳位、硬垫和主板。手动起牙，试合后再对角分次拧紧。螺钉头内六角需试配平头细杆工具。"],
 ["withdraw","撤下四孔托具","确认螺钉已均匀锁紧，四枚螺母就位。沿底座轴向移开紫色托具，检查外底无残余支撑、毛刺或突起的螺尾。"],
 ["tape","封底并贴脚垫","托具已撤下。将四片绝缘防掉贴居中贴在平整外底，盖住六角窝，再把防滑脚垫贴入圆座。检查螺尾与贴膜的间隙。"],
 ["infill","分四处补齐板边侧缝","检查螺钉已锁稳，主板无弯曲。沿四处预贴区向板边补入可剥离绝缘导热胶泥，避开焊点、暗扣和发光面。核对高度后再继续。"],
 ["cushion","在上环底面贴四片软垫","翻转上环，清洁四个独立垫台。把 Ø"+lock.foam_d_mm+" 软垫居中贴在垫台下表面，含胶自由厚 "+lock.foam_thickness_mm.toFixed(2)+"。不要贴在螺钉上。"],
 ["upper","让软垫落在下架平座上","上环缺口朝左下，与下架定位圈对中。上环偏转 1° 仍可能合盖，却会挤压导音管。确认四片软垫均落在平座上，环边无翘起。"],
 ["tube","从上方装入导音管","将 Ø3.00 硅胶管对准主板进音孔。最窄处名义单边余量仅 0.35。检查管口圆整通畅，遇阻先取出并重新对中上环。"],
 ["key","在上盖内放按键帽","翻转上盖，把按键帽放入中心导向环。检查声孔周围的密封面，扶住按键帽翻回。"],
 ["close","平行落下上盖","先对准声孔与三处暗扣。定位唇先入槽，至离座 "+lock.clip_clear_lift_mm.toFixed(2)+" 时弹臂开始受力。最后 "+freeTravel.toFixed(2)+" 行程由槽底压下上环。检查接缝和按键回弹，遇阻退回检查。"],
 ["pry","用三片塑料楔起盖","先断电。三处浅口轮流推进，保持上盖平行。楔片碰到止挡即停，此时上盖抬起 0.32，仍未完全脱扣。"],
 ["release","取盖、拔管、提上环","扶稳上盖沿轴向继续提起，退出三片工具，接住按键帽。从下架拔出导音管，再轻提上环。已粘接电池的成品应在这里停止。拆检下架须另用 B 路无粘样件。"],
 ["peel","干装样机 · 解除板边胶泥","仅限无电、无引线、未粘接的等厚样块。保留脚垫和防掉贴。灯面朝上，沿四段侧缝分别取出窄条，不能抓住整条胶泥向上拉。"],
 ["unfasten","干装样机 · 松开下架","四段侧缝均已分开且无复粘后，独立承托主板，确认防掉贴完好。对角分次退下四颗螺钉，取下下架和四片硬垫。假包独立留在仓底。"],
 ["boarddrop","独立放板 · 灯面朝上","B 路使用无引线样块，假包独立停在仓底。只移动主板及四段贴在板背的导热背条。由灯面垂直放板，USB 对准开口，确认四柱和板托贴平。"],
 ["boardlift","独立提板 · 假包留在底座","再次确认没有引线、没有粘接、四段导热件均已分开且没有复粘。独立承托主板，沿轴向提板。外侧残留胶泥与假包均留在底座，严禁将动作套用到已粘电池的成品。"],
 ["remove","干装样机 · 垂直提壳","确认无粘接、无紧固、无侧缝连接。让主板和样块留在下方支承上，向上提起底座和外侧四孔托具。蓝色治具及橙色薄片保留。已粘牢的软包禁止通过拉线、撬板或撬电池取出。"]
];
// Three separate inert trials. Their operations must never be chained into
// a single teardown of a bonded cell. Only A separates the shell with
// handling sheets in place; A never reaches the latch, screws or guide rings.
const routes={
  A:{label:"A 带线试合",hint:"保持灯面朝下，保留两侧工艺片和两面托具。不得翻正、锁紧、补侧缝或合盖。只用无电样块与等径假线。"},
  B:{label:"B 整机干装",hint:"另用无胶、无引线、无临时片的等厚假包。假包独立留在底座。灯面朝上，单独装板和提板。"},
  C:{label:"C 粘接样件",hint:"以可牺牲的无电样块和候选胶验证。锁紧前收齐薄片和衬纸。已粘样件拆解止于上盖和上部件。"}
};
let route="C";
const dryFit=["remove"],stripTest=["peel","unfasten","boarddrop","boardlift"];
const routeSteps=key=>{
  const ids=steps.map((v,i)=>i),idx=k=>steps.findIndex(([s])=>s===k);
  if(key==="A")return [...ids.slice(0,idx("install")+1),idx("remove")];
  if(key==="B")return [idx("nuts"),idx("cradle"),idx("bond"),idx("boarddrop"),
    ...ids.slice(idx("spacer"),idx("unfasten")+1),idx("boardlift")];
  return ids.slice(0,idx("release")+1);
};
function guidance(name,desc){
  if(route==="A"){
    if(name==="bond")return "试装用厚度 "+mm(cell.tape)+" mm 的绝缘无粘代用片模拟底胶，另加离型纸的厚度也要计入。无电样块不得与仓底粘接。";
    if(name==="bundle")return "校验两颗探头和六根等径假线。橙色为无胶薄片允许占用的空间。代用底胶不粘，板背仅预置四段背条，不补侧缝。";
    if(name==="install")return "保持两叠工艺薄片与蓝色接板治具。让底座与紫色托具从上方沿轴向合下，USB 先对准。检查板托、线束及片尾。A 路到位后直接原路提壳。";
  }
  if(route==="B"){
    if(name==="cradle")return "由外底固定四孔螺母托具，缺口对 USB。确认四个中空托台均在位，再把底壳与托具一起翻正。先不贴膜，不装脚垫。";
    if(name==="bond")return "底壳内侧朝上。先独立放稳无引线的无电假包，底面用厚度 "+mm(cell.tape)+" mm 的等厚代用片，不粘接，不放工艺薄片。实际支承先用样件验证。";
    if(name==="release")return "上盖平行提起后，退出三片塑料楔，接住按键帽，拔出导音管并取上环。仅此无粘、无引线干装试验可继续拆检下架。";
  }
  return desc;
}
function routeControls(){
  const seq=routeSteps(route);
  $("trials").hidden=step<0;
  $("routeNote").textContent=routes[route].hint;
  for(const b of $("routes").children)b.setAttribute("aria-pressed",String(b.dataset.route===route));
  $("progress").replaceChildren();
  seq.forEach((i,j)=>{
    const b=document.createElement("button");
    b.textContent=j+1;b.dataset.index=i;
    b.setAttribute("aria-label",route+" 路第 "+(j+1)+" 步，"+steps[i][1]);
    b.title=steps[i][1];b.setAttribute("aria-pressed",String(i===step));
    b.onclick=()=>walkthrough(i);$("progress").append(b);
  });
  $("prev").disabled=step===seq[0];
  $("next").textContent=step===seq[seq.length-1]?"回整机":"下一步";
}
const disassembly=steps.findIndex(([name])=>name==="pry");
const inExit=()=>step>=disassembly&&mode!=="boarddrop";
const tints={bond:[.20,.67,.60],guide:[.06,.52,.49],upper:[.89,.54,.17],cushion:[.23,.55,.94],spacer:[.91,.94,.98]};
const at=(a,r,z)=>[r*Math.cos(a*D),r*Math.sin(a*D),z];
let right,up,eye,center,sw,sh,scale,cx,cy,span;
let mode="shell",tab=0,step=-1,resume=-1,custom=false,spread=0,zoom=1,px=0,py=0;
let plain=false,labels=true,aligned=true,draw,travel={},solo="",xray=false,ghost=false,hiddenSet=[];
const isClip=()=>mode.startsWith("clip");
const paintOf=m=>{
  if(mode==="battery"&&tab===4&&pinFocus&&m.group==="leads"&&m.name!==leadName(pinFocus))return [.62,.68,.71];
  return !plain&&tints[m.group]||m.rgb;
};
function distance(group){
  // During removal the upper ring stays in place until the top cover is clear.
  const t=travel[group]||0;
  if(atKey()&&group==="key")return -lock.button_air_mm*spread;
  if(group==="nuts"&&step>=0){
    if(mode==="turn")return -nutFloat*limit((spread-.50)/.25,0,1);
    if(route==="B"&&["bond","boarddrop"].includes(mode))return -nutFloat;
    if(["unseat","extract","spacer","guide"].includes(mode))return -nutFloat;
    if(mode==="fix")return -Math.min(nutFloat,distance("fix"));
  }
  if(mode==="unfasten"){
    if(group==="fix")return t*limit(spread/.5,0,1);
    if(group==="guide")return t*limit((spread-.5)/.25,0,1);
    if(group==="spacer")return t*limit((spread-.75)/.25,0,1);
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
  const levels=step>=0&&["install","remove"].includes(mode)?[["back","nuts","cradle"]]:mode==="base"?[["back","tape","pads"],["pads","tape"]]:mode==="battery"&&tab===0?[["film"],["back"]]:mode==="bridge"?[["board","probe"]]:
    [["lid","key",...(shown.lid?["back","tape","pads"]:[])],["upper","cushion"],
    ["tube"],["guide","fix","spacer"],["tape","pads"],["back"],["film"],["pack"],["probe"]];
  const active=all.filter(g=>shown[g]);
  hiddenSet=[];
  for(const level of levels){
    const picked=active.filter(k=>level.includes(k));
    if(picked.length&&picked.length<active.length){hiddenSet=picked;break}
  }
  if(step>=0&&["install","remove"].includes(mode)&&hiddenSet.includes("back"))hiddenSet.push("cradle");
  if(cutting())hiddenSet=[];
  $("xray").hidden=$("ghost").hidden=!hiddenSet.length;
  if(!hiddenSet.length)xray=ghost=false;
  $("ghost").setAttribute("aria-pressed",String(ghost));
  const title=hiddenSet.includes("cradle")?"隐藏底座与托具":hiddenSet.includes("back")&&hiddenSet.includes("lid")?"隐藏外壳":
    hiddenSet.includes("lid")?"隐藏上盖":hiddenSet.includes("back")?"隐藏底座":
    hiddenSet.map(k=>palette[k]).join("、");
  $("ghost").title="半透明对照 · "+title.replace("隐藏","");
  $("revealed").textContent="右侧 · "+(title.startsWith("隐藏")?"":"隐藏")+title;
  $("xray").setAttribute("aria-pressed",String(xray));
  $("toggle").setAttribute("aria-pressed",String(labels&&!xray&&!ghost));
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
  $("ray").setAttribute("x2",angle===null?0:archive.radius*Math.cos(angle*D));
  $("ray").setAttribute("y2",angle===null?0:-archive.radius*Math.sin(angle*D));
  document.querySelectorAll("#sites [data-kind]").forEach(b=>{
    b.setAttribute("aria-pressed",String(selected===b.dataset.kind&&+b.dataset.n===locations[selected]));
  });
}
function initLocations(){
  let svg='<circle r="'+archive.radius+'" fill="#e8f1f3" stroke="#849ca5" stroke-width=".6"/>'+
    '<circle r="'+ringRadius+'" fill="none" stroke="#becfd5" stroke-width=".7"/>'+
    '<rect x="-5" y="38" width="10" height="4" rx="1.3" fill="#4e6772"/>'+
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
  if(turning())rotateFixture();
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
  mode=key;step=n;tab=sub;spread=1;travel={};xray=ghost=false;
  aligned=true;custom=false;zoom=1;px=py=0;center=[0,0,0];span=0;
  let title,desc,tabs=[],caption="灯面朝上",parts=all,slider="";
  const lift=(keys,z)=>{for(const k of keys)travel[k]=z};
  basis(251,48);
  switch(mode){
    case "base":{
      ({title,caption,desc,tabs,parts,slider=""}=baseView(lift));
      break;
    }
    case "battery":case "bridge":{
      ({title,caption,desc,tabs,parts}=inspectView());
      break;
    }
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
    case "seat":basis(285,-23,true);parts=pcbSet;lift(["receiver"],16);
      slider="主板与接板治具分离";spread=.87;caption="灯面朝下 · 承托";break;
    case "sheets":basis(285,-53,true);parts=pcbSet;caption="板背 · 临时薄片";break;
    case "bond":
      if(route==="B"){
        basis(255,38);parts=["back","nuts","pack","film","thermistors","bond"];
        lift(["pack","film","thermistors","bond"],14);spread=.85;
        slider="提起无引线假包";caption="仓底 · 干放代用片";
      }else{
        basis(270,-64,true);parts=["pack","film","thermistors","bond"];
        center=fittedCell.slice();span=66;caption="贴合面朝上";
      }
      break;
    case "bundle":basis(285,-41,true);parts=bundle;caption="板背 · 无电样件";break;
    case "boarddrop":case "boardlift":
      basis(255,24);parts=loaded;lift([...pcbSet,...edgeSet],25);
      slider="单独提板";caption="灯面朝上 · 假包固定";spread=mode==="boarddrop"?1:0;break;
    case "install":case "remove":
      basis(285,-24,true);parts=loaded;
      lift(["back","nuts","cradle"],-27);
      slider="抬起底座";caption="灯面朝下 · 主板受托";spread=mode==="remove"?0:.88;break;
    case "turn":
      parts=loaded;spread=0;rotateFixture();
      slider="整体翻转";caption="倒装 → 翻正";break;
    case "unseat":basis(255,24);parts=loaded;lift(["receiver"],16);
      caption="灯面朝上 · 撤托";spread=0;slider="移开接板治具";break;
    case "extract":basis(262,41);parts=loaded;caption="灯面 · 两侧片尾";break;
    case "infill":case "peel":basis(270,80);parts=locked;caption=mode==="infill"?"侧缝补齐":"侧缝已剥离";break;
    case "unfasten":basis(247,29);parts=locked;lift(["fix"],32);lift(["guide"],15);lift(["spacer"],6);
      slider="松螺钉 → 下架 → 硬垫";caption="保持电池位置";spread=0;break;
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
        parts=all;basis(284,31);caption="封闭机身";title="封闭版整机";
        desc="机身外径 "+(archive.radius*2)+" mm，底座采用连续树脂底板。点击「透视」或「半透」查看内部，切至「封闭底座」检查低脚垫和底板剖面。";
      }else if(tab===1){
        basis(244,-48,true);caption="底座外侧";title="绝缘贴与脚垫";
        desc="防掉贴覆盖四枚螺母。四枚防滑脚垫分别嵌入圆座内，承重后的实际离桌高度需测量。";
      }else if(tab===2){
        parts=["back"];basis(270,58);caption="底座内侧";title="封闭底座与扣位";
        desc="底座外径 "+(archive.radius*2)+"，中央平面承接电池，四孔锁紧主板，外圈有三处扣位。点数字放大暗扣。";
      }else{
        parts=lidSet;basis(270,-58,true);caption="上盖内侧";title="上盖组件";
        desc="上盖环槽宽 "+lock.groove_width_mm.toFixed(2)+"、深 "+lock.groove_depth_mm.toFixed(2)+"。中心放按键帽，导音管留在下架。三处定位唇先入槽，三只弹臂再扣合。";
      }
      break;
    case "pry":{
      const i=tab%3,a=lock.pry_angles_deg[i];
      tabs=["起盖口 1","起盖口 2","起盖口 3","三片同看"];
      if(tab===3){center=[0,0,0];basis(270,59);span=129;caption="三个浅口"}
      else{center=at(a,archive.radius+5,0);basis(a-75,18);span=23;caption="浅口 · "+a+"°"}
      title="沿浅口分步起盖";slider="三片楔同步推进";spread=0;
      desc="断电后，三片塑料楔沿底座平面轮流小步推进。每片最多伸入 0.92，碰到止挡即停。上盖只抬起 0.32，需扶稳后再直上取下。";
      break;
    }
    case "explode":
      parts=all;basis(247,16);caption="沿主板法向分层";
      for(const m of shapes)travel[m.group]=m.lift;
      title="整机爆炸图";slider="分层距离";
      desc="沿轴向分层。主板、电池和引线保持相对位置，外侧填缝轮廓用于辨识。按「装配步骤」查看无电样件的拆装顺序。";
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
        "黄铜 M2 螺母对边 "+archive.nutAF.toFixed(2)+"、厚 "+archive.nutHeight.toFixed(2)+"。螺母应贴紧底座内肩，膜只防掉落。锁好后先撤托具再贴膜。"][tab];
      break;
    }
    case "ties":
      parts=tab===2?["guide","upper"]:[...pcbSet,"spacer","guide","fix","upper","cushion"];
      center=at(102,28.5,3.3);basis(283,34);span=22;
      tabs=["分层","开盖落位","双层单看"];caption="上环近景";title="上下层配合";
      if(tab!==1){lift(["upper","cushion"],6);slider="上环抬高";center[2]+=2}
      desc="隔光壁厚 "+lock.wall_mm.toFixed(2)+"，上环高 "+(lock.seat_z_mm-lock.upper_base_mm).toFixed(2)+"。合盖时下架主墙与上环底面间隔 "+mainGap.toFixed(2)+"，开盖后随压垫回弹增至 "+(mainGap+freeTravel).toFixed(2)+"。"+(tab===1?"":"滑杆可继续提起上环。");break;
    case "mic":
      tabs=["导音管","定位圈","上盖内"];
      parts=tab===2?lidSet:[...pcbSet,"guide","upper",...(tab?[]:["tube"])];
      center=[...mic,tab===0?5.6:3];span=tab?17:23;
      if(tab===0){basis(229,42);lift(["tube"],8);slider="抬起导音管";spread=.8}
      if(tab===1)basis(270,82);
      if(tab===2)basis(245,-56,true);
      caption=["从灯面装入","下架一体管座","上盖平整密封面"][tab];
      title="麦克风导音管";
      // The bypass of the two optical walls limits the usable bore (interfaces.py).
      desc="下架定位圈局部内径 Ø"+lock.tube_guide_id_mm.toFixed(2)+"，通道最窄处通规 Ø3.70。Ø3.00 管名义单边余量仅 0.35。上环偏转 1° 仍可能合盖，却会挤管。请将上下缺口与 U7 进音孔对中。";break;
    case "rt":
      parts=tab?["board"]:pcbSet;center=[10,-23.8,-3.3];basis(295,-55,true);span=19;
      caption="板背近景";tabs=["探头贴合","移开探头"];title="U2 与 RT2";
      desc="板温探头贴在充电芯片 U2 的塑封顶面中央。引线分别接 J6、J7，胶区与支点为简化示意。";break;
    case "usb":
      center=[0,-36,-3];basis(260,-9);span=33;caption="接口近景";title="USB-C 开口";
      desc="核对接口与底座开口、上盖边缘的位置。实际插头需试插到底，检查插拔空间与壳体间隙。";break;
    case "button":{
      tabs=["整体","空程放大"];
      parts=["board","lid","key"];
      const stop=shapes.find(m=>m.name==="switch").bounds[2][1];
      center=[0,0,tab?stop:3.3];span=tab?8:32;
      basis(-90,0);caption="按键中心剖面";title="按键帽与开关";
      if(lock.button_air_mm>0)slider="按下至接触";
      spread=0;
      desc="键帽与开关之间留 "+lock.button_air_mm.toFixed(2)+" 空程。接触后开关名义行程 0.25，总行程 "+
        (lock.button_air_mm+.25).toFixed(2)+"。滑杆只演示接触前的移动，回弹须试装确认。";
      break;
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
      tabs=["行程","底座","上盖","分开","根部"];parts=tab===1?["back"]:tab===2?["lid"]:["back","lid"];
      if(tab===0){
        // Leave some free travel beyond the ramp to make release clearly visible.
        lift(["lid"],lock.clip_clear_lift_mm+.32);slider="抬升上盖";spread=0;
        basis(a+228,14);
      }
      if(tab===4){
        parts=["lid"];center=at(a,lock.window_r_mm-1,lock.arm_root_z_mm-1.0);
        basis(a-90,0);span=8;
      }
      if(tab===3){lift(["lid"],6);slider="分离上盖";center=add(center,[0,0,3]);basis(a+228,12)}
      caption="暗扣 "+(i+1)+(cutting()?" 剖面":"")+" · "+a+"°";
      title=["暗扣行程","底座扣位","上盖弹臂","对照上下件","弹臂根部"][tab];
      desc=tab===4?"上盖单件回到自由状态。弹臂宽 "+lock.clip_width_mm.toFixed(2)+"、厚 "+lock.arm_thickness_mm.toFixed(2)+"。直段净缝 "+
        (lock.window_r_mm-lock.arm_stem_r_mm-lock.arm_thickness_mm).toFixed(2)+"，根部圆角处最窄 "+lock.arm_root_clearance_mm.toFixed(2)+"。检查成形后有无粘连。":
        tab===0?"拖动滑杆提盖，观察斜面引导挂钩向圆心让位。扣合时内收 "+lock.clip_set_mm.toFixed(2)+"，提盖 "+peakStart.toFixed(2)+" 后达到最大内收量 "+lock.clip_peak_mm.toFixed(2)+"。":
        "上盖挂钩朝外，扣入底座内壁。仅在接缝浅口分步起盖，遇阻先落回检查。";
    }
  }
  if(step>=0){
    [,title,desc]=steps[step];
    desc=guidance(mode,desc);
    if(mode!=="pry")tabs=[];
    if(route==="B")parts=parts.filter(k=>k!=="leads");
    if(route!=="C"&&mode==="bond")title=route==="A"?"代用片与绝缘膜":"独立放置无引线假包";
  }
  if(step>=0&&onCradle())parts=parts.filter(k=>k!=="tape"&&k!=="pads");
  showParts(parts);switchTabs(tabs);
  showLocations();inspectReadout();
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
  $("takeApart").setAttribute("aria-pressed",String(inExit()));
  $("progress").hidden=$("steps").hidden=step<0;
  $("layers").hidden=step>=0;
  routeControls();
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
    let zmax=Math.max(...active.map(m=>m.bounds[2][1]+offsetOf(m)+(m.group==="cushion"?padExpansion():0)));
    const diameter=shown.lid||shown.back?2*archive.radius:shown.board?78:74;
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
  if(xray||ghost||!labels||!aligned||custom){
    svg.replaceChildren();hotspots.replaceChildren();return;
  }
  const art=[],occupied=[],tiny=sw<630;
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
    let Y=limit(y+dy*(tiny?37:59),tiny?62:81,sh-(tiny?67:80));
    const near=Y=>occupied.some(([a,b,w])=>Math.abs(X-a)<(width+w)*.5+3&&Math.abs(Y-b)<34);
    if(near(Y)){
      const next=[-35,35,-70,70].map(d=>Y+d).find(u=>u>60&&u<sh-66&&!near(u));
      if(next===undefined)return;
      Y=next;
    }
    occupied.push([X,Y,width]);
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
    if(tab===4){
      const a=lock.angles_deg[i];
      label(at(a,lock.arm_stem_r_mm+.5,lock.arm_root_z_mm-1.55),"弹臂",-1,.65);
      label(at(a,lock.window_r_mm-.5,lock.arm_root_z_mm-.6),"直段净缝",1,-.5);
    }
    else if(tab===1)label(at(lock.angles_deg[i],Math.hypot(p[0],p[1])-peakStart,p[2]+peakStart),"底座扣位",-1);
    else if(tab!==0)label(sumAt(at(lock.angles_deg[i],Math.hypot(p[0],p[1])-armOffset(),p[2]),"lid"),"上盖挂钩",-1,.6);
    else{
      const a=lock.angles_deg[i],off=armOffset(),s=distance("lid");
      label(at(a,Math.hypot(p[0],p[1])-.83-off,p[2]+s),"上盖挂钩",-1,.9);
      label(at(a,lock.window_r_mm+.3,p[2]+.9),"底座扣位",1,-1);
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
    if(tab===3)lock.pry_angles_deg.forEach((a,i)=>label(at(a,archive.radius+8+wedgeOut(),1),"浅口 "+(i+1),[1,-1.1,tiny?-1:1.1][i],[-.3,-.8,.95][i]));
    else label(at(lock.pry_angles_deg[tab],archive.radius+5+wedgeOut(),1),"起盖片",1,-1.4);
  }
  else if(mode==="mic"||mode==="tube"){
    if(tab===0)label(sumAt([...mic,4.9],"tube"),"导音管",1);
    else label([...mic,tab===1?.1:5.84],tab===1?"进音孔":"密封面",1);
  }
  else if(mode==="rt")label([10,-23.8,tab?-2.6:-3.5],tab?"U2":"RT2",1);
  else if(atKey()){
    const stop=shapes.find(m=>m.name==="switch").bounds[2][1];
    label([-.8,0,stop+.45+lock.button_air_mm*(1-spread)],"键帽推杆",-1,-1);
    label([.9,0,stop-.5],"开关",1,1);
  }
  else if(mode==="usb")label([0,-38.5,-3.3],"USB-C",1);
  else if(["battery","bridge","bond","base"].includes(mode))inspectionNotes(art,markup,label,guide,tiny);
  else if(!tooClose){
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
          label([28,16,base.table],"防滑脚垫",-1);
          label([...holes[2],lock.film_face_z_mm-.15],"防掉贴",1,1);
        }
        break;
      case "infill":case "peel":for(const [i,e] of bridges.entries())
        label(at(e.angle,mode==="peel"?e.radius:e.radius+.4,e.top),"第 "+(i+1)+" 段",Math.cos(e.angle*D)>0?-1:1,Math.sin(e.angle*D)>0?1:-1);
        break;
      case "nuts":label(sumAt([...holes[1],nutBottom],"nuts"),"六角螺母",1);break;
      case "cradle":case "withdraw":
        label(sumAt(at(315,28.5,lock.shell_floor_z_mm-2),"cradle"),"螺母托具",1);
        break;
      case "tape":label(sumAt([...holes[1],lock.film_face_z_mm-.15],"tape"),"防掉贴",1);break;
      case "key":label([0,0,1.5],"按键帽");label([...mic,5.84],"声孔",1,1);break;
      case "sheets":case "extract":{
        for(const sign of [-1,1]){
          const tip=mode==="sheets"?[sign*14,sign*5.8,-2.25]:[sign*37.07,sign*5.8,12];
          label(tip,mode==="sheets"?"工艺片通道":"片尾",-sign,sign*1.09);
        }
        break;
      }
      case "bundle":
        label([0,-7,cell.floor],route==="C"?"候选胶片":"等厚代用片",1,1.15);
        label(centreOf("ntc_10k"),"探头",-1,-1.10);
        break;
      case "boarddrop":case "boardlift":
        label(sumAt([0,-36,-2.8],"board"),"USB-C",1,1.3);
        if(spread>.69)label([-8,-9,cell.top],"无引线假包",-1,1.32);break;
      case "seat":case "unseat":
        label(sumAt([...holes[0],5.95],"receiver"),"接件治具",.7,-1.3);
        if(spread>.45&&!tiny)label([...holes[2],0],"定位孔",-1,.89);
        break;
      case "install":case "remove":
        label(sumAt(at(236,39,-8),"back"),"底座",1,-1.2);
        if(spread>.52)label([0,-36,-2.8],"USB-C",1,1.0);
        break;
      case "turn":
        label([...holes[0],5.95],"接板治具",1,-1.0);
        label(at(315,28.5,-13),"螺母托具",-1,1.20);
        break;
      case "spacer":label(at(50,30.2,seatThickness),"硬垫",1);break;
      case "guide":label(sumAt([...holes[0],lock.ear_top_mm],"guide"),"下架耳位",1);break;
      case "fix":label(sumAt([...holes[0],screwTop],"fix"),"半圆头螺钉",1);break;
      case "upper":label(sumAt(at(135,28.5,6),"upper"),"上环",-1);break;
      case "cushion":label([...padPoints[0],padSeat],"软垫",-1);break;
      case "explode":
        if(spread>.78&&sh>430){
          label(sumAt([-20,5,7.34],"lid"),"上盖",-1,0);
          label(sumAt(at(320,28.5,5),"upper"),"上环",1,-.35);
          label(sumAt(at(201,28.5,1.3),"guide"),"下架",-1,-.48);
          label([30,-9,0],"主板组件",1,0);

          label(sumAt([25,-16,-6],"back"),"底座",1,.1);
        }
        break;
    }
  }
  svg.innerHTML=art.join("");
  hotspots.innerHTML=markup.join("");
}
function render(move=false){
  fit();
  const overlay=$("through");
  overlay.hidden=!ghost;
  if(!ghost&&overlay.width>1){overlay.width=1;overlay.height=1}
  if(ghost){
    // Render exactly the same pose without the selected covering layer.
    // A second frame preserves all hidden-surface tests in both backends.
    interior=true;
    try{draw(move)}finally{interior=false}
    if(overlay.width!==view.width||overlay.height!==view.height){
      overlay.width=view.width;overlay.height=view.height;
    }
    const ctx=overlay.getContext("2d");
    ctx.clearRect(0,0,overlay.width,overlay.height);
    ctx.drawImage(view,0,0);
  }
  draw(move);section();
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
    if(!routeSteps(route).includes(n))route=dryFit.includes(steps[n][0])?"A":stripTest.includes(steps[n][0])?"B":"C";
    select(steps[n][0],0,n);
    if(innerWidth>860)document.querySelector("aside").scrollTop=0;
    else $("stage").scrollIntoView({block:"nearest"});
  }
}
function controls(){
  initLocations();bindInspector();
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
  $("hotspots").onclick=e=>{
    if(e.target.dataset.clip)openClip(e.target.dataset.clip);
    if(e.target.dataset.edge)jumpEdge(+e.target.dataset.edge);
  };
  const toggleWalk=()=>walkthrough(step>=0?-1:resume>=0?resume:0);
  $("walk").onclick=toggleWalk;
  $("takeApart").onclick=()=>{
    if(inExit())return walkthrough(-1);
    if(step<0)route="C";
    walkthrough(route==="A"?routeSteps(route).at(-1):disassembly);
  };
  $("openPry").onclick=()=>{if(step>=0)resume=step;moveTo("pry")};
  for(const [key,test] of Object.entries(routes)){
    const b=document.createElement("button");
    b.dataset.route=key;b.textContent=test.label;b.title=test.hint;
    b.onclick=()=>{if(route!==key){route=key;walkthrough(0)}};
    $("routes").append(b);
  }
  $("prev").onclick=()=>{const seq=routeSteps(route);walkthrough(seq[seq.indexOf(step)-1]??-1)};
  $("next").onclick=()=>{
    const seq=routeSteps(route),next=seq[seq.indexOf(step)+1];
    if(next===undefined)moveTo("shell");
    else walkthrough(next);
  };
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
      custom=true;$("mechanism").hidden=true;$("locations").hidden=true;$("inspect").hidden=$("fitCheck").hidden=true;tally();schedule();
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
    $("plain").textContent=plain?"显示区分色":"还原模型色";tally();schedule();
  };
  $("xray").insertAdjacentHTML("afterbegin",icon("xray"));
  $("xray").onclick=()=>{ghost=false;xray=!xray;cutLayers();schedule()};
  $("ghost").onclick=()=>{xray=false;ghost=!ghost;cutLayers();schedule()};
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
    if(xray||ghost){xray=ghost=false;labels=true;cutLayers();schedule();return}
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
  controls();
  function linkedView(){
    const entry=location.hash.slice(1);
    if(entry==="root")return select("clip1",4);
    route="C";
    if(/^assembly(-[abc])?$/.test(entry)){
      if(entry.includes("-"))route=entry.at(-1).toUpperCase();
      return walkthrough(0);
    }
    if(entry==="disassembly")return walkthrough(disassembly);
    if(entry==="receiver")return walkthrough(steps.findIndex(([k])=>k==="seat"));
    // Preserve #bond as the tape section. Every walkthrough step also has a unique URL.
    const requested = entry.startsWith("step-") ? entry.slice(5) : entry;
    const i = steps.findIndex(([key])=>key===requested);
    if(i>=0 && entry!=="bond")return walkthrough(i);
    if(entry==="screw"||entry==="pad")return select("screw",entry==="pad"?3:4);
    if(["cell","pack","bond","wires","clearance","section"].includes(entry))
      return select("battery",({bond:1,wires:4,clearance:3,section:2})[entry]||0);
    if(/^edge[1-4]$/.test(entry))return select("bridge",Number(entry.slice(-1)));
    if(entry==="contacts")return select("bridge");
    if(["base","inside","feet","floor","foot"].includes(entry))
      return select("base",({inside:1,feet:2,floor:3,foot:4})[entry]||0);
    if(Object.prototype.hasOwnProperty.call(closeups,entry)||/^clip[1-3]$/.test(entry))return select(entry);
    select(Object.prototype.hasOwnProperty.call(views,entry)?entry:"shell");
  }
  window.addEventListener("hashchange",linkedView);
  linkedView();
}
unpack().then(start).catch(err=>{
  $("load").hidden=false;$("load").textContent="预览无法启动。"+err.message; console.error(err);
});
