/* Optional browser verification and overview rendering. Installed Chrome, local files only. */
const { chromium } = require("playwright");
const { resolve, join } = require("node:path");
const { pathToFileURL } = require("node:url");
const { mkdirSync } = require("node:fs");
const assert = require("node:assert/strict");

async function offline(path, fn) {
  const browser = await chromium.launch({
    channel: "chrome", headless: true,
    args: ["--disk-cache-size=8388608","--media-cache-size=4194304","--disable-background-networking", "--disable-extensions", "--no-first-run",
      "--disable-default-apps", "--disable-sync", "--disable-component-update", "--host-resolver-rules=MAP * ~NOTFOUND"]
  });
  try {
    const page = await browser.newPage({viewport:{width:1400,height:950},hasTouch:true,offline:true});
    const bad = [];
    page.on("pageerror", err=>console.error(err));
    await page.route(/https?:\/\//, route => { bad.push(route.request().url()); return route.abort(); });
    page.on("pageerror", err => bad.push(err.message));
    page.on("console", msg => { if(msg.type()==="error") bad.push(msg.text()); });
    await page.goto(pathToFileURL(resolve(path)).href);
    await page.waitForSelector("#load[hidden]", {state:"attached",timeout:18000});
    await fn(page);
    assert.deepEqual(bad, []);
  } finally { await browser.close(); }
}
module.exports = offline;

async function exercise(page,group) {
  const out = process.argv[3];
  if(out) mkdirSync(out,{recursive:true});
  const tick = () => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true)))));
  const capture = async key => {
    await tick();
    if(out) await page.screenshot({path:join(out,key+".png")});
  };
  const state = () => page.evaluate(() => ({
    active: mode, sub:tab, parts:shapes.filter(renderable).map(s=>s.name),
    paths:$("cutArtwork").childElementCount, height:distance("lid"), arm:deflection(liftHeight()),
    gauge:$("gauge").value, nut:distance("nuts"), gap:mainGap,
    dx:document.documentElement.scrollWidth-innerWidth
  }));
  const select = async (mode,tab=0) => {await page.evaluate(([m,i])=>select(m,i),[mode,tab]); await tick();};
  const slide = async n => {await page.evaluate(x=>setSpread(x,false),n);await tick();};
  const gl = await page.evaluate(()=>!!view.getContext("webgl2"));
  const pose=()=>page.evaluate(()=>({eye,zoom,px,py,aligned}));
  if(group==="desktop"){
  await capture("initial");
  const version=await page.evaluate(()=>[archive.version,archive.pcbVersion,document.title,$("guided").innerText]);
  assert.deepEqual(version.slice(0,2),["0.6.10","0.6.10"]);
  assert.deepEqual(await page.evaluate(()=>[archive.variant,mode,archive.parts.length]),["closed","shell",47]);
  assert(version[2].includes(version[0])&&version[3].includes("拆解"));
  const keyed=async key=>{await page.locator("#view").press(key);await tick()};
  const before=await pose();
  await keyed("ArrowRight");
  assert.notDeepEqual((await pose()).eye,before.eye);
  await keyed("=");
  assert.equal((await pose()).zoom,1.25);
  await keyed("r");
  assert.deepEqual(await pose(),before);
  await page.mouse.move(265,380);await page.mouse.down();await page.mouse.move(364,340,{steps:4});await page.mouse.up();
  assert.notDeepEqual((await pose()).eye,before.eye);
  await page.click("#reset");
  assert.deepEqual(await pose(),before);
  await page.click("#ghost");await tick();
  assert(await page.locator("#through").isVisible());
  assert(await page.evaluate(()=>$("through").getContext("2d").getImageData(0,0,view.width,view.height).data.some(v=>v>0)));
  await page.click("#xray");await tick();
  assert(!await page.locator("#through").isVisible());
  await page.click("#xray");
  await page.click('[data-mode="base"]');await tick();
  await capture("base-0");
  for(let i=1;i<=4;i++){
    await page.locator("#sub button").nth(i).click();await tick();
    if(i>2){
      for(let ray=0;ray<4;ray++){
        await page.click('[data-ray="'+ray+'"]');await tick();
        assert.equal((await state()).paths,i===3?5:3);
        assert.equal(await page.evaluate(()=>cutIndex()),ray);
        if(i===3)assert.equal(await page.evaluate(()=>cutAngle()),45*ray);
        if(i===4)assert(await page.evaluate(()=>Math.abs(cutAngle()-(360+Math.atan2(...base.centers[sectionRay].slice().reverse())/D)%360)<1e-5));
      }
    }
    await capture("base-"+i);
  }
  await page.click('[data-mode="battery"]');await tick();
  await page.click("#fitCheck summary");
  assert.equal(await page.locator("#balance").innerText(),"0.25 mm");
  await page.fill("#measure-chamber","6.89");await tick();
  assert.match(await page.locator("#balance").innerText(),/仓高不足/);
  await page.fill("#measure-chamber","6.90");await tick();
  assert.equal(await page.locator("#balance").innerText(),"0.15 mm");
  assert(!await page.evaluate(()=>$("fitCheck").classList.contains("warn")));
  await page.fill("#measure-tape","0.26");await tick();
  assert(await page.evaluate(()=>$("fitCheck").classList.contains("warn")));
  await page.fill("#measure-height","5.79");await tick();
  assert.match(await page.locator("#balance").innerText(),/包厚/);
  await page.fill("#measure-height","");await tick();
  assert.match(await page.locator("#balance").innerText(),/检查/);
  await page.click("#nominal");
  assert.equal(await page.locator("#balance").innerText(),"0.25 mm");
  await page.click("#fitCheck summary");
  for(let i=1;i<5;i++){
    await page.locator("#sub button").nth(i).click();await tick();
    const p=await state();assert.equal(p.sub,i);
    assert.equal(p.paths,[0,0,5,5,0][i]);
    await capture("cell-"+i);
  }
  for(const ref of [2,3,4,5,13,14]){
    await page.click('[data-pin="'+ref+'"]');await tick();
    assert.equal(await page.evaluate(()=>pinFocus),ref);
    assert((await state()).parts.includes("lead_j"+ref));
    assert.match(await page.locator("#notes").textContent(),new RegExp("J"+ref));
    assert.match(await page.locator("#wireNote").innerText(),new RegExp("J"+ref+".*mm"));
  }
  for(let i=1;i<=4;i++){
    await page.click('[data-mode="bridge"]');await tick();
    await page.click('#hotspots [data-edge="'+i+'"]');await tick();
    const p=await state();assert.equal(p.paths,3);assert.equal(p.sub,i);
    assert.deepEqual(p.parts.filter(k=>k.startsWith("edge_")),["edge_"+i]);
    if(i===2)await capture("bridge");
  }
  await page.click("#takeApart");await tick();
  assert.equal((await state()).active,"pry");
  await page.click("#walk");
  await page.click("#xray");
  await page.locator("#sweep").evaluate(el=>{el.value=37;el.dispatchEvent(new Event("input"));});
  assert.equal(await page.locator("#split").isVisible(),true);
  await page.click("#xray");
  for(const type of ["bolt","pad"]) for(let i=0;i<4;i++){
    await page.locator('#sites g[data-kind="'+type+'"]').nth(i).click();
    await tick();
    const {paths,sub,gauge}=await state();
    assert.equal(sub,type==="pad"?3:4);
    assert.equal(paths,type==="pad"?6:9);
    if(i===0) await capture(type);
    if(type==="pad"){
      assert.match(gauge,/1\.65 mm · 17\.5%/);
      await slide(1);
      assert.match((await state()).gauge,/2\.00 mm · 0%/);
    }else{
      assert.match(await page.locator("#desc").innerText(),/伸出螺母 1\.20，至防掉贴余 1\.50/);
    }
  }
  const n=await page.evaluate(()=>steps.length), seen=new Set();
  assert.equal(n,28);
  for(const branch of ["A","B","C"]){
    await page.click("#walk");
    await page.click('[data-route="'+branch+'"]');
    await tick();
    const seq=await page.evaluate(()=>routeSteps(route));
    assert.equal(seq.length,{A:8,B:20,C:23}[branch]);
    assert.equal(await page.locator("#progress button").count(),seq.length);
    for(const i of seq){
      await tick();
      const {active,parts}=await state(), where=branch+" "+active;
      assert.equal(await page.evaluate(()=>step),i,where);
      assert.equal(await page.evaluate(()=>steps[step][0]),active,where);
      assert.equal(await page.locator("#progress button[aria-pressed=true]").count(),1,where);
      seen.add(i);
      if(parts.includes("cradle"))assert(!parts.includes("retainers")&&!parts.includes("foot_1"),where);
      assert.equal(parts.includes("cradle"),["cradle","install","turn","unseat","extract","spacer","guide","fix","withdraw","boarddrop","remove"].includes(active)||branch==="B"&&active==="bond",where);
      assert.equal(parts.includes("packing"),["sheets","bundle","install","turn","unseat","extract","remove"].includes(active),where);
      assert.equal(parts.includes("receiver"),["seat","sheets","bundle","install","turn","unseat","remove"].includes(active),where);
      if(branch==="A"||parts.includes("packing"))assert(!parts.some(m=>["spacers","screws","baffle","upper","front"].includes(m)),where);
      if(branch==="B")assert(!parts.some(m=>m.startsWith("lead_j")||["receiver","packing"].includes(m)),where);
      if(branch==="C")assert(!["unfasten","peel","boardlift","remove"].includes(active),where);
      if(active==="bond"){
        assert.equal(parts.includes("rear"),branch==="B");
        assert(parts.includes("battery")&&parts.includes("cell_bond"),where);
      }
      if(["bundle","install","remove"].includes(active)){
        assert(parts.includes("battery")&&parts.includes("lead_j14")&&parts.includes("pcb")&&parts.includes("cell_bond"),where);
        for(const f of [0,.35,.88,1]){
          await slide(f);
          assert(await page.evaluate(()=>bundle.every(k=>distance(k)===0)),where);
        }
        assert(await page.evaluate(()=>preapplied()),where);
      }
      if(["install","remove"].includes(active)){
        assert(await page.evaluate(()=>distance("receiver")===0&&distance("packing")===0));
        assert(await page.evaluate(()=>distance("back")===-27&&distance("nuts")===distance("back")&&eye[2]<0));
        assert(await page.evaluate(()=>distance("cradle")===distance("back")));
        await capture(active);
      }
      if(["boarddrop","boardlift"].includes(active)){
        assert.equal(branch,"B");assert(parts.includes("pcb")&&parts.includes("battery"));
        assert(!parts.some(m=>["spacers","screws","baffle"].includes(m)));
        await slide(1);
        assert(await page.evaluate(()=>distance("back")===0&&distance("pack")===0&&distance("board")===25&&eye[2]>0));
        if(active==="boardlift")assert(await page.evaluate(()=>{
          const cuts=[...drawItems()].filter(([m])=>isEdge(m));
          return cuts.length===8&&cuts.filter(([,z])=>z===0).length===4&&cuts.filter(([,z])=>z===25).length===4;
        }));
        else assert(await page.evaluate(()=>preapplied()));
        await capture(active);
      }
      if(active==="turn"){
        assert.equal(branch,"C");
        for(const t of [0,.5,1]){
          await slide(t);
          assert(await page.evaluate(()=>Math.abs(dot(eye,eye)-1)<1e-7&&Math.abs(dot(eye,right))+Math.abs(dot(up,right))+Math.abs(dot(eye,up))<1e-7));
          if(t!==.5)assert.equal(await page.evaluate(()=>eye[2]<0),t===0);
          assert(await page.evaluate(()=>distance("board")===distance("back")&&distance("receiver")===distance("board")));
        }
      }
      if(["seat","sheets","bundle","turn","extract"].includes(active))await capture(active);
      if(active==="fix"){
        assert(Math.abs((await state()).nut+.7)<1e-5);
        await slide(0);
        assert(Math.abs((await state()).nut)<1e-5);
        await slide(.76);
      }
      if(active==="tape")assert(parts.includes("retainers")&&!parts.includes("cradle"));
      if(["cradle","withdraw","cushion","fix"].includes(active))await capture(active);
      if(active==="pry"){
        assert.equal(parts.filter(x=>x==="lift").length,3);
        await slide(1);
        assert.equal((await state()).height,.32);
        await capture("lift");
        await page.locator("#sub button").last().click();
        await capture("wedges");
      }
      await page.click("#next");
    }
    assert.equal((await state()).active,"shell");
  }
  assert.equal(seen.size,n);
  for(const mode of ["screw","face","reverse","shell","explode","ties","mic","rt","usb","button","clip1","clip2","clip3"]){
    await page.click('[data-mode="'+mode+'"]');
    const count=await page.locator("#sub button").count();
    if(mode.startsWith("clip")){
      assert.equal((await state()).arm,.23);
      await slide(.4);assert.equal((await state()).arm,.40);
      await slide(1);assert.equal((await state()).arm,0);
    }
    if(["face","reverse","explode","screw","button","clip1"].includes(mode))await capture(mode);
    for(let i=1;i<count;i++){
      await page.locator("#sub button").nth(i).click();await tick();
      assert.equal((await state()).sub,i);
      if(mode==="button"){
        assert.equal((await state()).gauge,"余隙 0.10 mm");
        assert.equal((await state()).paths,4);await capture("press");
        await slide(1);assert.equal((await state()).gauge,"余隙 0.00 mm");
      }
      if(mode==="clip1"&&i===4){assert.equal((await state()).paths,1);await capture("root")}
    }
  }
  console.log("PASS: desktop rotation and transparent overlay, "+n+" distinct operations, trials A8/B20/C23, 22 section sites plus clips, six leads, inverted loading and withdrawal, fit calculation, dry-fit receiver, solid base and low feet, wedge travel, WebGL2="+gl);
  }
  if(group==="mobile"){
  for(const width of [1280,980,861,860,630,425,375,320]){
    await page.setViewportSize({width,height:810});
    for(const [k,i] of [["battery",0],["battery",3],["battery",4],["base",0],["base",3],["bridge",0],["bridge",2],["base",2],["base",4],["fit",0],["screw",3],["screw",4],["pry",3],["clip1",4],["button",1]]){
      await select(k,i);
      assert.equal((await state()).dx,0,k+" @ "+width);
      const overlaps=await page.evaluate(()=>{
        const box=k=>document.querySelector(k).getBoundingClientRect();
        const overlaps=(a,b)=>a.right>b.left&&a.bottom>b.top&&a.left<b.right&&a.top<b.bottom;
        return overlaps(box("h1"),box("#guided"))||overlaps(box("#views"),box("#guided"))||
          overlaps(box("#scale"),box("#tools"))||overlaps(box("#caption"),box("#switches"));
      });
      assert.equal(overlaps,false,"Control overlap on "+k+" @ "+width);
      if(width===375)await capture(k+i+"-mobile");
    }
  }
  // Exercise the actual phone gesture handlers via Chromium's touch input.
  await page.setViewportSize({width:375,height:812});
  await page.locator('[data-mode="bridge"]').tap();await tick();
  await page.locator('#hotspots [data-edge="3"]').tap();await tick();
  assert.equal((await state()).sub,3);
  await page.locator('[data-mode="face"]').tap();await tick();
  const face=await pose();
  assert(Math.abs(face.eye[2]-1)<1e-6);
  const session=await page.context().newCDPSession(page);
  const gesture=async (type,...xs)=>session.send("Input.dispatchTouchEvent",{
    type,touchPoints:xs.map((x,id)=>({x,y:270,id}))
  });
  await gesture("touchStart",115);await gesture("touchMove",169);await gesture("touchEnd");await tick();
  assert.notDeepEqual((await pose()).eye,face.eye);
  await gesture("touchStart",142,213);await gesture("touchMove",113,239);await gesture("touchEnd");await tick();
  assert((await pose()).zoom>1.35);
  await session.detach();
  await page.locator("#reset").tap();await tick();
  assert.deepEqual(await pose(),face);
  for(const k of ["A","B","C"]){
    await page.setViewportSize({width:320,height:810});
    await page.evaluate(k=>location.hash="assembly-"+k.toLowerCase(),k);
    await page.waitForFunction(k=>route===k&&step===0,k,{timeout:4000});
    assert.equal((await state()).dx,0);
    await page.locator("#progress button").last().tap();await tick();
    assert.equal((await state()).active, {A:"remove",B:"boardlift",C:"release"}[k]);
    assert.equal((await state()).dx,0);
  }
  const stepKeys = await page.evaluate(()=>steps.map(([key])=>key));
  for(const [i,key] of stepKeys.entries()){
    for(const anchor of key==="bond"?["step-bond"]:[key,"step-"+key]){
      await page.evaluate(k=>location.hash=k,anchor);
      await page.waitForFunction(([k,j])=>mode===k&&step===j,[key,i],{timeout:4000});
      await tick();
    }
  }
  // Inspect both sides and confirm that the USB remains below the board centre.
  for(const [key,active,tab] of [["reverse","reverse",0],["face","face",0],["shell","shell",0],["explode","explode",0],["screw","screw",4],["pad","screw",3],["button","button",0],["root","clip1",4],["assembly","nuts",0],["disassembly","pry",0],["receiver","seat",0],["remove","remove",0],["cell","battery",0],["battery","battery",0],["bond","battery",1],["wires","battery",4],["clearance","battery",3],["section","battery",2],["bridge","bridge",0],["edge4","bridge",4],["base","base",0],["inside","base",1],["feet","base",2],["floor","base",3],["foot","base",4],["unknown","shell",0]]){
    await page.evaluate(k=>location.hash=k,key);
    await page.waitForFunction(([a,t])=>mode===a&&tab===t,[active,tab]);
    await tick();
    if(key==="face"||key==="reverse"){
      const [x,y]=await page.evaluate(()=>[project([10,0,0])[0]-cx,project([0,-36,0])[1]-cy]);
      assert(y>0 && (key==="face"?x>0:x<0));
    }
  }
  console.log("PASS: hash links, touch/pinch, USB orientation, 8 viewport widths");
  }
  if(group==="fallback"){
  await page.addInitScript(disableInflate=>{
    if(disableInflate)Object.defineProperty(window,"DecompressionStream",{value:undefined});
    const context=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...args){
      return type==="webgl2"?null:context.call(this,type,...args);
    };
  },await page.evaluate(()=>!archive.compressed));
  await page.reload();
  await page.waitForSelector("#load[hidden]",{state:"attached"});
  await select("screw",3);await capture("fallback");
  assert.equal((await state()).paths,6);
  assert(await page.evaluate(()=>view.getContext("2d").getImageData(0,0,view.width,view.height).data.some(v=>v>0)));
  for(const [m,i,p] of [["battery",3,5],["base",3,5],["bridge",3,3],["base",4,3]]){
    await select(m,i);assert.equal((await state()).paths,p);
  }
  await page.evaluate(()=>walkthrough(steps.findIndex(([n])=>n==="turn")));
  await slide(1);
  assert(await page.evaluate(()=>eye[2]>0&&shapes.filter(renderable).some(m=>m.name==="packing")));
  await select("shell");await page.click("#ghost");await tick();
  assert(await page.locator("#through").isVisible());
  assert(await page.evaluate(()=>!performance.getEntriesByType("resource").some(e=>/^https?:/.test(e.name))));
  console.log("PASS: fallback independent of WebGL2 and optional decompressor");
  }
}
async function runChecks(){
  const modes=["desktop","mobile","fallback"];
  const groups=process.env.LR_PREVIEW_GROUP?[process.env.LR_PREVIEW_GROUP]:modes;
  for(const group of groups){
    assert(modes.includes(group));
    await offline(process.argv[2], page=>exercise(page,group));
  }
}
if(require.main === module)runChecks().catch(e=>{console.error(e);process.exitCode=1;});
