/* Offline acceptance checks. Use the local Chrome build and Node Playwright. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {join,resolve}=require("node:path");
const {mkdirSync,readFileSync}=require("node:fs");
const dest=process.argv[2] && resolve(process.argv[2]);
if(dest)mkdirSync(dest,{recursive:true});
(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-component-update','--disable-extensions','--no-first-run']});
 try{
  const p=await b.newPage({offline:true,acceptDownloads:true,viewport:{width:1440,height:1000}});
  const errors=[];p.on('pageerror',e=>errors.push(e.message));
  p.on('console',m=>{if(m.type()==='error') errors.push(m.text())});
  await p.route(/^https?:/,r=>{errors.push(r.request().url());return r.abort()});
  const go=async file=>{
   await p.goto(pathToFileURL(join(__dirname,file)).href);
   await p.evaluate(()=>document.fonts.ready);
   for(const width of [320,375,414,568,735,768,912,1024,1440]){
    await p.setViewportSize({width,height:width<600?872:1000});
    const size=await p.evaluate(()=>document.documentElement.scrollWidth);
    assert.ok(size<=width+1,file+' overflows '+width+' -> '+size);
    if(dest&&[375,1440].includes(width)) await p.screenshot({path:join(dest,file+width+'.png')});
   }
  };
  await go('measure.html');
  const check=async(id,pat)=>assert.match(await p.locator('#'+id).innerText(),pat,id);
  await check('stats',/1\.20/);await check('stats',/扣除内凹后膜距\s*1\.20/);await check('stats',/起牙可达量\s*2\.40/);await check('choice',/baffle\.stl/);
  await check('ratio0',/16\.0%/);
  await p.locator('#layer').click();await check('ratio2',/20\.0%/);
  await check('stats',/起牙可达量\s*2\.36/);
  await check('stats',/落座余隙\s*0\.44/);
  await check('stats',/扣除内凹后膜距\s*1\.24/);
  await p.locator('#scale summary').click();
  await p.locator('#grams').fill('1.4');await check('force',/13\.729 mN/);
  await p.locator('#grams').fill('1.45');await check('force',/垫待复核/);
  await p.locator('#grams').fill('2.05');await check('force',/管待复核/);
  await p.locator('#grams').fill('-1');await check('force',/非负/);
  await p.locator('#scale summary').click();
  await check('capAdvice',/自由间隙 0\.00 mm。\s*先试\s*标准键帽/);
  await p.locator('#global0R').fill('4.34');await check('capAdvice',/短 0\.10/);
  await p.locator('#global0R').fill('4.45');await check('capAdvice',/短 0\.20/);
  await p.locator('#global0R').fill('4.55');await check('capAdvice',/均不宜/);
  p.once('dialog',a=>a.dismiss());
  await p.locator('#reset').click();
  assert.equal(await p.inputValue('#global0R'),'4.55');
  p.once('dialog',a=>a.accept());
  await p.locator('#reset').click();
  assert.equal(await p.inputValue('#global0R'),'4.34');
  await check('ratio0',/16\.0%/);
  await p.locator('#bolt0B').fill('-0.03');await check('stats',/扣除内凹后膜距\s*1\.23/);
  await p.locator('#bolt0B').fill('0.05');await check('stats',/扣除内凹后膜距\s*1\.15/);
  await p.locator('#bolt0B').fill('0');
  await p.locator('#bolt0L').fill("11");await check('advice',/超出/);
  await p.locator('#bolt0L').fill("13.1");await check('advice',/螺尾过近/);
  await p.locator('#bolt0L').fill('');await check("advice",/补齐/);
  await p.locator('#bolt0L').fill('12');
  await p.locator('#bolt0K').fill('1.8');await check('stats',/0\.74/);await check('ratio0',/16\.0%/);
  await p.locator('#holes button').nth(2).click();await p.locator('#bolt2K').fill('1.5');await check('stats',/1\.04/);
  await check('ratio0',/16\.0%/);
  for(const [value,size] of [['.64','down20'],['.70','down10'],['.94','up10'],['1.04','up20']]){
    for(let i=0;i<4;i++)await p.locator('#pad'+i+'g').fill(value);
    await check('choice',new RegExp('baffle-'+size));
  }
  await p.locator('#pad0g').fill('.64');await check('choice',/没有/);
  await p.locator('#bolt2R0').fill('2.40');await p.locator('#bolt2X0').fill('0.20');await check('advice',/架空/);
  await p.locator('#bolt2X0').fill('0.10');await check('advice',/初筛/);
  for(let i=0;i<4;i++)await p.locator('#pad'+i+'g').fill('.84');
  for(let i=0;i<4;i++)await p.locator('#pad'+i+'m').fill('14.1');
  await p.locator('#global0Q').fill('0');await check('capAdvice',/堵塞/);
  await p.locator('#global0Q').fill('20');await check("capAdvice",/84\.1/);
  await p.locator('#pad3m').fill('42');await check("capAdvice",/反力偏离/);
  await p.locator('#pad0t').fill('1.02');await check("capAdvice",/待测/);
  assert.equal(await p.inputValue('#pad3m'),'');
  const download=p.waitForEvent('download');
  await p.locator('#export').click();
  const data=readFileSync(await (await download).path(),'utf8');
  assert.ok(data.includes('baffle-up20')&&data.includes('已编辑')&&data.includes('示例')&&!data.includes('NaN'));
  if(!process.argv.includes('--measure-only')){
   for(const file of ['index.html','manual.html'])await go(file);
  }
  assert.deepEqual(errors,[]);
  console.log("PASS  9 widths, length and head limits, both pad directions, incompatible corners, loading, example flags, CSV, network isolation.");
 } finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
