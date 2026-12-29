/* Offline UI check. Use local Playwright + Chrome. Set GAUGE_SCREENSHOTS for optional PNGs. */
'use strict'
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { pathToFileURL } = require('node:url')
const { createHash } = require('node:crypto')
const { chromium } = require('playwright')

const pageURL = pathToFileURL(join(__dirname,'gauges.html')).href
const fit = require('./output/fit.json').upper_checks
const cad = require('./output/checks.json')
const grades = ['adjust/baffle-down20','adjust/baffle-down10','stl/baffle','adjust/baffle-up10','adjust/baffle-up20']
const axial = ['cradle_to_seated_nut_mm','forward_overlap_at_start_with_cradle_mm','thread_beyond_nut_mm','tip_to_bowed_film_mm']

async function check(page, width) {
  const select = mode => page.locator(`button[data-mode="${mode}"]`).click()
  const text = id => page.locator(id).textContent()
  const state = id => page.locator(id).getAttribute('data-state')
  const cell = (row,col,table='limits') => `#${table} tbody tr:nth-child(${row}) td:nth-of-type(${col})`
  const value = async id => Number((await text(id)).replace('× ',''))
  const candidates = () => page.locator('#grades tbody tr[data-state=ok] a').allTextContents()
  const fill = async values => {
    for (const [id,v] of Object.entries(values)) await page.locator('#'+id).fill(String(v))
  }
  const screenshot = async kind => {
    assert.deepEqual(await page.evaluate(() => {
      const cut = [...document.querySelectorAll('input,td,th')].filter(
        e => e.scrollWidth>e.clientWidth+1 || e.getBoundingClientRect().right>window.innerWidth+1)
      if (document.documentElement.scrollWidth>window.innerWidth) cut.push(document.body)
      return cut.map(e=>[e.id||e.tagName,e.value||e.innerText,e.clientWidth,e.scrollWidth])
    }),[],`${width}px ${kind} has clipped cells`)
    if (process.env.GAUGE_SCREENSHOTS) {
      await page.screenshot({path:join(process.env.GAUGE_SCREENSHOTS,`gauges-${width}-${kind}.png`), fullPage:true})
    }
  }

  await page.goto(pageURL)
  assert.match(await text('h1'),/首件公差核对/)
  assert.equal(await page.locator('input').count(),80)
  assert.equal(await page.locator('input:not([aria-label])').count(),0)
  assert.equal(await page.locator('script[src],iframe,img,link[rel=stylesheet]').count(),0)
  assert.equal(await page.locator('a[href="index.html"]').count(),1)
  assert.ok(await page.locator('a[href="mechanical.md"]').count())
  assert.equal(await state('#padStatus'),'wait')
  assert.equal(await state('#boltStatus'),'wait')
  assert.equal(await page.locator('#grades tbody tr[data-state=wait]').count(),5)
  assert.equal(await page.locator('#limits tbody td[data-state=wait]').count(),24)
  assert.deepEqual(await candidates(),[])
  await screenshot('blank')

  const links = await page.locator('#grades a').evaluateAll(links=>links.map(a=>a.getAttribute('href')))
  assert.deepEqual(links,grades.map(g=>'output/'+g+'.stl'))
  for (const rel of links) {
    assert.equal(createHash('sha256').update(readFileSync(join(__dirname,rel))).digest('hex'),
      cad.files_sha256[rel.slice(7)],rel)
  }

  await fill({g1:'1.68',t1:2,ll3:12})
  await select('nominal')
  assert.match(await text('#context'),/不作放行/)
  assert.deepEqual(await candidates(),['-0.10','0.00','+0.10'])
  const nominal = fit.fastener_and_pad_corners.nominal
  for (let i=1;i<=4;i++) {
    assert.equal(await value(cell(3,i,'grades')),nominal.foam.compression_percent[0])
    assert.equal(await value(cell(1,i)),0.40)
    assert.equal(await value(cell(2,i)),0.20)
    for (const [j,k] of axial.entries()) assert.equal(await value(cell(j+3,i)),nominal.bolt[k][0])
  }
  assert.equal(await state('#boltStatus'),'ok')
  await screenshot('nominal')

  await select('negative')
  assert.match(await text('#context'),/不作放行/)
  assert.deepEqual(await candidates(),[])
  assert.match(await text('#padStatus'),/无统一档/)
  for (const [j,r] of Object.values(fit.no_single_trim_negative.trials).entries()) {
    for (let i=1;i<=4;i++) assert.equal(await value(cell(j+1,i,'grades')),r.compression_percent[i-1])
  }
  assert.equal(await value(cell(5,4)),0.10)
  assert.equal(await state(cell(5,4)),'bad')
  assert.match(await text('#boltStatus'),/孔 4 未达/)
  await screenshot('negative')
  await select('actual')
  assert.equal(await page.inputValue('#g1'),'1.68')
  assert.equal(await page.inputValue('#ll3'),'12')
  assert.equal(await page.inputValue('#g2'),'')
  assert.equal(await state('#padStatus'),'wait')
  assert.equal(await state('#boltStatus'),'wait')

  // Both sides of the gap and thickness tolerances matter.
  await select('nominal')
  await fill({gm1:'.03',gp1:'.02',tm1:'.05',tp1:'.08'})
  assert.equal(await text(cell(3,1,'grades')),'14.35至22.12')
  assert.deepEqual(await candidates(),['0.00'])
  await fill({gm1:'.36',gp1:'.36',tm1:'.1',tp1:'.1'})
  assert.equal(await text(cell(3,1,'grades')),'× -5.79至38.58')
  assert.deepEqual(await candidates(),[])
  await screenshot('ranges')

  await select('nominal')
  for (const d of [-.20,-.10,0,.10,.20]) {
    const row = {}
    for (let i=1;i<=4;i++) Object.assign(row,{['g'+i]:(1.65+d).toFixed(2),['gm'+i]:.10,['gp'+i]:.10})
    await fill(row)
    assert.deepEqual(await candidates(),[(d>0?'+':'')+d.toFixed(2)])
  }

  await select('nominal')
  await fill({g1:'1.800000',g2:1.5})
  assert.deepEqual(await candidates(),['0.00'])
  await fill({g1:'1.800001'})
  assert.deepEqual(await candidates(),[])
  await fill({g1:'1.80',g2:'1.499999'})
  assert.deepEqual(await candidates(),[])
  for (const [key,v] of [['tm2','2'],['gp3','-.01'],['gm4','3'],['g1','NaN'],['t1','0'],['t4','1e2'],['t1','1.1234567'],['g2','1,92']]) {
    await select('nominal')
    await fill({[key]:v})
    assert.equal(await page.getAttribute('#'+key,'aria-invalid'),'true',key)
    assert.equal(await state('#padStatus'),'bad')
    assert.deepEqual(await candidates(),[])
  }
  await select('nominal')
  await fill({t4:'',gp2:' ',nh3:''})
  assert.deepEqual(await candidates(),[])
  assert.equal(await state('#padStatus'),'wait')
  assert.equal(await state('#boltStatus'),'wait')
  assert.equal(await state(cell(5,3)),'wait')

  // Recreate the two stacks used by verify_fit.py, with direct measurements of S.
  for (const [scenario,bounds] of Object.entries({
    inspected:{p1:4.2,cl1:1.90,ch1:2.10,sl1:13.17,sh1:13.83},
    unselected:{p1:4.1,cl1:1.80,ch1:2.20,sl1:12.95,sh1:14.05}
  })) {
    await select('nominal')
    await fill({...bounds,nl1:1.54,nh1:1.66,ll1:11.65,lh1:12.35,h1:.05,b1:.10})
    for (const [j,k] of axial.entries()) {
      assert.equal(await value(cell(j+3,1)),fit.fastener_and_pad_corners[scenario].bolt[k][0],k)
    }
  }
  for (const [row,field,at,outside] of [
    [1,'af1','4.000001',4],[2,'d1','2.000001',2],[3,'p1','3.600001',3.6],
    [4,'ll1',10.7,'10.699999'],[5,'ll1',11,'10.999999'],[6,'b1',1.25,'1.250001']
  ]) {
    await select('nominal')
    await fill({[field]:at})
    assert.equal(await state(cell(row,1)),'ok',field)
    await fill({[field]:outside})
    assert.equal(await state(cell(row,1)),'bad',field)
    assert.equal(await state('#boltStatus'),'bad')
  }
  await select('nominal')
  await fill({h4:'-.05',b4:'.10'})
  assert.equal(await value(cell(6,4)),1.45)
  for (const [field,v] of [['cl2',2.1],['nh4',1.5],['ll1',12.2],['sl3',13.6],['h3','+'],['b1','-0.1'],['af2',0]]) {
    await select('nominal')
    await fill({[field]:v})
    assert.equal(await state('#boltStatus'),'bad',field)
    assert.equal(await page.getAttribute('#'+field,'aria-invalid'),'true')
  }
  // Simulate a complete measured sheet, then remove a reading and check for stale results.
  await select('nominal')
  const controls = await page.locator('input').evaluateAll(all=>all.map(e=>[e.id,e.value]))
  await select('actual')
  await page.evaluate(pairs=>{
    for(const [id,v] of pairs) document.getElementById(id).value=v
    document.querySelector('input').dispatchEvent(new Event('input',{bubbles:true}))
  },controls)
  assert.equal(await state('#padStatus'),'ok')
  assert.equal(await state('#boltStatus'),'ok')
  assert.doesNotMatch(await text('#boltStatus'),/示例/)
  await fill({gp3:'',h2:''})
  assert.deepEqual(await candidates(),[])
  assert.equal(await state('#boltStatus'),'wait')
  await page.reload()
  assert.equal(await page.locator('input').evaluateAll(all=>all.every(e=>!e.value)),true)
  assert.equal(await page.evaluate(()=>localStorage.length+sessionStorage.length),0)
  console.log(`PASS ${width}px | blank, nominal, mixed, all five trims, endpoint limits, invalid and missing readings, reload`)
}

async function main() {
  const browser = await chromium.launch({
    channel:'chrome',headless:true,
    args:['--disable-background-networking','--disable-extensions','--no-first-run',
      '--disable-default-apps','--disable-sync','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND']
  })
  const issues = []
  try {
    for (const width of [1280,320]) {
      const page = await browser.newPage({offline:true,hasTouch:width===320,viewport:{width,height:900}})
      page.setDefaultTimeout(6000)
      page.on('pageerror',err=>issues.push(err.message))
      page.on('console',msg=>{ if (msg.type()==='error') issues.push(msg.text()) })
      page.on('request',req=>{ if(req.url()!==pageURL) issues.push(req.url()) })
      await page.route(/^https?:/,route=>route.abort())
      await check(page,width)
      await page.close()
    }
    assert.deepEqual(issues,[])
    console.log('PASS local Chrome, no external requests, no script errors, all five STL hashes verified')
  } finally {
    await browser.close()
  }
}
main().catch(err=>{ console.error(err); process.exitCode=1 })
