const assert = require('node:assert/strict')
const {chromium} = require('playwright')
const {resolve, join} = require('node:path')
const {pathToFileURL} = require('node:url')
const fs = require('node:fs')
const folder = process.argv[2] || __dirname
const shots = process.argv[3]
const partial = process.argv.includes('--partial')
;(async()=>{
  const browser = await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-gpu']})
  try {
    const errors=[]
    const ctx=await browser.newContext({offline:true,hasTouch:true})
    const page=await ctx.newPage()
    page.setDefaultTimeout(85000)
    page.on('pageerror',err=>errors.push(err.message))
    page.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))errors.push(r.url())})
    await page.goto(pathToFileURL(resolve(folder,'index.html')).href)
    await page.waitForSelector('#product')
    const widths=[1440,1280,1024,880,768,716,715,540,400,390,360,320]
    for(const width of widths) {
      await page.setViewportSize({width,height:width<800?840:980})
      for(const k of [2,1,0]) {
        await page.locator('button[data-i="'+k+'"]').tap()
        await page.evaluate(()=>document.getElementById('product').decode())
        const state=await page.evaluate(()=>({
          view:document.querySelector('#jump').hash,
          active:document.querySelectorAll('[aria-pressed=true]').length,
          broken:Array.from(document.images).some(i=>i.complete&&!i.naturalWidth),
          overflow:[document.documentElement,...document.querySelectorAll('.hero,nav,.rail,.steps,.sub,.thermal,dl,.strip,.action,.views,.controls,.stat,.line,.intro')].filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>el.className+' at '+el.clientWidth)
        }))
        assert.deepEqual(state,{view:['#base','#inside','#shell'][k],active:1,broken:false,overflow:[]},width+': '+JSON.stringify(state))
      }
      if(shots&&[1280,390].includes(width)) {
        await page.evaluate(()=>scrollTo(0,0))
        await page.screenshot({path:join(shots,'home-'+width+'.png'), fullPage:true})
      }
    }
    const anchors=await page.locator('a[href]').evaluateAll(all=>all.map(a=>a.getAttribute('href')))
    for(const a of anchors){
      if(a.startsWith('#')){assert.equal(await page.locator(a).count(),1,a);continue}
      const rel=a.split('#')[0]
      if(partial&&(/thermal-assembly.*(index\.html|summary\.csv)|inspection\.pdf/.test(rel)))continue
      assert.ok(fs.existsSync(resolve(folder,rel)),rel)
    }
    if(!partial){
      for(const k of ['desk','under','t35','late35low','usb','plug']){
        const u=pathToFileURL(resolve(folder,'../../../docs/thermal-assembly-v0.6.10/index.html')).href+'#'+k
        await page.goto(u)
        await page.waitForFunction(k=>document.querySelector('#choice')?.value===k,k)
        assert.equal(await page.locator('#choice').inputValue(),k)
      }
    }
    assert.deepEqual(errors,[])
    console.log('PASS home',widths.length,'widths',3,'view selectors',anchors.length,'links',partial?'draft':'plus 6 linked thermal cases')
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
