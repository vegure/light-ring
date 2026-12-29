// Offline smoke and numerical regression tests. Pass a directory for optional screenshots.
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const {resolve} = require('node:path')
const {pathToFileURL} = require('node:url')
const {chromium} = require('playwright')

function csv(file) {
  const [head,...rows] = readFileSync(resolve(__dirname,'data',file),'utf8').trim().split('\n')
  const names = head.split(',')
  return rows.map(row=>{
    const values = row.split(',')
    return Object.fromEntries(names.map((key,i)=>[key,values[i]]))
  })
}

async function verify() {
  const browser = await chromium.launch({channel:'chrome',headless:true,
    args:['--disable-background-networking','--disable-gpu']})
  const shots = process.argv[2]
  try {
    const errors = [], page = await browser.newPage({offline:true,hasTouch:true})
    page.on('pageerror',e=>errors.push(e.message))
    page.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))errors.push(r.url())})
    await page.goto(pathToFileURL(resolve(__dirname,'bench.html')).href)
    await page.waitForSelector('body[data-ready="true"]')
    const button=key=>page.locator('[data-mode="'+key+'"]')
    const display=(id,val)=>page.locator('#'+id).textContent().then(v=>assert.equal(v,(Math.round(Number(val)*100+1.e-9)/100).toFixed(2)+'%'))
    const layout = async width=>{
      await page.setViewportSize({width,height:880})
      await page.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok))))
      const overflow = await page.evaluate(()=>[document.documentElement,...document.querySelectorAll(
        'main,figure,.tools,header,#panel,.assumptions,.switch,.destinations,.profile,.readings,.modes,button'
      )].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.tagName+' '+e.className+' '+e.id))
      assert.deepEqual(overflow,[],'Horizontal overflow at '+width+' '+overflow.join(','))
      if(shots&&[1280,390,320].includes(width)){
        await page.screenshot({path:resolve(shots,'bench-'+width+'.png'),fullPage:true})
      }
    }
    for(const width of [1440,1280,1024,951,950,820,746,745,540,414,390,375,360,320])await layout(width)
    const transfer = csv('transfer.csv').filter(row=>row.source==='middle'&&row.case!=='repeat')
    const names = await page.locator('#case option').evaluateAll(list=>list.map(e=>e.value))
    assert.deepEqual([...names].sort(),transfer.map(row=>row.case).sort())
    await button('middle').tap()
    for(const test of transfer){
      await page.selectOption('#case',test.case)
      await display('front',test.front_pct)
      await display('cross',test.adjacent_pct)
    }
    await button('bands').tap()
    for(const row of csv('summary.csv').filter(x=>x.case!=='repeat')){
      await page.selectOption('#case',row.case)
      await display('front',row.front_pct)
    }
    await page.selectOption('#case','pass_b')
    for(const key of ['leds','zones','sites'])await page.locator('#'+key).check()
    const face = await page.locator('#face').boundingBox()
    await page.locator('#face').tap({position:{x:face.width*(.5+24/84),y:face.height/2}})
    assert.equal(await page.locator('#caption').textContent(),'D137 绿光')
    assert.equal(await page.locator('#case').inputValue(),'nominal')
    await page.locator('#face').press('ArrowRight')
    assert.equal(await page.locator('#caption').textContent(),'D138 绿光')
    await page.locator('#prev').tap()
    assert.equal(await page.locator('#caption').textContent(),'D137 绿光')
    for(const [i,row] of csv('ledger.csv').filter(r=>r.case==='nominal').entries()){
      await page.selectOption('#led',String(i))
      const sum=['outer','middle','inner','centre'].reduce((v,k)=>v+Number(row[k]),0)
      await display('front',100*sum/row.emitted)
      const cross=i>=36&&i<60?Number(row.outer)+Number(row.inner):Number(row.middle)
      await display('cross',100*cross/sum)
    }
    await page.locator('#next').tap()
    assert.equal(await page.locator('#caption').textContent(),'D101 绿光')
    for(const key of ['outer','middle','inner','bands','rainbow','spot']){
      await button(key).tap()
      assert.equal(await button(key).getAttribute('aria-pressed'),'true')
    }
    await page.locator('#angle').press('End')
    assert.equal(await page.locator('#az').textContent(),'355°')
    await page.locator('summary').tap()
    await layout(344)
    assert.deepEqual(errors,[])
    console.log('Offline checks passed at 15 widths, '+names.length+' cases, 76 lamps and 6 modes')
  } finally {
    await browser.close()
  }
}
verify().catch(error=>{console.error(error);process.exitCode=1})
