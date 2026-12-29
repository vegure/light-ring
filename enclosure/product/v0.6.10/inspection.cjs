/* Local printout from the same audited traces as the web viewer. Run from v0.6.10.
   node inspection.cjs TMPDIR [--preview PATH_TO_PARTIAL_DASHBOARD]
   The draft mode only writes a watermarked PDF under TMPDIR. */
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {pathToFileURL} = require('node:url')
const {chromium}=require('playwright')
const me=__dirname
const root=path.resolve(me,'../../..')
const th=path.join(root,'docs/thermal-assembly-v0.6.10')
const draft=process.argv[3]==='--preview'
assert(process.argv[2]&&(!process.argv[3]||draft))
const tmp=path.resolve(process.argv[2])
const htmlPath=path.join(tmp,'inspection-proof.html')
assert(!tmp.startsWith(me+path.sep)&&tmp!==me)
fs.mkdirSync(tmp,{recursive:true})
const dashboard=fs.readFileSync(draft?path.resolve(process.argv[4]):path.join(th,'index.html'),'utf8')
const model=JSON.parse(dashboard.match(/<script id="dataset" type="application\/json">([^<]+)<\/script>/)[1])
assert.equal(draft,model.preview)
const {cases:C,audit:A}=model
const {desk,under,t35,late35low:late,plug}=C
const every=Object.keys(C).length
if(!draft){
  assert.equal(every,60);assert.equal(A.checks,30)
  assert.deepEqual(A,JSON.parse(fs.readFileSync(path.join(th,'reference/audit.json'),'utf8')))
}
const j=k=>JSON.parse(fs.readFileSync(path.join(me,'output',k+'.json'),'utf8'))
const fit=j('fit'), movement=j('motion'),cad=j('checks'),edge=j('edge-check')
const scenarios=Object.values(C)
const image=(name,style)=>`<img style="${style}" src="${pathToFileURL(path.join(me,'preview',name+'.png')).href}">`
const round=(v,n=2)=>Number(v).toFixed(n)
const pk=s=>round(s.cell_C)
const num=v=>v.toLocaleString('en-US')
const table=(cols,items,style='')=>`<table class="${style}"><thead><tr>${cols.map(t=>'<th>'+t+'</th>').join('')}</tr></thead><tbody>${items.map(l=>'<tr>'+l.map(t=>'<td>'+t+'</td>').join('')+'</tr>').join('')}</tbody></table>`
const note=s=>'<aside>'+s+'</aside>'
const row=(values)=>'<div class="figures">'+values.map(([n,u,t])=>`<div><b>${n}<em>${u}</em></b><span>${t}</span></div>`).join('')+'</div>'
function bytes(str){
  const b=Buffer.from(str,'base64')
  return Array.from({length:b.length/2},(_,i)=>b.readInt16LE(i*2))
}
const chartColors=['#007569','#c54c1b','#335dba','#7756a0']
function chart(lines,range=[25,45],seconds=3600, marker=900, label='900 s 转低档', unit='°C') {
  let [lo,hi]=range
  const x=t=>40+600*t/seconds,y=t=>29+164*(hi-t)/(hi-lo)
  const shade=marker!=null?`<rect x="40" width="${x(marker)-40}" y="29" height="164" fill="#d9eee8" fill-opacity=".65"/>`:''
  let out=`<svg viewBox="0 0 660 220" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="PingFang SC,Arial,sans-serif" font-size="12" fill="#4a6671">${shade}`
  for(let i=0;i<5;i++){
    const tick=lo+(hi-lo)*i/4
    out+=`<path d="M40 ${y(tick)}h600" stroke="${tick===40?'#c85832':'#d6e2e1'}" stroke-dasharray="${tick===40?'5 4':'none'}" /><text x="32" y="${y(tick)+4}" text-anchor="end">${tick}</text>`
  }
  const ticks=seconds===3600?[0,10,20,30,40,50,60]:[0,2,4,6,8,10,12,14,16,18,20]
  for(let tick of ticks){
    out+=`<text x="${x(tick*60)}" y="212" text-anchor="middle">${tick}</text>`
  }
  out+=' <text x="13" y="15">'+unit+'</text><text x="644" y="15" text-anchor="end">分钟</text>'
  if(marker!=null)out+=`<path d="M${x(marker)} 20v173" stroke-dasharray="2 3" stroke="#496773"/><text x="${x(marker)+6}" y="15" font-size="11">${label}</text>`
  let legend=''
  for(const [n,[caseName,key,name,dash]] of lines.entries()){
    const v=bytes(C[caseName].series[key]).slice(0,seconds).map(t=>t/100)
    // A 0.01°C display plateau can start seconds before the physical maximum.
    // Every plotted series here reaches its independently audited peak inside this window.
    const peak=C[caseName].peak_time_s[key]-1
    assert(Number.isInteger(peak)&&peak>=0&&peak<seconds,caseName+'/'+key+' peak outside plotted window')
    assert.equal(v[peak],Math.max(...v))
    if(key==='cell') assert.equal(peak+1,C[caseName].peak_s)
    console.log('chart peak', caseName, key, peak+1, 's')
    const pts=[]
    for(let i=0;i<seconds;i++){
      if(i%4!==0&&i!==v.length-1&&i!==peak)continue
      assert(v[i]>=lo-0.01&&v[i]<=hi+0.01)
      pts.push(round(x(i+1))+','+round(y(v[i])))
    }
    const color=chartColors[n]
    out+=`<polyline points="${pts.join(' ')}" fill="none" stroke="${color}" stroke-width="2.1" stroke-linejoin="round" stroke-dasharray="${dash||'none'}"/><circle cx="${x(peak+1)}" cy="${y(v[peak])}" r="3.3" fill="white" stroke="${color}" stroke-width="1.9"/>`
    legend+=`<span style="color:${color}">● &nbsp;${name}　${round(v[peak])}°</span>`
  }
  return '<div class="chart"><div class="legend">'+legend+'</div>'+out+'</svg></div>'
}
const ramp=[[44,75,137],[26,136,167],[70,187,165],[254,224,123],[232,135,46],[188,53,34]]
function color(index) {
  const val=index/10,l=Math.min(4,Math.floor(val))
  return 'rgb('+ramp[l].map((v,i)=>Math.round(v+(val-l)*(ramp[l+1][i]-v))).join(',')+')'
}
function map(s,field,label,lo=25,hi=40){
  const nodes=bytes(s.maps[field])
  assert.equal(nodes.length,84*84)
  const max=Math.max(...nodes)/100
  const paths={}
  nodes.forEach((code,i)=>{
    if(code===-32768)return
    const c=Math.round(Math.max(0,Math.min(50,50*(code/100-lo)/(hi-lo))))
    paths[c]=(paths[c]||'')+'M'+(i%84)+' '+Math.floor(i/84)+'h1v1h-1z'
  })
  return `<div><svg viewBox="-1 -1 86 86" width="100%" xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">${Object.entries(paths).map(([n,d])=>'<path fill="'+color(+n)+'" d="'+d+'"/>').join('')}</svg><b>${label}　${round(max)}°</b></div>`
}
const sheet=(i,k,title,body,refs)=>`<section>
<header><b>◎ &nbsp; LIGHT RING　<span>v0.6.10</span></b><strong>${draft?'试排 / 未定稿　':''}${k}</strong></header>
<article><h1>${title}</h1>${body}</article>
<footer><span>${refs}</span><b>0${i} / 06</b></footer></section>`

const css=`@page{size:A4;margin:0}
*{box-sizing:border-box}
:root{--ink:#113340;--teal:#006d66;--dim:#455e6a;--line:#cbd9d6;--paper:#f5f7f4;--warm:#993512}
body{margin:0;color:var(--ink);background:white;font:14px/1.64 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft Yahei",sans-serif;font-variant-numeric:tabular-nums;-webkit-print-color-adjust:exact}
section{width:210mm;height:296.8mm;padding:11mm 16mm 11mm;display:flex;flex-direction:column;gap:5mm;break-after:page;position:relative}
section:last-child{break-after:auto}
article{display:block;min-height:0}
h1,h2,p,h3{margin:0}
h1{font-size:30px;letter-spacing:-.5px;line-height:1.35;margin-bottom:12px}
h2{font-size:18px;margin:19px 0 7px}
h3{font-size:16px;margin:10px 0 5px}
strong,a{color:var(--teal)}
p{color:var(--dim);margin:8px 0;text-align:justify}
a{text-decoration:none;border-bottom:1px solid var(--teal)}
b{color:var(--ink)}
header,footer,.legend{display:flex;align-items:center;justify-content:space-between}
header,footer{font-size:12px;border-bottom:1.2px solid var(--line);padding:0 0 11px;color:var(--dim)}
header b{font:700 15px/1.2 Menlo,monospace;letter-spacing:.05em}
header b span{font-weight:400;font-size:12px;color:var(--teal)}
footer{border-top:1px solid var(--line);border-bottom:none;padding:10px 0 0;margin-top:auto;font-size:11.5px}
footer b{font:600 12px/1.1 Menlo,monospace}
.grid,.figures,.maps,.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:center}
.grid img,.pair img{max-width:100%;object-fit:contain;border-radius:10px;display:block}
.grid>div h2:first-child{margin-top:0}
.pair{grid-template-columns:.76fr 1.24fr;gap:22px}
.figures{grid-template-columns:repeat(3,1fr);border-radius:10px;padding:18px 22px;background:#103640;margin:17px 0;gap:0;color:white}
.figures b{display:block;font:700 25px/1.2 Menlo,monospace;color:white}
.figures span{display:block;font-size:12px;margin-top:6px;color:#d9edee}
.figures>div:not(:first-child){padding-left:22px;border-left:1px solid #416068}
em{font-size:14px;font-weight:400;color:#93e6d6;font-style:normal;margin-left:4px}
table{width:100%;border-spacing:0;font-size:13px;line-height:1.48;margin:10px 0 12px}
th,td{padding:8px 9px;border-bottom:1px solid #d8e2e1;text-align:left}
th{background:#e5f0ed;color:#155f5b;font-weight:600}
td:first-child,th:first-child{white-space:nowrap;font-weight:600}
td{color:#284754}
.data td:not(:first-child),.data th:not(:first-child){text-align:right;white-space:nowrap}
.compact th,.compact td{padding:6px 8px}
aside{border-left:3px solid #c95625;background:#fcf2e9;padding:11px 15px;font-size:13.5px;color:var(--warm);margin:13px 0 0;line-height:1.65}
.small,figcaption{font-size:12.5px;color:var(--dim);line-height:1.65}
.caption{font-size:12px;color:var(--dim);margin:0;text-align:center}
.label{font:700 12px/1.2 Menlo,monospace;color:var(--teal);letter-spacing:.08em}
.chart{margin:10px 0 8px;padding:12px 10px 6px;background:#f8faf8;border-radius:10px}
.chart>svg{display:block}
.legend{font-size:12px;font-weight:600;justify-content:center;gap:20px;padding:0 0 4px}
.maps{grid-template-columns:repeat(3,1fr);gap:20px;padding:0 12px}
.maps>div{display:grid;text-align:center;align-content:center}
.maps svg{height:169px}
.maps b{font-size:13px}
.swatch{display:flex;gap:12px;justify-content:center;align-items:center;color:var(--dim);font-size:12px;margin:8px 0}
.swatch i{display:block;width:200px;height:8px;background:linear-gradient(90deg,${ramp.map(c=>'rgb('+c.join(',')+')').join(',')})}
.big{font-size:15.5px;line-height:1.75}
section:nth-of-type(5) .chart svg{width:92%;margin:0 auto}
section:nth-of-type(5) .compact td,section:nth-of-type(5) .compact th{padding:5px 8px}
section:nth-of-type(5) h2{margin:13px 0 6px}
section:nth-of-type(5) .chart{padding:9px 10px 4px;margin:7px 0}
section:nth-of-type(5) p{margin:6px 0}
section:nth-of-type(5) aside{margin-top:9px}
.caution{color:var(--warm)}
@media screen{body{background:#ddd}section{background:white;margin:20px auto}}`


const pages=[]
const extreme=fit.upper_checks.fastener_and_pad_corners.unselected
function overview(){
  const max25=scenarios.filter(s=>s.ambient_C===25).sort((a,b)=>b.cell_C-a.cell_C)[0]
  const audit=draft?'阶段试排，仅汇总已计算的抽样场景。':`共核对 ${every} 个主工况、${A.checks} 个离散参数对照和 ${num(A.steps)} 个时间步。`
  return sheet(1,'01　/　整机与结论','封闭底座与分级温控',`
<p class="big">四层 PCB v0.6.10 和 603450 参考电池装在封闭树脂底座内。电池贴于连续的树脂内底，四段可拆的绝缘导热件连接板边和侧壁。四只低脚垫支承整机。</p>
<div class="grid">
<div>${image('assembled','width:100%')}<p class="caption">灯面　·　三圈 76 颗 LED</p></div>
<div>${image('base','width:100%')}<p class="caption">背面　·　四脚与四枚封孔膜</p></div></div>
${row([[pk(desk),'°C','25°C 木桌 · 电芯峰值'],[pk(under),'°C','25°C 不利厚包 · 电芯峰值'],['15','min','中亮与高亮单轮合计上限']])}
<h2>一小时能亮多久</h2>
<p>25°C 满电、普通木桌且持续活动时，前 15 分钟中亮，后 45 分钟低亮。电芯峰值距 40°C 项目目标还有 <b>${round(desk.margin_C)}°C</b>。本次覆盖的 25°C 组中，最高为 ${pk(max25)}°C（${max25.title}）。</p>
<p>35°C 普通木桌中档启动时，板温约 ${round(t35.hot_s,1)} 秒就触发退档，约 ${round(t35.dim_timeout_s,1)} 秒熄灯。40°C 环境下电芯仍会超过 40°C。高温工况需要同时看电芯温度和累计发光时间。</p>
<h2>核对范围</h2>
<p>实物前的数字检查覆盖 ${num(fit.assembly.including_functional_envelopes)} 对几何关系和 ${num(movement.pairs)} 对运动关系。${audit}四种固件配置均已离线构建并核对镜像。没有打印、装机、烧录或实测温度。</p>
${note('仅可先做无电假包试装。<a href="https://www.jlc-3dp.cn/technicalColumnsDetails/47786.html">JLC Black 物性表</a>列明使用与保存条件为 25°C 以下、相对湿度 38% 以下。须确认底座材料适用性、寿命厚度和充电保护。')}
`,'装配与热设计核查　·　结构 / 固件 v0.6.10　·　PCB v0.6.10')
}
pages.push(overview())
pages.push(sheet(2,'02　/　结构与公差','名义装配通过，首件要逐点选配',`
<div class="pair">
<div>${image('exploded','width:100%;height:390px')}<p class="caption">47 组 · 879 个实体 · 含主板</p></div>
<div>
<h2>全塑料底板</h2>
<p>整机 Ø84 × 20.84 mm。中心 Ø50 范围内连续厚 3.40 mm。无铜片及对应嵌件。保留导音、USB-C、开盖及紧固结构，未验证防水。</p>
<h2>板位、电池与软垫</h2>
<p>电池中心为 (−1.25, 0.40, −5.35) mm，底胶按主板中心贴。四枚 M2 × 12 黄铜半圆头螺钉共锁小耳和 PCB，底部螺母用四孔托具定位。</p>
<p>上环四垫名义压缩 17.5%。逐点量干装间隙和自由厚度，计入测量不确定度。四个位置必须共用同一档下架，压缩均为 10–25%，每片反力大于零且至多 14.1 mN。</p>
</div></div>
${table(['核对项','数字结果','首件重点'],[
['名义几何','185 对实体布尔计算，无超限交叠','检查夹持及实物轮廓，判据 0.00001 mm³'],
['暗扣','32 个姿态，距板最小约 0.767 mm','三楔同步开盖，试验回弹、裂纹和疲劳'],
['软垫相关','未筛端点 '+extreme.foam.hard_hit+'/512 硬碰','选档复测。筛选后内侧最小余隙仅 0.04 mm'],
['螺钉相关','未筛端点 12/512 未通过','逐孔检查起牙、止转、螺尾和封孔膜'],
['局部壁厚','前盖约 0.80，底座约 1.10 mm','实测收缩、变形、薄壁和清洗后卡槽'],
['声管 / USB','偏差算例余 0.067 / 0.156 mm','声路通规与测声，实插线缆，不能只看外壳']
],'compact')}
<p class="small">极端组合用于查找失效方向，不代表良率。接触、疲劳、线路受力、胶层固化、抗松和串光仍须实测。四段侧桥名义用量合计约 ${round(edge.total.total_uL)} µL，按实际间隙修正。</p>
${note('三轮无电试验独立进行。A 带线试合后原路提壳。B 无线束、无胶，整机干装后解除侧桥再拆板。C 只粘假包，临时薄片全部抽出后才锁板，粘接后仅拆上部。严禁撬包或拉线提板。')}
`,'mechanical.md　·　output/fit.json　·　output/motion.json　·　gauges.html'))
pages.push(sheet(3,'03　/　剖面与模型','从装配剖面到瞬态热网络',`
${image('overview','width:100%;height:342px;object-fit:contain;margin:2px auto;display:block')}
<h2>先确认真实间隙</h2>
<p>名义仓高 7.00 mm，扣底胶 0.25、参考包 6.00 和顶膜 0.10，余 0.65 mm。将包厚推到 6.40、其余偏差取 0.10 后仅余 0.15 mm。电池厂的寿命上限必须复核，禁止以挤压补偿干涉。</p>
${table(['环节','如何计算'],[
['几何与网格','按 24 组同源几何和四层铜图剖分。84 × 84 主网格，每格 6 × 6 条射线。普通桌面合计 48,142 个节点和 154,921 条连接。'],
['材料与接触','树脂名义导热率取 0.28 W/(m·K)，不利组 0.20。底胶名义 0.60。四段导热件沿板缘合计 27.12 mm，额外热导名义 7.14 mW/K。'],
['电源与热源','按灯帧估算 LED 热和前盖吸收，另算主控、稳压、U2、保护板和电芯内阻热。名义电芯 90 mΩ。10% 的 RGB 光电功率按逸出整机估算。'],
['时间与反馈','控制 10 ms，灯帧约 20 ms，探头 100 ms，主热步 1 s。USB 电流每 10 ms 结算。按上一步板温反馈，分层热网络用隐式时间步求解。'],
['外部散热','底隙 0.50 mm，脚垫导热与其余区域气隙分开。木桌模型半径 160 mm、厚 20 mm。外表面对流和辐射随温差更新。']
],'compact')}
<p class="small">材料参数、真实接触与电芯发热均待校准。未求空气速度场、芯片内部结温、保护板异常断续、内短路或热失控。三维图为几何示意。</p>
`,'preview/overview.png　·　inputs/geometry.json　·　method.md　·　parameters.json'))
pages.push(sheet(4,'04　/　25°C 桌面','中亮满 15 分钟后，热源明显减小',`
<p>满电木桌上的两组电池供电仿真。普通组到 900 秒自动退档。不利厚包组同时计入桌面、接触、内阻和树脂偏差，双探头低读 0.5°C，在 ${round(under.hot_s,1)} 秒提前退档。圆点标出各曲线最高点。</p>
${chart([['desk','cell','普通电芯'],['under','cell','厚包电芯'],['desk','board','普通 PCB'],['desk','probe','普通板温反馈','5 3']],[25,45])}
${table(['整机工况','电芯峰值','外壳峰值','平均 RGB','平均发热'],[
...['desk','under','noedge','low'].map((id,i)=>{let s=C[id];return [['普通木桌','不利厚包','侧桥失效','始终低亮'][i],pk(s)+'°C',round(s.surface_C)+'°C',round(s.mean_rgb_mA)+' mA',round(s.heat_W,3)+' W']})
],'data compact')}
<h2>第 3,600 秒的同一时刻截面</h2>
<div class="maps">${map(desk,'L4','PCB 背面')}${map(desk,'skinA','电芯靠板面')}${map(desk,'rear','底座外表面')}</div>
<div class="swatch">25°C<i></i>40°C　　从灯面看，USB-C 朝下</div>
<p class="small">普通组电芯热点出现在第 ${desk.peak_s} 秒。上图数值为该时刻各层的最高温度，PCB 全时峰值出现在更早阶段。普通组平均电芯自发热约 ${round(desk.cell_W*1000,1)} mW，从板侧净传入约 ${round(desk.cell_from_pcb_W*1000,1)} mW。40°C 为电芯设计目标，固件限流依据板温，两者测点不同。</p>
`,'满电持续活动一小时　·　工况 desk / under / noedge / low　·　热图为计算结果'))


const t30=C.t30
const charge=C.usb
function stamp(seconds) {
 if(seconds==null)return '—'
 return round(seconds,1)
}
const scenariosTable=[
 ['t30','30°C 普通桌面'],['t35','35°C 普通桌面'],['t35under','35°C 不利厚包'],
 ['uncal35','35°C 厚包与探头低读'],['late35low','35°C 同上，低档启动'],['t40','40°C 普通桌面'],
 ['usb','25°C USB-C 冷启动'],['usb35','35°C USB-C 冷启动'],['plug','25°C 亮灯后插线']
]
pages.push(sheet(5,'05　/　高温及供电','高温下，先看还能亮多久',`
<p>下图取 35°C 工况的前 20 分钟。普通组在 ${stamp(t35.dim_s)} 秒限至 30 mA，180 秒后熄灯。受余热影响，电芯在第 ${t35.peak_s} 秒达到 ${pk(t35)}°C。圆点标出峰值。</p>
${chart([['t35','cell','普通电芯'],['t35under','cell','厚包电芯'],['uncal35','cell','低读电芯'],['t35','probe','普通板温反馈','5 3']],[34,42],1200,t35.dim_timeout_s,stamp(t35.dim_timeout_s)+' s 普通组熄灯')}
${table(['一小时工况','电芯 °C','PCB °C','首次热退档 s','累计有光 min'],scenariosTable.map(([id,title])=>{
 const q=C[id]
 return [title,pk(q),round(q.pcb_C),stamp(q.hot_s),round(q.lit_s/60,2)]
}),'data compact')}
<p class="small">累计时间包括低档、热限流和可能的恢复。热退档列取第一次达到 40°C 板温门限，低档启动也会记录。低读组假设 RT1、RT2 分别偏低 1.6 和 2.5°C。30°C 组曾熄灯后恢复。</p>
<h2>插线热锁的代价</h2>
<p>USB-C 冷启动，初始电量 25%、允许大电流广播。25°C 时第 ${stamp(charge.cable_lock_s)} 秒热锁，累计亮 ${round(charge.lit_s)} 秒。未独立确认电池，退 USB100 后熄灯。35°C 仅亮 ${round(C.usb35.lit_s)} 秒。</p>
<p>电池模式运行 10 分钟再插线，约 ${round(plug.cable_lock_s-600)} 秒后热锁。符合条件时 RGB 至多 15 mA。输入电流还要供给主控等负载，电池仍可能补流。</p>
${note('按模拟数值，35°C 厚包低读且低档启动时距 40°C 目标仅余 '+round(late.margin_C)+'°C。探头偏差和材料误差尚未实测。40°C 环境没有条件依靠被动散热保证电芯低于 40°C。')}
`,'实际电芯和温控延迟尚未测量　·　全部场景见热仿真页面'))
const delta=draft?'网格与时间步对照计算中。':`30 组数值对照中，电芯峰值相对主计算的最大绝对差为 ${round(A.max_cell_delta_C,3)}°C，累计有光时间最大相差 ${round(A.max_light_delta_s,2)} 秒。`
pages.push(sheet(6,'06　/　固件与首件','现场先验证什么',`
<p>固件取 RT1 和 U2 附近 RT2 中较高读数限流。高亮单次最多 60 秒，并计入 900 秒额度。到期保持低档，需正常电池供电、满足低档冷却条件连续 60 秒并手动双击才能重选。静置 5 分钟仍可先待机或关机。</p>
${table(['较高板温','动作','主要恢复条件'],[
 ['39 / 39.5°C','禁止新开高亮 / 退出高亮','低于 39°C，高亮另计冷却'],
 ['40°C','强制低档，静音，限制 USB','双路低于 38°C 满 60 秒，另查拔线'],
 ['40.5°C','至多 30 mA，累计 180 秒后关灯','双路低于 38.5°C 满 60 秒'],
 ['41°C','立即关灯，暂停 30 mA 计时','双路低于 39°C 满 60 秒，仍受下级保护'],
 ['45°C','保护关机','仅按键唤醒，重新双采样']
],'compact')}
<p class="small">有真实过温且插线时，本次连接不自动恢复大电流。还需有效拔线和健康电池满 500 ms，再插线需重新确认 CC。硬复位、完全断电或 RTC 丢失后无法追溯原会话。</p>
<h2>已经完成的验证</h2>
<p>默认应用经 ESP-IDF 6.1.1 重新构建，327,296 字节。主机 CTest 启用地址及未定义行为检查，1/1 通过。另测 36 个温度边界、两组熄灯计时与八组 USB 锁定序列。未在实机运行。</p>
<p>${delta} 这些差值只描述数值离散。相邻 0.5°C 门限在名义 ADC 上只差约 5–7 mV，仍需校准测点偏差与热滞后。</p>
<h2>后续验证顺序</h2>
${table(['步骤','停止条件与要记录的证据'],[
 ['01　无电首件','按 acceptance.csv 逐项测量。核对四孔、软垫、扣臂、线束、导音与包体寿命厚度。不能用平均间隙放行。'],
 ['02　限流台架','使用可吸流的浮地电池模拟器。确认充电终压与硬件禁充动作。逐路模拟探头异常，测量 LED 卸载和 USB 切换。'],
 ['03　合盖测温','壳材适用性、实包规格和台架均通过后，再测 25°C、35°C。记录板温、独立电芯热点、底面、功率和停灯余热，覆盖满电及不利装配。']
],'compact')}
${note('未解决的采购条件　·　<a href="https://www.ti.com/lit/ds/symlink/bq24074.pdf#page=13">BQ24074 终压高端</a>为 4.230 V，<a href="https://www.fpbattery.com/wp-content/uploads/2024/06/fpbattery-603450-3.7V-1000mAh-Lithium-Polymer-Battery-Specification.pdf#page=2">603450 参考保护板低端</a>为 4.225 V，极限可重叠 5 mV。电池尚未定型，不能用软件温控替代充电兼容性确认。')}
`,'固件验证与校准　·　VALIDATION-v0.6.10.md　·　probe_error.md　·　acceptance.csv'))
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Light Ring ${draft?'试排 ':''}v0.6.10 · 封闭底座、温控与装配检查</title><style>${css}</style></head><body>${pages.join('')}</body></html>`
fs.writeFileSync(htmlPath,html)
;(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-gpu']})
  try{
    const page=await browser.newPage({offline:true})
    page.setDefaultTimeout(90000)
    const requests=[]
    page.on('request',r=>{if(!r.url().startsWith('file:'))requests.push(r.url())})
    await page.emulateMedia({media:'print'})
    await page.goto(pathToFileURL(htmlPath).href)
    await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()))})
    const checks=await page.evaluate(()=>[...document.querySelectorAll('section')].map(s=>{
      const r=e=>e.getBoundingClientRect()
      const visible=[...s.querySelectorAll('article *')].filter(el=>!(el instanceof SVGElement)||el.tagName==='svg')
      const bottom=Math.max(...visible.map(el=>r(el).bottom))
      const space=r(s.querySelector('footer')).top-bottom
      const overflow=visible.filter(el=>r(el).right>r(s).right+0.3||r(el).left<r(s).left-0.3)
      return [Math.floor(space),overflow.length]
    }))
    console.log('Six sheets. Space above footer in px, horizontal overflow count',JSON.stringify(checks))
    assert.deepEqual(requests,[])
    assert.equal(checks.length,6)
    assert.ok(checks.every(([bottom,right])=>bottom>6&&!right),'Review PDF page fit.')
    const pdf=await page.pdf({preferCSSPageSize:true,printBackground:true,tagged:true,outline:true})
    const out=draft?path.join(tmp,'draft.pdf'):path.join(me,'inspection.pdf')
    fs.writeFileSync(out,pdf)
    console.log(path.basename(out),pdf.length,'bytes')
  } finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
