/* Optional browser verification and overview rendering. Installed Chrome, local files only. */
const { chromium } = require("playwright");
const { resolve, join } = require("node:path");
const { pathToFileURL } = require("node:url");
const { mkdirSync } = require("node:fs");
const assert = require("node:assert/strict");

async function offline(path, fn) {
  const browser = await chromium.launch({
    channel: "chrome", headless: true,
    args: ["--disable-background-networking", "--disable-extensions", "--no-first-run"]
  });
  try {
    const page = await browser.newPage({viewport:{width:1400,height:950},offline:true});
    const bad = [];
    await page.route(/https?:\/\//, route => { bad.push(route.request().url()); return route.abort(); });
    page.on("pageerror", err => bad.push(err.message));
    page.on("console", msg => { if(msg.type()==="error") bad.push(msg.text()); });
    const load = async () => {
      await page.goto(pathToFileURL(resolve(path)).href);
      await page.waitForSelector("#load[hidden]", {state:"attached"});
    };
    await load();
    await fn(page,load);
    assert.deepEqual(bad, []);
  } finally { await browser.close(); }
}
module.exports = offline;

async function exercise(page, reload) {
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
  await capture("initial");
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
      assert.match(gauge,/0.84 mm · 16%/);
      await slide(1);
      assert.match((await state()).gauge,/1.00 mm · 0%/);
    }else{
      assert.match(await page.locator("#desc").innerText(),/伸出螺母 1\.20，至防掉贴余 1\.30/);
    }
  }
  await page.click("#walk");
  const n=await page.locator("#progress button").count();
  for(let i=0;i<n;i++){
    await tick();
    const {active,parts}=await state();
    if(parts.includes("cradle")) assert(!parts.includes("retainers")&&!parts.includes("foot_1"));
    if(active==="fix"||active==="withdraw")assert(parts.includes("cradle"));
    if(active==="fix"){
      assert(Math.abs((await state()).nut+.4)<1e-5);
      await slide(0);
      assert(Math.abs((await state()).nut)<1e-5);
      await slide(.76);
    }
    if(active==="tape")assert(parts.includes("retainers")&&!parts.includes("cradle"));
    if(["cradle","withdraw","cushion","fix"].includes(active)) await capture(active);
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
  for(const mode of ["screw","face","reverse","shell","explode","ties","mic","vent","rt","usb","clip1","clip2","clip3"]){
    await page.click('[data-mode="'+mode+'"]');
    const count=await page.locator("#sub button").count();
    if(mode.startsWith("clip")){
      await slide(.4);assert.equal((await state()).arm,.43);
      await slide(1);assert.equal((await state()).arm,0);
    }
    if(["face","reverse","explode","screw"].includes(mode))await capture(mode);
    for(let i=1;i<count;i++){
      await page.locator("#sub button").nth(i).click();await tick();
      assert.equal((await state()).sub,i);
    }
  }
  for(const width of [1280,980,861,860,630,425,375,320]){
    await page.setViewportSize({width,height:810});
    for(const [k,i] of [["fit",0],["screw",3],["screw",4],["pry",3]]){
      await select(k,i);
      assert.equal((await state()).dx,0,k+" @ "+width);
      if(width===375)await capture(k+i+"-mobile");
    }
  }
  await page.addInitScript(()=>{
    const context=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...args){
      return type==="webgl2"?null:context.call(this,type,...args);
    };
  });
  await reload();
  await select("screw",3);await capture("fallback");
  assert.equal((await state()).paths,6);
  assert(await page.evaluate(()=>view.getContext("2d").getImageData(0,0,view.width,view.height).data.some(v=>v>0)));
  console.log("PASS: offline browser, WebGL2="+gl+", canvas fallback, "+n+" steps, 8 cuts, clips, wedge travel, 8 viewport widths");
}

if(require.main === module)offline(process.argv[2],exercise).catch(e=>{console.error(e);process.exitCode=1;});
