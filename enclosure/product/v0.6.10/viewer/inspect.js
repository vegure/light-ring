// Readouts use coordinates recovered from the actual STL scene. The five
// inspector inputs below deliberately never mutate the geometry or the BOM.
const {cell,bridges,wires,base}=archive;
let sectionRay=0;
const edgeSet=bridges.map((_,i)=>"edge"+(i+1));
const cellSet=["pack","film","thermistors","leads"];
const mm=v=>v.toFixed(2);
const atCell=()=>mode==="battery"&&(tab===2||tab===3);
const atEdge=()=>mode==="bridge"&&tab>0;
const atBase=()=>mode==="base"&&tab>2;
const armature=()=>atCell()||atEdge()||atBase();
const fittedCell=[cell.sectionX,cell.center[1],cell.top-cell.film-cell.size[2]/2];
const leadIds=[2,3,4,5,13,14];
const leadName=n=>"lead_j"+n;
const pinEnd=n=>{
  const route=wires[leadName(n)].tangent_polygon_mm;
  return route[route.length-1];
};
const leadBounds=()=>leadIds.map(n=>archive.parts.find(m=>m.name===leadName(n)).bounds);
const centreOf=name=>archive.parts.find(m=>m.name===name).bounds.map(([a,b])=>(a+b)/2);
const segmentTitle=e=>e.start+"° – "+e.end+"°";
const isEdge=m=>m.name.startsWith("edge_");
// These steps show only the pre-applied underside lap. The radial infill
// is placed after tightening and peeled before removal. Board-only lifting
// is restricted to the unconnected, unbonded dummy on route B.
const preapplied=()=>step>=0&&(route==="A"||["boarddrop","bundle","install","turn","unseat","extract","spacer","guide","fix","withdraw","tape"].includes(mode));
const lapMask=m=>preapplied()&&isEdge(m);
// The two clipped copies reuse the original mesh. The slit shown here follows
// the nominal separation study in movement.py, not a cutting-depth instruction.
function* drawItems(){
  for(const m of shapes){
    if(!renderable(m))continue;
    if(rework.has(mode)&&isEdge(m)){
      yield [m,distance("board"),0,37.35];
      yield [m,distance("back"),37.65,100];
    }else yield [m,offsetOf(m),0,100];
  }
}
function baseView(lift){
  const tabs=["外底","内底","脚垫","底板剖面","脚座剖面"];
  if(tab===0){
    basis(252,-51,true);
    return {tabs,parts:all,title:"一体成形的封闭底座",caption:"外底 · 朝上",
      desc:"电池下方是连续的黑色树脂底板。机身没有散热孔，四个螺母窝由绝缘贴覆盖。USB 接口和声孔保留，外壳未做防水认证。"};
  }
  if(tab===1){
    basis(254,59);
    return {tabs,parts:["back"],title:"连续的电池仓底",caption:"底座内侧",
      desc:"中央平面直接承接绝缘导热胶。检查仓底翘曲和支撑残留，确认导线出口、定位筋、四个安装孔与三处扣位通畅。"};
  }
  if(tab===2){
    basis(268,-30,true);lift(["pads"],-13);lift(["tape"],-5);
    return {tabs,parts:baseSet,title:"四块低脚垫",caption:"外底 · 分层",slider:"移开脚垫与贴膜",
      desc:"四块圆形脚垫各嵌入独立浅座。四片薄膜贴在螺母窝外，不能贴进窝内。拖动下方滑杆查看安装位置。"};
  }
  const socket=tab===4,angle=cutAngle();
  basis(angle-90,0);
  center=socket?at(angle,Math.hypot(...base.centers[sectionRay]),base.bottom+.40):[0,0,-6];
  span=socket?14.4:94;
  return {tabs,parts:socket?["back","pads"]:["back","bond","pack","film","board"],
    title:socket?"低脚垫与桌面间隙":"穿过板心的底板剖面",
    caption:socket?"脚座 "+(sectionRay+1)+" · 剖面":"剖面 · "+angle+"°",
    desc:socket?"青色为脚垫，虚线为名义桌面。脚垫嵌入底壳，接触桌面并留出底隙。下方可选择四个位置。":
      "剖面穿过中央连续底板、绝缘导热胶、电池、保护膜和主板。选择角度交叉检查，改看「电池仓」可放大上方间隙。"};
}
function inspectView(){
  const e=bridges[tab-1];
  if(mode==="bridge"){
    const tabs=["总览","第 1 段","第 2 段","第 3 段","第 4 段"];
    if(!tab){
      basis(270,90);
      return {tabs,parts:["back",...pcbSet,...edgeSet],title:"四段可拆导热件",caption:"灯面 · USB 向下",
        desc:"点选编号查看板边剖面。先在主板背面预贴绝缘导热胶泥，锁好主板后再补外侧缝隙。拆卸前先剥去侧缝胶泥。"};
    }
    basis(e.angle-90,0);
    center=at(e.angle,e.radius+.06,-1.35);span=7.1;
    return {tabs,parts:["board","back",edgeSet[tab-1]],title:"板边导热件 · 第 "+tab+" 段",
      caption:"径向剖面 · "+e.angle+"°",
      desc:"左侧是主板，右侧是底座内壁。胶泥从板背延至板边，顶部低于灯面 "+mm(e.reveal)+" mm。核对实际侧缝，避免挤到焊点、LED 或暗扣。"};
  }
  const tabs=["布置","导热胶","剖面","余量","引线"];
  if(!tab){
    basis(261,60);
    return {tabs,parts:[...baseSet,"bond",...cellSet],title:"封闭底座与电池",caption:"壳内 · 隐藏主板",
      desc:"主板已隐藏。电池通过一张绝缘导热双面胶固定在树脂仓底，浅金色为上膜。检查贴合和六根引线。贴牢之后不可单独提起主板。"};
  }
  if(tab===1){
    basis(270,85);
    return {tabs,parts:["back","bond"],title:"绝缘导热双面胶",caption:"树脂仓底",
      desc:"胶片直接贴合树脂平面，不能通过加厚胶片来挤紧电芯。保护膜和胶层均需检查破损、起皱与气泡。"};
  }
  if(atCell()){
    const close=tab===3;
    center=close?[cell.sectionX,cell.sheetY,cell.top+cell.air*.5]:fittedCell.slice();
    span=close?6:57;
    basis(0,0);
    return {tabs,parts:["back","board","pack","film","bond"],title:close?"电池上方的膨胀空间":"电池仓纵剖面",
      caption:"剖面 · X "+mm(cell.sectionX),
      desc:close?"橙色带标出单侧增厚的暂估区间，虚线是暂估边界。展开「核算膨胀余量」可代入实测尺寸。":
        "沿胶片中心剖切。树脂底板上方依次为导热胶、电池、绝缘膜和板底空气层。切换「余量」查看间隙。"};
  }
  const boxes=leadBounds();
  const ranges=[0,1,2].map(i=>[Math.min(...boxes.map(b=>b[i][0])),Math.max(...boxes.map(b=>b[i][1]))]);
  center=ranges.map(([a,b])=>(a+b)/2);
  span=Math.max(34,(ranges[0][1]-ranges[0][0]+5)*1.24);
  basis(265,45);
  return {tabs,parts:[...cellSet,"board"],title:"六根引线与焊点",caption:"板背接线 · 局部",
    desc:"对照 J2 至 J5、J13 和 J14 的焊点。模型止于焊锡包络，需实装确认线长、弯曲半径和应力释放。操作前断能并绝缘，禁止拉线提板。"};
}
function bindInspector(){
  const defaults=[
    ["chamber","树脂内底至板底最小仓高",cell.chamber],
    ["height","电池包初始厚度",cell.size[2]],["tape","绝缘导热胶厚度",cell.tape],
    ["film","上膜含胶厚度",cell.film],["allowance","单侧增厚假设",cell.allowance],
  ];
  const box=$("fitInputs");
  for(const [key,name,v] of defaults){
    const label=document.createElement("label");
    label.textContent=name;
    const el=document.createElement("input");
    el.type="number";el.inputMode="decimal";el.min=key==="allowance"?"0":"0.001";
    el.max="50";el.step="any";el.required=true;el.value=mm(v);el.id="measure-"+key;
    el.setAttribute("aria-label",name+"，毫米");
    label.append(el);box.append(label);
  }
  function recalc(){
    const inputs=[...box.querySelectorAll("input")];
    const valid=inputs.every(el=>el.validity.valid);
    const [h,pack,tape,film,increase]=inputs.map(el=>el.valueAsNumber);
    const air=h-pack-tape-film,remaining=air-increase;
    const inRange=pack>=cell.limitThickness[0]&&pack<=cell.limitThickness[1];
    const fit=h>=cell.minChamber-1e-8;
    const enough=remaining>=cell.residual-1e-8;
    const ok=valid&&inRange&&fit&&enough;
    const format=v=>Number(v.toFixed(5)).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:5});
    $("fitCheck").classList.toggle("warn",!ok);
    $("balance").value=!valid?"请检查数值":!fit?"仓高不足":!inRange?"包厚超范围":format(remaining)+" mm";
    const warnings=[];
    if(!fit)warnings.push("最小仓高低于 "+mm(cell.minChamber)+"，禁止压装。");
    if(!enough)warnings.push("增厚后余量低于 "+mm(cell.residual)+"。");
    if(!inRange)warnings.push("电池包厚度须在 "+cell.limitThickness.map(mm).join("–")+" 之间。");
    $("fitResult").textContent=valid?"仓高 "+format(h)+"，初始净空 "+format(air)+"，扣除增厚后余 "+format(remaining)+" mm。"+
      (ok?"按输入值满足暂定尺寸条件。":warnings.join("")):"请填写有效的毫米数值。";
  }
  box.addEventListener("input",recalc);
  $("nominal").onclick=()=>{
    for(const [key,,value] of defaults)$("measure-"+key).value=mm(value);
    recalc();
  };
  recalc();
  $("inspect").onclick=ev=>{
    const ray=ev.target.closest("[data-ray]");
    if(ray){
      sectionRay=+ray.dataset.ray;
      select("base",tab);
      if(innerWidth<=860)stage.scrollIntoView({block:"nearest"});
    }
    if(ev.target.closest("[data-base]"))moveTo("base");
    const sector=ev.target.closest("[data-edge]");
    if(sector)jumpEdge(+sector.dataset.edge);
    const pin=ev.target.closest("[data-pin]");
    if(pin){
      const n=+pin.dataset.pin;
      pinFocus=pinFocus===n?0:n;
      for(const b of $("inspect").querySelectorAll("[data-pin]"))
        b.setAttribute("aria-pressed",String(+b.dataset.pin===pinFocus));
      if(pinFocus){
        const v=wires[leadName(pinFocus)];
        const source={battery:"电池",ntc_10k:"10 kΩ 探头",ntc_100k:"100 kΩ 探头"}[v.from_body];
        $("wireNote").textContent=source+" → "+v.terminal+"　外径 "+mm(v.outer_mm)+"，模型路径 "+mm(v.dressed_length_mm)+" mm。路径长度仅供核对，需另留装配余量。";
      }else $("wireNote").textContent=wireHint;
      if(innerWidth<=860)stage.scrollIntoView({block:"nearest"});
      schedule();
    }
  };
}
const wireHint="点编号高亮引线并查看起点，再点恢复。颜色仅用于辨识，接线须按原理图复核。";
let pinFocus=0;
const thermalCaution=()=>'<p class="thermal">导热效果受胶层贴合和放置表面影响，温控降档后的电芯热点与外壳温度仍需整机实测。</p>';
function inspectReadout(){
  const node=$("inspect");
  node.hidden=!["battery","base","bridge"].includes(mode);
  $("fitCheck").hidden=mode!=="battery"||tab===1||tab===4;
  pinFocus=0;
  if(node.hidden){node.replaceChildren();return}
  const row=(a,b,c="")=>'<div class="measurement"><span class="dimension">'+
    (c?'<i class="chip" style="background:'+c+'"></i>':'')+a+'</span><b>'+b+'</b></div>';
  const note=s=>'<p class="note">'+s+'</p>';
  const col=k=>"#"+shapes.find(m=>m.name===k).color;
  if(mode==="base"){
    const dimensions=[
      row("底座外径","Ø"+mm(archive.radius*2)+" mm")+row("中央树脂厚度",mm(base.thickness)+" mm",col("rear"))+
        row("名义底隙",mm(base.stand)+" mm")+row("防掉贴离桌",mm(base.clearance)+" mm")+thermalCaution(),
      row("中央树脂厚度",mm(base.thickness)+" mm",col("rear"))+
        row("电池仓净高",mm(cell.chamber)+" mm")+row("绝缘导热胶",mm(cell.tape)+" mm",col("cell_bond"))+
        note("树脂粘接性能与胶种、清洁度和固化工艺相关，试片通过后再贴。"),
      row("脚垫数量",base.centers.length+" 块")+row("外径 × 厚度","Ø"+mm(base.footD)+" × "+mm(base.foot)+" mm",col("foot_1"))+
        row("脚垫嵌入",mm(base.recess)+" mm")+row("防掉贴厚度",mm(base.film)+" mm",col("retainers"))+
        note("结合桌隙验收脚垫高度。检查四点同时着地，避免底壳摇晃或贴膜蹭桌。"),
      row("中央树脂厚度",mm(base.thickness)+" mm",sectionColors.rear)+
        row("绝缘导热胶",mm(cell.tape)+" mm",sectionColors.cell_bond)+
        row("电池名义厚度",mm(cell.size[2])+" mm",sectionColors.battery)+row("板底空气层",mm(cell.air)+" mm"),
      row("自由厚度",mm(base.foot)+" mm",sectionColors.foot_1)+
        row("嵌入深度",mm(base.recess)+" mm")+row("名义桌隙",mm(base.stand)+" mm")+
        row("中心 X / Y",base.centers[sectionRay].map(mm).join(" / ")+" mm")+
        note("这里按未压缩、平直底面计算，承重后的实际离桌高度须测量。")
    ];
    node.innerHTML=dimensions[tab]+(atBase()?'<div class="sectors bearings">'+profile().angles.map((a,i)=>
        '<button data-ray="'+i+'" aria-pressed="'+(sectionRay===i)+'">'+(tab===3?a+'°':'脚 '+(i+1))+'</button>').join("")+'</div>':"");
  }else if(mode==="bridge"){
    if(!tab){
      node.innerHTML='<div class="sectors">'+bridges.map((e,i)=>
        '<button data-edge="'+(i+1)+'"><b>'+(i+1)+'</b>'+segmentTitle(e)+'</button>').join("")+'</div>'+
        note("从灯面看，向右为 0°，逆时针计角。青绿色为绝缘导热胶泥，不能形成整圈。");
    }else{
      const e=bridges[tab-1];
      node.innerHTML=row("覆盖角度",segmentTitle(e),"#28b7a4")+row("沿板边弧长",mm(e.arc)+" mm")+
        row("板边至壳壁",mm(e.gap)+" mm")+row("板背搭宽 × 厚",mm(e.lap)+" × "+mm(e.heel)+" mm")+
        note("标注为装好后的名义轮廓，实际填充量、绝缘和接触效果要用实物核实。");
    }
  }else if(tab===4){
    node.innerHTML='<div class="pair">'+leadIds.map(n=>'<button data-pin="'+n+'" aria-pressed="false"><i class="chip" style="background:'+col(leadName(n))+'"></i>J'+n+'</button>').join("")+
      '</div><p id="wireNote" class="note" aria-live="polite">'+wireHint+'</p>';
  }else if(tab===1){
    node.innerHTML=row("胶片长 × 宽",cell.length+" × "+cell.width+" mm",col("cell_bond"))+
      row("单层厚度",mm(cell.tape)+" mm")+row("树脂底厚",mm(base.thickness)+" mm",col("rear"))+
      note("胶片中心 X "+mm(cell.sectionX)+"，Y "+mm(cell.sheetY)+" mm。实装前核对绝缘与粘接条件。");
  }else if(tab===3){
    node.innerHTML=row("初始空气层",mm(cell.air)+" mm","#d7efee")+row("暂估单侧增厚",mm(cell.allowance)+" mm","#f2ba66")+
      row("增厚后余量",mm(cell.air-cell.allowance)+" mm")+
      note("实测最小仓高应至少 "+mm(cell.minChamber)+" mm，扣除增厚后仍需保留 "+mm(cell.residual)+" mm。电芯厚度增量需供应商确认。");
  }else{
    node.innerHTML=row("仓底至板底",mm(cell.chamber)+" mm")+row("电池包络",cell.size.join(" × ")+" mm",col("battery"))+
      row("导热胶 / 上膜",mm(cell.tape)+" / "+mm(cell.film)+" mm",col("insulator"))+
      row("初始空气层",mm(cell.air)+" mm","#d7efee")+(tab===0?thermalCaution():"");
  }
  if(mode==="battery"&&tab!==4)node.insertAdjacentHTML("beforeend",'<button class="baseJump" data-base>查看封闭底座与脚垫 →</button>');
}

// A section dimension lies in the very same plane as the mesh intersection.
// Its endpoints remain tied to the nominal model. The dotted extension is
// only a provisional allowance; the battery mesh always retains its thickness.
function inspectionNotes(art,markup,label,guide,tiny){
  const ink="#0b5c5b";
  function text(x,y,s){
    art.push('<text class="dim" x="'+x+'" y="'+y+'" text-anchor="middle">'+s+'</text>');
  }
  function line([x,y],[u,v],dashed=false,colour=ink){
    const path='M'+x+' '+y+' L'+u+' '+v;
    art.push('<path d="'+path+'" stroke="#fff" fill="none" stroke-width="3.7"/>'+
      '<path d="'+path+'" fill="none" stroke="'+colour+'" stroke-width="1.6"'+(dashed?' stroke-dasharray="5 4"':'')+'/>');
  }
  function dimension(p,q,s,dx=0,dy=-10){
    const a=project(p),b=project(q);
    const l=Math.hypot(a[0]-b[0],a[1]-b[1]);
    if(l<2||a[0]<5||b[0]>sw-5||a[1]>sh-42||b[1]<40)return;
    const x=(b[0]-a[0])/l,y=(b[1]-a[1])/l;
    line(a,b);
    for(const c of [a,b])line([c[0]-y*5,c[1]+x*5],[c[0]+y*5,c[1]-x*5]);
    text((a[0]+b[0])/2+dx,(a[1]+b[1])/2+dy,s);
  }
  if(mode==="base"){
    if(atBase()){
      const angle=cutAngle(),rz=(r,z)=>at(angle,r,z);
      if(tab===3){
        dimension(rz(-5,base.bottom),rz(-5,base.inside),mm(base.thickness),tiny?21:30,6);
        label(rz(7,base.bottom+1.1),"连续树脂底板",.93,1.33);
        label(rz(-10,cell.top-3.1),"电池包",-1,-1.38);
        if(!tiny)label(rz(11,-.8),"主板",1,-1.16);
      }else{
        const R=Math.hypot(...base.centers[sectionRay]);
        line(project(rz(R-12,base.table)),project(rz(R+12,base.table)),true,"#154862");
        dimension(rz(R-4.96,base.table),rz(R-4.96,base.bottom),mm(base.stand),-24,4);
        dimension(rz(R+1,base.table),rz(R+1,base.table+base.foot),mm(base.foot),27,4);
        label(rz(R-2.2,base.table+.47),"脚垫",-.72,1.55);
        label(rz(R+3.4,base.table),"桌面",.69,1.43);
        if(!tiny)label(rz(R-1,base.bottom+2.1),"底座",1,-1.01);
      }
    }else if(tab===0){
      label([-6,4,base.bottom],"树脂底板",.94,-1.26);
      label([...base.centers[0],base.table],"低脚垫",-1,-.92);
      label([...holes[2],base.bottom-base.film],"螺母防掉贴",-1,1.03);
    }else if(tab===1){
      label([0,0,cell.floor],"电池粘接面",.95,-1.15);
      label([...holes[2],-1.6],"主板安装孔",-1,.91);
    }else{
      label(sumAt([...base.centers[1],base.table],"pads"),"Ø"+base.footD+" 低脚垫",1,-1.19);
      label(sumAt([...holes[3],base.bottom-base.film],"tape"),"螺母防掉贴",-1,1.0);
    }
    return;
  }
  if(mode==="bond"&&route==="B"){
    label(sumAt([-11,3,cell.top],"pack"),"无引线假包",-1,-1.02);
    if(spread>.50)label([7,-7,cell.floor],"仓底",1,1.15);
    return;
  }
  if(mode==="battery"&&tab===1||mode==="bond"){
    const y=cell.sheetY,x=cell.sectionX,h=mode==="bond"?cell.floor:cell.floor+cell.tape;
    dimension([x-cell.length/2,y+3,h],[x+cell.length/2,y+3,h],cell.length+" mm");
    dimension([x-7,y-cell.width/2,h],[x-7,y+cell.width/2,h],cell.width+" mm",34,4);
    return;
  }
  if(atCell()){
    const yz=(y,z)=>[cell.sectionX,y,z];
    const y=tab===2?cell.center[1]:cell.sheetY;
    if(tab===2){
      dimension(yz(y,cell.floor),yz(y,cell.underside),mm(cell.chamber)+" mm",39,4);
      label(yz(y-10,cell.top+cell.air/2),mm(cell.air)+" 空气层",-.72,-1.6);
      label(yz(y+10,cell.top-cell.film/2),mm(cell.film)+" 上膜",.72,-1.6);
      label(yz(cell.sheetY-8,cell.floor+cell.tape/2),mm(cell.tape)+" 导热胶",-.75,1.45);
      if(!tiny)label(yz(y+10,cell.top-3.2),"电池包",1,1.7);
    }else{
      const limitZ=cell.top+cell.allowance;
      const p=project(yz(y-24,limitZ)),q=project(yz(y+24,limitZ));
      const start=project(yz(y-24,cell.top));
      art.push('<rect x="'+p[0]+'" y="'+p[1]+'" width="'+(q[0]-p[0])+'" height="'+(start[1]-p[1])+'" fill="#e69635" opacity=".31"/>');
      line(p,q,true,"#9f510d");
      dimension(yz(y-1.5,cell.top),yz(y-1.5,cell.underside),mm(cell.air),30,4);
      dimension(yz(y+.9,cell.top),yz(y+.9,limitZ),mm(cell.allowance),31,8);
      dimension(yz(y+.9,limitZ),yz(y+.9,cell.underside),mm(cell.air-cell.allowance),35,-3);
      label(yz(y-1,cell.underside+.33),"主板",-1,-.95);
      label(yz(y-.75,cell.top-cell.film*.5),"上膜 "+mm(cell.film),-.8,1.36);
      label(yz(y+1.1,cell.top-.72),"电池包",1,1.36);
    }
    return;
  }
  if(mode==="bridge"){
    if(atEdge()){
      const e=bridges[tab-1],a=e.angle,r=e.radius,z=e.underside;
      const rz=(x,h)=>at(a,x,h);
      dimension(rz(r,.19),rz(e.wall,.19),mm(e.gap)+" mm");
      dimension(rz(r-e.lap,e.bottom-.28),rz(r,e.bottom-.28),mm(e.lap),0,21);
      dimension(rz(r-e.lap-.3,e.bottom),rz(r-e.lap-.3,z),mm(e.heel),-26,4);
      label(rz(r+.47,z+.4),"绝缘导热件",.95,1.5);
      label(rz(r-1.6,z+.9),"主板",-.8,-.88);
      if(!tiny)label(rz(e.wall+.62,-.86),"底座",1,-.8);
    }else if(zoom<1.35){
      for(const [i,e] of bridges.entries()){
        const [x,y]=project(at(e.angle,(e.radius+e.wall)/2,e.top));
        const shift=tiny?38:64;
        const X=x-shift*Math.cos(e.angle*D),Y=y+shift*Math.sin(e.angle*D);
        guide(x,y,X,Y,ink);
        markup.push('<button type="button" data-edge="'+(i+1)+'" style="left:'+X+'px;top:'+Y+'px" aria-label="查看导热件第 '+(i+1)+' 段剖面">'+(i+1)+'</button>');
      }
    }
    return;
  }
  if(mode==="battery"&&tab===4||mode==="bundle"){
    const pins=pinFocus?[pinFocus]:[13,2];
    pins.forEach((n,i)=>{
      const p=sumAt(pinEnd(n),"leads");
      label(p,"J"+n,n===13||n===14?-1:1,i%2?1.8:-1.65);
    });
    return;
  }
  if(mode==="battery"||mode==="pack"){
    const [x,y]=cell.center;
    label([x-10,y+4,cell.top],"上绝缘膜",-.99,-1.1);
    const probes=[["ntc_10k","10 kΩ"],["ntc_100k","100 kΩ"]].map(([name,s])=>[centreOf(name),s]);
    probes.sort((a,b)=>project(a[0])[0]-project(b[0])[0]);
    probes.forEach(([p,s],i)=>label(p,s+(tiny?"":" 探头"),i?1.11:-1.15,1.12));
  }
}
function jumpEdge(i){
  select("bridge",i);
  if(innerWidth<=860)stage.scrollIntoView({block:"nearest"});
}
