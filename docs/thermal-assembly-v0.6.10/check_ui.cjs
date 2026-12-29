/* Exercise the static file in an installed Chrome with all network access disabled. */
const assert = require('node:assert/strict')
const { chromium } = require('playwright')
const {resolve,join}=require('node:path')
const {pathToFileURL}=require('node:url')
const fs=require('node:fs')
const [file='index.html',dir='']=process.argv.slice(2)
if(dir)fs.mkdirSync(dir,{recursive:true})
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-extensions','--disable-sync','--disable-default-apps','--disable-component-update','--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND','--disable-gpu','--disk-cache-size=2097152','--media-cache-size=1048576']})
 try{
  const page=await browser.newPage({viewport:{width:1260,height:910},hasTouch:true,offline:true})
  const bad=[]
  page.on('pageerror',e=>bad.push(e.message))
  page.on('request',r=>{if(!r.url().startsWith('file:'))bad.push(r.url())})
  await page.goto(pathToFileURL(resolve(file)).href)
  await page.waitForSelector('#caseName:not(:empty)',{timeout:10000})
  const result=await page.evaluate(()=>{
   const bad=[]
   const insist=(ok,x)=>{if(!ok)bad.push(x)}
   insist(document.title.includes('v0.6.10'),'thermal page version')
   insist(document.querySelector('header b span').textContent==='v0.6.10','header version')
   insist(/THERMAL STUDY\s*\/\s*10$/.test(document.querySelector('.overline').textContent),'study number')
   insist(Object.keys(C).length===60||P,'incomplete study')
   let maps=0
   for (const [k,s] of Object.entries(C)){
     const pick=document.getElementById('choice')
     pick.value=k;pick.dispatchEvent(new Event('change'))
     insist(S.case===k&&$('pk').textContent===s.cell_C.toFixed(2)+'°C',k+' header')
     insist(s.peak_s===s.peak_time_s.cell,k+' exact cell timestamp')
     for(const [name,stamp] of Object.entries(s.peak_time_s))insist(series[name][stamp-1]===Math.max(...series[name]),k+'/'+name+' unrounded time')
     const moments=[...$('events').querySelectorAll('button')].map(b=>parseFloat(b.textContent))
     insist(moments.includes(s.peak_s) && moments.every((x,i)=>!i||x>=moments[i-1]), k+' event order')
     if(s.gate_ce_hot_s!=null)insist($('notice').textContent.includes('CE'),k+' independent cell gate')
     if(k==='t30')insist($('notice').textContent.includes('3 次限时熄灯'),k+' relight cycling')
     if(k==='occluded')insist($('notice').textContent.includes('避免遮挡'),k+' occlusion')
     insist(+$('range').value===s.peak_s&&Math.abs(series.cell[s.peak_s-1]/100-s.cell_C)<.0051,k+' peak')
     insist($('time').textContent===clock(s.peak_s),k+' time readout')
     for(let v of Object.values(series))insist(v.length===s.duration_s,k+' series length')
     for(const [key,code] of Object.entries(s.maps)){
       maps++
       $('layer').value=key;$('layer').dispatchEvent(new Event('change'))
       insist(layer===key&&grid.length===84*84&&grid[peakIndex]===Math.max(...grid),k+'/'+key+' heatmap')
       if(key===s.peak_layer){
         insist(Math.abs(s.cell_C-grid[peakIndex]/100)<=.0051,k+' hotspot')
         const pixel=Math.max(0,Math.min(83,Math.floor(42+s.x_mm)))+84*(83-Math.max(0,Math.min(83,Math.floor(42+s.y_mm))))
         insist(Math.abs(grid[pixel]-grid[peakIndex])<=1,k+' orientation')
       }
     }
     insist($('nomap').hidden===!!Object.keys(s.maps).length,k+' snapshot presence')
     $('range').value=1;$('range').dispatchEvent(new Event('input'));insist($('time').textContent==='0:01',k+' inner readout')
     $('toPeak').click()
     insist(!/NaN|undefined/.test($('study').textContent+$('extra').textContent+$('notice').textContent),k+' invalid number')
     insist(!$('plot').querySelector('canvas').getContext('2d').getImageData(0,0,$('trace').width,$('trace').height).data.every(v=>v===0), k+' chart')
   }
   $('onlymaps').click()
   insist(rows.size*8===maps,'map list')
   $('sort').value='cell_C';$('sort').dispatchEvent(new Event('change'))
   const keys=Array.from(rows.keys());insist(keys.every((k,i)=>!i||C[keys[i-1]].cell_C>=C[k].cell_C),'sort')
   $('reset').click()
   $('query').value='zzzzzz';$('query').dispatchEvent(new Event('input'));insist(!rows.size,'filter')
   $('reset').click()
   rows.get('desk').querySelector('button').click()
   insist(S.case==='desk'&&$('first').textContent.includes('900'),'desk timer')
   const b=$('leg').querySelector('button')
   b.click();insist(!visible.has('cell'),'toggle off');b.click()
   $('to15').click();insist($('time').textContent==='15:00','15 min')
   window.scrollTo(0,0)
   return {cases:Object.keys(C).length,maps,bad}
  })
  console.log(JSON.stringify(result))
  assert.deepEqual(result.bad,[])
  for (const width of [1440,1260,1024,840,768,590,440,390,360,320]){
   await page.setViewportSize({width,height:width<800?820:962})
   await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
   const problems=await page.evaluate(()=>{
     const bad=[]
     for(let el of [document.documentElement,...document.querySelectorAll('main,.study,.panel,.hero,.summary,.stats,.tools,.plot,.tagbar,header,footer,.inspector,.play,.kpi,.eventgrid,.leg')])if(el.scrollWidth>el.clientWidth+2)bad.push([el.className||el.tagName,el.scrollWidth,el.clientWidth])
     return bad
   })
   if(problems.length)console.error(width,problems)
   assert.deepEqual(problems,[])
   if(dir&&[1260,390].includes(width))await page.screenshot({path:join(dir,'thermal-'+width+'.png')})
  }
  await page.getByRole('button',{name:'到峰值'}).tap()
  await page.selectOption('#choice','usb')
  assert.ok((await page.textContent('#notice')).includes('USB100'))
  assert.deepEqual(bad,[])
  console.log('All cases, every map, interaction, orientation, touch, 10 viewport widths and offline requests OK.')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
