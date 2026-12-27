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
  function type(text,x,y,size,ink=white,weight=500,align="left") {
    g.font=weight+" "+size+'px "PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif';
    g.textBaseline="middle"; g.textAlign=align;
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
    type(text,X+sign*10,Y,size,ink,600,sign===1?"left":"right");
  }
  function plate(x,y,w,h,ink,r=18) {
    g.beginPath(); g.roundRect(x,y,w,h,r); g.fillStyle=ink; g.fill();
  }
  const base=g.createRadialGradient(568,516,72,570,483,840);
  base.addColorStop(0,"#29485a"); base.addColorStop(1,"#0c1d2b");
  g.fillStyle=base; g.fillRect(0,0,page.width,page.height);
  type("Light Ring",59,74,54,white,700);
  rule(346,53,346,94,"#648091",2);
  type("下架锁紧与上环支承",375,75,40,white,600);
  type("结构 v0.6.6    /    主板 v0.6.2",1861,74,25,dim,500,"right");
  rule(59,132,1861,132);
  // An orthographic separation of the open upper ring, in the viewer's own renderer.
  select("fit"); basis(251,28);
  center=[0,0,4.6]; sw=1170; sh=863;
  cx=578; cy=451; scale=11.98;
  draw(false);
  const y0=131;
  g.save(); g.translate(cx,856); g.scale(1,.21);
  const shade=g.createRadialGradient(0,0,155,0,0,480);
  shade.addColorStop(0,"#04111eff"); shade.addColorStop(1,"#04111e00");
  g.fillStyle=shade; g.fillRect(-495,-495,990,990); g.restore();
  g.imageSmoothingQuality="high"; g.drawImage(view,0,y0,sw,sh);
  const point=(v,group)=>{const [x,y]=project(sumAt(v,group));return [x,y+y0]};
  arrow(point(at(139,28.5,6),"upper"),188,226,"上环",gold,26);
  arrow(point(at(290,28.5,1.7),"guide"),954,864,"下架",green,26);
  arrow(point([...padPoints[0],padSeat+.35],"cushion"),972,265,"软垫",blue,26);
  // Use the complete housing radial section, cropped near the fastener/pad.
  const rx=1167, rw=695, mid=1477;
  const colors={...sectionColors,front:"#c6d3dd"};
  function panel(kind,tag,title,y,h,scaleMM,z0) {
    const data=archive.planes[kind];
    const r0=Math.hypot(...(kind==="bolt"?holes:padPoints)[0]);
    const atRZ=(dr,z)=>[mid+dr*scaleMM,y+h*.5+28+(z0-z)*scaleMM];
    const left=mid-101, top=y+65, width=202;
    plate(rx,y,rw,h,"#162f42");
    type(tag,rx+28,y+33,23,kind==="bolt"?gold:blue,600);
    type(title,rx+80,y+33,28,white,600);
    const degrees=+data.angles[0].toFixed(2);
    type(degrees+"°  径向剖面",rx+rw-27,y+35,21,dim,500,"right");
    rule(rx+25,y+62,rx+rw-25,y+62);
    g.save(); g.beginPath(); g.rect(left,top,width,h-75);g.clip();
    for(const [k,sets] of Object.entries(data.profiles)) {
      g.beginPath();
      for(const loop of sets[0]){
        loop.forEach(([r,z],i)=>{
          const p=atRZ(r-r0,z);
          if(!i)g.moveTo(...p); else g.lineTo(...p);
        });
        g.closePath();
      }
      g.fillStyle=colors[k]; g.fill("evenodd");
      g.strokeStyle="#10283a"; g.lineWidth=.95;g.stroke();
    }
    g.restore();
    return atRZ;
  }
  const bolt=panel("bolt","01","四颗螺钉锁住下架",161,445,18.0,-2.33);
  arrow(bolt(1.24,lock.ear_top_mm+.74),1601,312,"M2 × 12 黄铜螺钉",gold);
  arrow(bolt(-1.82,seatThickness/2),1352,333,"PA66 垫片 0.50",blue,21);
  arrow(bolt(1.73,-.78),1601,404,"主板",green);
  arrow(bolt(-1.51,nutCenter),1352,491,"黄铜螺母",gold);
  arrow(bolt(0,lock.screw_tip_z_mm),1601,477,"伸出 "+protrusion.toFixed(2),gold);
  arrow(bolt(-1.9,lock.film_face_z_mm-.08),1352,561,"封贴",dim);
  arrow(bolt(.82,lock.film_face_z_mm+filmGap*.5),1601,556,"螺尾至封贴 "+filmGap.toFixed(2),dim);
  const pad=panel("pad","02","四片软垫错开螺钉",630,352,38,padSeat+.42);
  const pct=Math.round(100*(1-lock.foam_compressed_mm/lock.foam_thickness_mm));
  arrow(pad(.82,lock.upper_base_mm+.4),1601,742,"上环垫台",gold);
  arrow(pad(-.95,padSeat+.4),1352,812,"含胶软垫",blue);
  arrow(pad(.92,padSeat-.35),1601,913,"下架平座",green);
  type("合盖 "+lock.foam_compressed_mm.toFixed(2),1609,825,23,blue,600);
  type("名义压缩 "+pct+"%",1609,859,21,dim);
  rule(59,1004,1861,1004);
  type("普通通风版   ·   移开上盖与导音管，沿轴向提起上环。配色用于区分零件。",59,1042,23,dim);
  type("右图为合盖名义尺寸    /    单位 mm",1861,1042,22,dim,500,"right");
  return page.toDataURL().split(",")[1];
}
offline(process.argv[2],async page=>{
  const encoded=await page.evaluate(compose);
  writeFileSync(process.argv[3],Buffer.from(encoded,"base64"));
}).catch(e=>{console.error(e);process.exitCode=1;});
