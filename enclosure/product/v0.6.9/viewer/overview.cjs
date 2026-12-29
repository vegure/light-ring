/* Render the same meshes and the same radial profiles as the offline viewer.
 * node viewer/overview.cjs preview/assembly.html preview/overview.png
 */
const { writeFileSync } = require("node:fs");
const offline = require("./check_ui.cjs");

function compose() {
  const page = document.createElement("canvas");
  page.width=1920; page.height=1080;
  const g=page.getContext("2d");
  const white="#f6fbff", dim="#bdd0db", green="#6ee5d0", gold="#ffca82", blue="#86c7ff";
  function type(text,x,y,size,ink=white,weight=500,align="left",outline=false) {
    g.font=weight+" "+size+'px "PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif';
    g.textBaseline="middle"; g.textAlign=align;
    if(outline){
      g.save();g.lineJoin="round";g.lineWidth=5;g.strokeStyle="#102b3cee";g.strokeText(text,x,y);g.restore();
    }
    g.fillStyle=ink; g.fillText(text,x,y);
  }
  function rule(x,y,X,Y,ink="#3c576b",width=1.5) {
    g.strokeStyle=ink; g.lineWidth=width;
    g.beginPath(); g.moveTo(x,y); g.lineTo(X,Y); g.stroke();
  }
  function arrow([x,y],X,Y,text,ink=white,size=23) {
    const sign=X>x?1:-1;
    const elbow=X-sign*Math.min(44,Math.abs(X-x)*.32);
    g.beginPath(); g.moveTo(x,y); g.lineTo(elbow,Y); g.lineTo(X,Y);
    g.strokeStyle="#102232"; g.lineWidth=4.8; g.stroke();
    g.strokeStyle=ink; g.lineWidth=2; g.stroke();
    g.fillStyle=ink; g.beginPath(); g.arc(x,y,5,0,Math.PI*2); g.fill();
    g.lineWidth=2; g.strokeStyle="#102232"; g.stroke();
    type(text,X+sign*10,Y,size,ink,600,sign===1?"left":"right",true);
  }
  function plate(x,y,w,h,ink,r=18) {
    g.beginPath(); g.roundRect(x,y,w,h,r); g.fillStyle=ink; g.fill();
  }
  const bg=g.createRadialGradient(519,407,12,510,516,903);
  bg.addColorStop(0,"#315565");bg.addColorStop(.72,"#102b3c");bg.addColorStop(1,"#0a1d2d");
  g.fillStyle=bg;g.fillRect(0,0,page.width,page.height);
  type("Light Ring",56,73,54,white,700);
  rule(346,52,346,95,"#678394",2);
  type("封闭树脂底座与电池仓",376,75,40,white,600);
  type("结构 v"+archive.version+"    /    主板 v"+archive.pcbVersion,1861,74,25,dim,500,"right");
  rule(56,132,1861,132);

  // Same installed surfaces as the outer-shell inspection.
  select("base");
  basis(251,-43,true);
  center=[0,0,-2.45];sw=1080;sh=866;cx=545;cy=420;scale=10.72;
  draw(false);
  const y0=133;
  g.save();g.translate(cx,909);g.scale(1,.18);
  const shade=g.createRadialGradient(0,0,115,0,0,481);
  shade.addColorStop(0,"#02101c");shade.addColorStop(1,"#02101c00");
  g.fillStyle=shade;g.fillRect(-485,-485,970,970);g.restore();
  g.imageSmoothingQuality="high";g.drawImage(view,0,y0,sw,sh);
  const point=(v,group)=>{const [x,y]=project(sumAt(v,group));return [x,y+y0]};
  arrow(point([-5,3,base.bottom],"back"),845,277,"连续树脂底板",gold,25);
  arrow(point([...holes[3],base.bottom-base.film],"tape"),203,706,"螺母防掉贴",green,24);
  arrow(point([28,16,base.table],"pads"),168,262,"低脚垫",blue,24);
  arrow(point(at(257,41.98,-5.1),"back"),834,859,"SLA 底壳",white,24);

  // True section profiles with a constant scale in both in-plane axes.
  const rx=1088,rw=774;
  function panel(tag,title,value,y,h){
    plate(rx,y,rw,h,"#142f42");
    type(tag,rx+28,y+38,23,green,600);type(title,rx+80,y+37,28,white,600);
    type(value,rx+rw-26,y+39,21,dim,500,"right");rule(rx+26,y+73,rx+rw-26,y+73);
  }
  function profileArt(kind,index,names,map,clip) {
    const profiles=archive.planes[kind].profiles;
    g.save();g.beginPath();g.rect(...clip);g.clip();
    for(const key of names){
      g.beginPath();
      for(const loop of profiles[key][index]){
        loop.forEach(([r,z],i)=>{
          const pt=map(r,z);
          if(i)g.lineTo(...pt);else g.moveTo(...pt);
        });
        g.closePath();
      }
      g.fillStyle=sectionColors[key];g.fill("evenodd");
      g.strokeStyle="#10283a";g.lineWidth=.8;g.stroke();
    }
    g.restore();
  }
  panel("01","低脚垫与桌隙","四处同高 · 标称尺寸",160,423);
  const R=Math.hypot(...base.centers[0]);
  const cut=(r,z)=>[1295+(r-R)*30,419-(z-base.bottom)*30];
  profileArt("foot",0,["rear","foot_1"],cut,[1116,255,351,238]);
  type("树脂底座",1295,360,25,white,650,"center",true);
  type("脚垫",1295,418,19,"#123945",600,"center");
  g.save();g.setLineDash([8,6]);rule(1116,434,1467,434,blue,2);g.restore();
  type("桌面",1295,467,21,blue,550,"center");
  const dimension=(x,y,w,ink)=>{
    rule(x,y,x+w,y,ink,2);rule(x,y-6,x,y+6,ink,2);rule(x+w,y-6,x+w,y+6,ink,2);
  };
  dimension(1295-base.footD*15,508,base.footD*30,green);
  type("脚垫直径  "+mm(base.footD)+" mm",1295,545,20,green,550,"center");
  for(const [y,heading,value] of [[281,"中央树脂厚度",mm(base.thickness)],[343,"脚垫自由厚度",mm(base.foot)],
      [405,"浅座嵌入深度",mm(base.recess)],[467,"底壳离桌高度",mm(base.stand)]]){
    type(heading,1490,y,21,dim,500);type(value+" mm",1830,y,23,white,600,"right");rule(1490,y+28,1829,y+28);
  }
  type("防掉贴离桌 "+mm(base.clearance)+" mm",1490,542,21,green,500);
  panel("02","电池仓纵剖面","最小仓高 ≥ "+mm(cell.minChamber)+" mm",606,370);
  const stack=(r,z)=>[1476+(r-cell.center[1])*13,705-z*13];
  profileArt("cell",0,["rear","cell_bond","battery","insulator","pcb"],stack,[1117,695,718,173]);
  type("主板",1476,715,17,white,600,"center");
  type("电池包",1476,771,22,"#18384d",650,"center");
  type("树脂底板",1476,840,19,white,550,"center",true);
  const values=[
    [1234,"绝缘导热胶",mm(cell.tape),green],[1480,"初始空气层",mm(cell.air),blue],
    [1722,"暂估单侧增厚",mm(cell.allowance),gold]
  ];
  for(const [x,label,num,ink] of values){
    type(num+" mm",x,902,28,ink,650,"center");type(label,x,941,20,dim,500,"center");
  }
  rule(1352,886,1352,948);rule(1601,886,1601,948);
  rule(56,1004,1862,1004);
  type("底座外径 84 mm　·　电池通过绝缘导热胶固定在连续树脂底板上。",57,1042,22,dim);
  type("四段板边导热件　·　胶层贴合、实际桌隙和温升均须实测。",1862,1042,22,dim,500,"right");
  return page.toDataURL().split(",")[1];
}
offline(process.argv[2],async page=>{
  const encoded=await page.evaluate(compose);
  writeFileSync(process.argv[3],Buffer.from(encoded,"base64"));
}).catch(e=>{console.error(e);process.exitCode=1;});
