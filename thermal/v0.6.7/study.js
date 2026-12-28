/* Standalone study viewer. A heatmap is a stored field, never an interpolation in time. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const many = q => Array.from(document.querySelectorAll(q));
  const params = new URL(location.href).searchParams;
  const layers = {
    pcb:'PCB · 四层最高温', cell:'电芯 · 三层最高温',
    front:'上盖外表面', front_in:'上盖内表面', upper:'隔光上环', baffle:'隔光下架',
    L1:'L1 · 灯珠侧', L2:'L2 · 内层', L3:'L3 · 内层', L4:'L4 · 器件侧',
    skinA:'电芯 · 朝板表层', core:'电芯 · 中心层', skinB:'电芯 · 朝壳表层', pcm:'电池保护板',
    rear_in:'底座内表面', rear:'底座外表面'
  };
  const traces = {
    pcb_C:['主板最高温'], cell_C:['电芯最高温'],surface_C:['可触面最高温'],U2_C:['U2 封装'],
    led_C:['LED 封装最高温'], RT1_C:['RT1 热节点'], RT2_C:['RT2 热节点'],
    core_C:['电芯中心层'], front_C:['上盖外表面'], rear_C:['底座外表面'], pcm_C:['电池保护板'],
    heat_W:['总发热功率','W',1,3], rgb_mA:['RGB 电流','mA',1,1], usb_mA:['USB 输入','mA',1,1],
    ibat_mA:['电池电流','mA',1,1], soc_pct:['估算剩余电量','%',1,2],
    flow_L_min:['槽口风量','mL/min',1000,3],vent_W:['换气散热','mW',1000,3],
  };
  Object.entries(layers).forEach(([k,n]) => { traces[k+'_C'] ??= [n]; });
  const sides = ['closed','vent'];
  const colors = ['#ffd38b','#67e5c1'];
  const palette = ['#233975','#22699b','#188eaa','#38b8b6','#a8dec6','#fff0a2','#feb859','#f56c45','#cf3452','#892557'];
  const lut = Array.from({length:256},(_,t)=>{
    const k=t/255*(palette.length-1), i=Math.min(palette.length-2,Math.floor(k));
    return [1,3,5].map(offset=>{
      const channel=j=>parseInt(palette[j].slice(offset,offset+2),16);
      return Math.round(channel(i)+(channel(i+1)-channel(i))*(k-i));
    });
  });
  document.querySelector('.spectrum').style.background='linear-gradient(90deg,'+palette.join(',')+')';
  const clamp = (v,lo,hi) => Math.min(hi,Math.max(lo,v));
  const pad = n => String(Math.floor(n)).padStart(2,'0');
  const stamp = s => pad(s/60)+':'+pad(s%60);
  const temp = n => Number.isFinite(n) ? n.toFixed(2) : '—';
  const sign = (n,places=3) => (Math.abs(n)<0.5*10**(-places)?'':n>0?'+':'−') + Math.abs(n).toFixed(places);
  const stopTime = row => Math.min(row.cell_40_s??Infinity,row.surface_40_s??Infinity);
  const stopText = t => isFinite(t)?stamp(t):'—';
  const option = (id,name) => new Option(name,id);
  function pressed(group,key,value) {
    many('#'+group+' button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset[key]===value)));
  }
  function current(el,on) {
    if(on) el.setAttribute('aria-current','true'); else el.removeAttribute('aria-current');
  }
  function address(values,anchor) {
    const u=new URL(location.href);
    for(const [k,v] of Object.entries(values)) if(v==null)u.searchParams.delete(k);else u.searchParams.set(k,v);
    if(anchor) u.hash=anchor;
    if(u.href!==location.href) history.replaceState(null,'',u);
  }
  function navigate(id) {
    document.getElementById(id)?.scrollIntoView({block:'start'});
  }
  const posture = p=>p==='standing'?'standing':'flat';
  let study, pair, sums, spec, heatmaps, chartArea, sample, timer, request, frame=0, cursor=null, pinned=null;
  let showDifference=params.get('curve')==='delta';
  let pose=posture(params.get('pose')), range=params.get('range')==='local'?'local':'fixed';
  const now = () => pair.common[frame];
  const rowsFor = (id,p) => sides.map(v=>study.sums.find(r=>r.case===id&&r.pose===p&&r.variant===v));
  const nearest = (seconds) => pair.common.reduce((a,t,i)=>Math.abs(t-seconds)<Math.abs(pair.common[a]-seconds)?i:a,0);
  const mapURL = () => address({case:spec.id,pose,layer:$('layer').value,t:pinned??now(),range:range==='local'?range:null,
    curve:showDifference?'delta':null,plot:$('plotKey').value==='pcb_C'?null:$('plotKey').value},'#lab');

  function field(record,key,t) {
    const i=record.times.indexOf(t);
    const keys = ({pcb:['L1','L2','L3','L4'],cell:['skinA','core','skinB']})[key] || [key];
    const data=record.at(keys[0],i);
    for (const other of keys.slice(1)) {
      const more=record.at(other,i);
      for(let j=0;j<data.length;j++) if(!Number.isFinite(data[j])||more[j]>data[j]) data[j]=more[j];
    }
    let max=-Infinity, min=Infinity, hot=0;
    for(let j=0;j<data.length;j++) {
      if(data[j]>max){max=data[j];hot=j;}
      if(data[j]<min)min=data[j];
    }
    return {data,max,min,hot,value:record.trace[key+'_C'][t]};
  }
  const raster=document.createElement('canvas');
  raster.width=raster.height=84;
  const rasterCtx=raster.getContext('2d');
  const pixels=rasterCtx.createImageData(84,84);
  const border=21, span=600-2*border;
  function draw(canvas,f,lo,hi) {
    const c=canvas.getContext('2d');
    c.clearRect(0,0,600,600);
    c.lineWidth=1.4;
    c.strokeStyle='#375565';
    c.beginPath();c.arc(300,300,span/2+3,0,Math.PI*2);c.stroke();
    for(let k=0;k<60;k++) {
      c.save();c.translate(300,300);c.rotate(k*Math.PI/30);
      c.beginPath();c.moveTo(0,span/2+7);c.lineTo(0,span/2+(k%5?11:17));c.stroke();c.restore();
    }
    for(let i=0;i<f.data.length;i++) {
      const t=f.data[i], at=((83-Math.floor(i/84))*84+i%84)*4;
      if(!Number.isFinite(t)) {pixels.data[at+3]=0;continue;}
      const col=lut[clamp(Math.round((t-lo)/(hi-lo)*255),0,255)];
      pixels.data[at]=col[0];pixels.data[at+1]=col[1];pixels.data[at+2]=col[2];pixels.data[at+3]=255;
    }
    rasterCtx.putImageData(pixels,0,0);
    c.imageSmoothingEnabled=false;
    c.drawImage(raster,border,border,span,span);
    c.fillStyle='#b9d5df';c.fillRect(285,587,30,7);
    function mark(i,cross) {
      const x=border+(i%84+.5)*span/84, y=border+(83.5-Math.floor(i/84))*span/84;
      c.beginPath();
      if(cross){c.moveTo(x-13,y);c.lineTo(x+13,y);c.moveTo(x,y-13);c.lineTo(x,y+13);}
      else c.arc(x,y,12,0,Math.PI*2);
      c.strokeStyle='#10202b';c.lineWidth=6;c.stroke();
      c.strokeStyle=cross?'#fff':'#9effe1';c.lineWidth=2.8;c.stroke();
    }
    if(f.max-f.min>.005)mark(f.hot,true);
    if(sample!=null)mark(sample,false);
  }
  function paint() {
    const a=Math.min(...heatmaps.map(f=>f.min)), b=Math.max(...heatmaps.map(f=>f.max));
    const lo=range==='fixed'?25:Math.floor(a);
    const hi=range==='fixed'?55:Math.max(lo+1,Math.ceil(b));
    $('low').textContent=lo+' °C';$('high').textContent=hi+' °C';
    heatmaps.forEach((f,i)=>{
      const k=i?'B':'A';
      draw($('field'+k),f,lo,hi);
      $('map'+k).textContent=temp(f.value)+' °C';
    });
    $('clearProbe').hidden=sample==null;
    $('probe').textContent=sample==null?'点击取样 · 十字标出该层热点 · 空白处无该层节点':
      '格心 ('+(sample%84-41.5)+', '+(Math.floor(sample/84)-41.5)+') mm　封闭 '+temp(heatmaps[0].data[sample])+'　通风 '+temp(heatmaps[1].data[sample])+' °C';
  }
  for(const canvas of [$('fieldA'),$('fieldB')]) {
    canvas.onclick=e=>{
      if(!pair)return;
      const r=canvas.getBoundingClientRect();
      const coord=v=>clamp(Math.floor((v*600-border)*84/span),0,83);
      sample=coord((e.clientX-r.left)/r.width)+84*(83-coord((e.clientY-r.top)/r.height));
      paint();
    };
    canvas.onkeydown=e=>{
      if(!pair)return;
      const d=({ArrowUp:[0,1],ArrowDown:[0,-1],ArrowLeft:[-1,0],ArrowRight:[1,0]})[e.key];
      if(!d)return;
      e.preventDefault();
      const v=sample??42*84+42;
      sample=clamp(v%84+d[0],0,83)+84*clamp(Math.floor(v/84)+d[1],0,83);paint();
    };
  }
  $('clearProbe').onclick=()=>{sample=null;if(pair)paint();};

  function render(i,update=true) {
    if(!pair)return;
    frame=clamp(i,0,pair.common.length-1);
    const t=now(), key=$('layer').value;
    heatmaps=sides.map(v=>field(pair[v],key,t));
    paint();
    const diff=heatmaps[1].value-heatmaps[0].value;
    $('layerName').textContent=layers[key];
    $('nowDelta').textContent=sign(diff);
    $('nowDelta').parentElement.classList.toggle('warmer',diff>=.0005);
    const body=$('therms');body.replaceChildren();
    for(const [name,k,d] of [['主板 °C','pcb_C',2],['电芯 °C','cell_C',2],['可触面 °C','surface_C',2],
        ['U2 封装 °C','U2_C',2],['RGB 电流 mA','rgb_mA',1],['发热 W','heat_W',3]]) {
      const row=body.insertRow();row.insertCell().textContent=name;
      for(const v of sides) row.insertCell().textContent=pair[v].trace[k][t].toFixed(d);
    }
    const halt=sums.map(stopTime), first=Math.min(...halt);
    $('halt').classList.toggle('hot',t>=first);
    $('halt').textContent=t>=first?'已到首轮台架停止线。此后仅作风险推演。':
      isFinite(first)?'电芯或可触面将在 '+stamp(first)+' 首次到 40 °C。':
      '本时段电芯和可触面均未达 40 °C。仍需实测。';
    $('time').value=frame;$('time').setAttribute('aria-valuetext',t+' 秒');
    $('prev').disabled=frame===0;$('next').disabled=frame===pair.common.length-1;
    $('clock').textContent=stamp(t);
    many('#stamps button').forEach(b=>current(b,+b.dataset.frame===frame));
    drawChart();
    if(update)mapURL();
  }
  function pause() {
    if(timer)clearInterval(timer);
    timer=null;$('play').textContent='▶';
    $('play').title='播放温度变化';$('play').setAttribute('aria-label',$('play').title);
  }
  function scrub(i) {
    pause();cursor=null;pinned=null;
    render(i);
  }
  function pinSecond(second, update=true) {
    if(!pair)return;
    pause();cursor=null;
    const t=clamp(Math.round(second),0,pair.closed.seconds);
    const i=nearest(t);
    pinned=t===pair.common[i]?null:t;
    render(i,update);
  }
  function peakShortcuts() {
    const k=$('plotKey').value;
    const [,unit='°C',factor=1,places=2]=traces[k];
    $('peaksName').textContent='定位全程峰值';
    sides.forEach((side,j)=>{
      const history=pair[side].trace[k];
      // All plotted factors are positive. Preserve the first peak second.
      const value=Math.max(...history), t=history.indexOf(value);
      const b=$(j?'peakVent':'peakClosed');
      b.textContent=(j?'通风 ':'封闭 ')+stamp(t)+'  ·  '+(value*factor).toFixed(places)+' '+unit;
      b.onclick=()=>pinSecond(t);
    });
  }
  $('play').onclick=()=>{
    if(!pair)return;
    if(timer){pause();mapURL();return;}
    cursor=null;pinned=null;
    if(frame===pair.common.length-1)render(0);
    $('play').textContent='Ⅱ';$('play').title='暂停回放';$('play').setAttribute('aria-label',$('play').title);
    timer=setInterval(()=>{
      render(frame+1,false);
      if(frame>=pair.common.length-1){pause();mapURL();}
    },195);
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&timer){pause();mapURL();}});
  $('prev').onclick=()=>scrub(frame-1);
  $('next').onclick=()=>scrub(frame+1);
  $('time').oninput=()=>scrub(+$('time').value);
  $('layer').onchange=()=>{sample=null;render(frame);};
  many('#scale button').forEach(b=>b.onclick=()=>{
    range=b.dataset.range;pressed('scale','range',range);
    if(pair){paint();mapURL();}
  });
  function makeMarks() {
    const target=pair.closed.seconds>1800?[0,300,600,1800,3600]:[0,60,300,600,1800];
    $('stamps').replaceChildren();
    for(const i of new Set(target.map(nearest))) {
      const b=document.createElement('button');
      b.type='button';b.textContent=stamp(pair.common[i]);b.dataset.frame=i;b.onclick=()=>scrub(i);
      $('stamps').append(b);
    }
  }

  function drawChart() {
    if(!pair)return;
    const graph=$('chart'),box=graph.getBoundingClientRect(), w=box.width,h=box.height;
    if(w<60||h<40)return;
    const dpi=clamp(window.devicePixelRatio||1,1,2);
    if(graph.width!==Math.round(w*dpi)||graph.height!==Math.round(h*dpi)) {
      graph.width=Math.round(w*dpi);graph.height=Math.round(h*dpi);
    }
    const ctx=graph.getContext('2d');
    ctx.setTransform(dpi,0,0,dpi,0,0);ctx.clearRect(0,0,w,h);
    const yKey=$('plotKey').value;
    const [,unit='°C',mul=1,places=2]=traces[yKey];
    const records=sides.map(v=>pair[v].trace[yKey]);
    const series=showDifference ? [records[1].map((v,i)=>v-records[0][i])] : records;
    const tone=showDifference?['#a0d9ff']:colors;
    const min=mul*Math.min(...series.map(a=>Math.min(...a))), max=mul*Math.max(...series.map(a=>Math.max(...a)));
    const stepGuess=Math.max((max-min)/4,10**-(showDifference?5:places));
    const stepBase=10**Math.floor(Math.log10(stepGuess));
    const delta=[1,2,2.5,5,10].find(z=>z*stepBase>=stepGuess)*stepBase;
    const lo=Math.floor(min/delta)*delta, hi=Math.max(lo+delta,Math.ceil(max/delta)*delta);
    const end=pair.closed.seconds, sec=cursor??pinned??now();
    const left=showDifference?69:52, right=w-22, top=18, bottom=h-30;
    const x=t=>left+(right-left)*t/end, y=v=>bottom-(bottom-top)*(v-lo)/(hi-lo);
    chartArea={left,right,end};
    function line(x0,y0,x1,y1,color,width=1,dashes=[]) {
      ctx.beginPath();ctx.moveTo(x0,y0);ctx.lineTo(x1,y1);
      ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dashes);ctx.stroke();
    }
    ctx.font='12px Menlo,Consolas,monospace';ctx.fillStyle='#b3cbd6';ctx.textAlign='right';ctx.textBaseline='middle';
    const count=Math.round((hi-lo)/delta);
    for(let i=0;i<=count;i++) {
      const v=lo+i*delta;
      line(left,y(v),right,y(v),showDifference&&Math.abs(v)<1e-9?'#a7bcc7':'#294251');
      ctx.fillText(String(+v.toFixed(5)),left-9,y(v));
    }
    ctx.textAlign='center';
    const divisions=w<520?3:6;
    for(let i=0;i<=divisions;i++){
      const v=i*end/divisions;
      ctx.fillText(stamp(v),x(v),bottom+17);
    }
    if(!showDifference&&['surface_C','cell_C','core_C','skinA_C','skinB_C','rear_C','front_C'].includes(yKey)&&lo<=40&&40<=hi) {
      line(left,y(40),right,y(40),'#f5a16f',1,[5,4]);
    }
    ctx.save();ctx.beginPath();ctx.rect(left-2,top-3,right-left+5,bottom-top+6);ctx.clip();
    series.forEach((s,j)=>{
      ctx.beginPath();ctx.moveTo(left,y(s[0]*mul));
      for(let i=1;i<=end;i++)ctx.lineTo(x(i),y(s[i]*mul));
      ctx.setLineDash(j?[7,4]:[]);ctx.lineWidth=j?2.25:2.75;ctx.strokeStyle=tone[j];ctx.stroke();
    });
    ctx.restore();
    if(sec!==now())line(x(now()),top,x(now()),bottom,'#66828f',1,[3,4]);
    line(x(sec),top,x(sec),bottom,'#dbe8e9',1);
    const v=records.map(s=>s[sec]*mul);
    series.forEach((s,i)=>{
      const value=s[sec]*mul;
      ctx.beginPath();ctx.arc(x(sec),y(value),i?3.8:6.7,0,2*Math.PI);
      ctx.fillStyle=tone[i];ctx.fill();
    });
    $('plotUnits').textContent=unit+' · 分:秒';
    $('pinned').hidden=pinned==null;
    if(pinned!=null) {
      $('pinned').textContent='曲线定位 '+stamp(pinned)+' · 最近共同热图 '+stamp(now())+'。'+
        traces[yKey][0]+'（封闭 / 通风）在定位时刻为 '+
        records.map(s=>(s[pinned]*mul).toFixed(places)).join(' / ')+' '+unit+'。';
    }
    $('syncRead').textContent=stamp(sec)+'　封闭 '+v[0].toFixed(places)+'　通风 '+v[1].toFixed(places)+'　Δ '+sign(v[1]-v[0],Math.max(places,showDifference?5:3));
  }
  function chartLegend() {
    $('dualLabel').hidden=showDifference;
    $('deltaLabel').hidden=!showDifference;
    pressed('plotMode','chart',showDifference?'delta':'both');
    $('chartTip').textContent=showDifference?'差值按同一秒计算，含两版控制动作错开的影响。':'悬停或用方向键逐秒查看，点击或按回车跳到最近的共同快照。';
  }
  chartLegend();
  many('#plotMode button').forEach(b=>b.onclick=()=>{
    showDifference=b.dataset.chart==='delta';chartLegend();drawChart();if(pair)mapURL();
  });
  $('chart').onkeydown=e=>{
    if(!pair)return;
    const t=cursor??pinned??now(), step=e.shiftKey?30:1;
    const keys={ArrowLeft:t-step,ArrowRight:t+step,Home:0,End:pair.closed.seconds};
    if(e.key==='Enter'){e.preventDefault();pinSecond(t);return;}
    if(e.key==='Escape'){cursor=null;drawChart();return;}
    if(!Object.prototype.hasOwnProperty.call(keys,e.key))return;
    e.preventDefault();cursor=clamp(keys[e.key],0,pair.closed.seconds);drawChart();
  };
  function secAt(e){
    const {left,right,end}=chartArea;
    return Math.round(clamp((e.clientX-$('chart').getBoundingClientRect().left-left)/(right-left),0,1)*end);
  }
  $('chart').onpointermove=e=>{if(!pair||!chartArea||e.pointerType==='touch')return;cursor=secAt(e);drawChart();};
  $('chart').onpointerleave=()=>{cursor=null;drawChart();};
  $('chart').onclick=e=>{
    if(!pair||!chartArea)return;
    const sec=secAt(e);
    pinSecond(sec);
  };
  $('plotKey').onchange=()=>{cursor=null;if(pair){peakShortcuts();drawChart();mapURL();}};
  new ResizeObserver(()=>drawChart()).observe($('chart'));
  $('csv').onclick=()=>{
    if(!pair)return;
    const fields=Object.keys(pair.closed.trace).filter(k=>k!=='t_s'), labels=['t_s'];
    for(const side of sides)for(const k of fields)labels.push(side+'_'+k);
    const data=[labels.join(',')];
    for(let t=0;t<=pair.closed.seconds;t++) {
      const row=[t];
      for(const v of sides) for(const k of fields)row.push(pair[v].trace[k][t]);
      data.push(row.join(','));
    }
    const link=document.createElement('a');
    const url=URL.createObjectURL(new Blob([data.join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));
    link.href=url;link.download='LightRing-0.6.7-'+spec.id+'-'+pose+'.csv';link.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  };
  function status(text,fail=false) {
    $('viewStatus').querySelector('span').textContent=text;
    $('retry').hidden=!fail;
    $('workspace').setAttribute('aria-busy',String(!pair&&!fail));
    for(const key of ['play','time','prev','next','csv'])$(key).disabled=!pair;
    document.querySelector('.visual').inert=!pair;
    document.querySelector('.timeline').inert=!pair;
    document.querySelector('.visual').hidden=fail;
    document.querySelector('.timeline').hidden=fail;
  }
  async function choose(id,p,second=Infinity,push=true) {
    if(!study)return;
    const selected=study.cases.find(c=>c.id===id);
    if(!selected)return;
    request?.abort();request=new AbortController();
    const {signal}=request;
    $('case').value=id;
    pose=posture(p);
    pressed('pose','pose',pose);
    pause();cursor=null;pinned=null;sample=null;pair=null;
    $('pinned').hidden=true;
    status('读取两款底座 · '+selected.title+'…');
    try {
      const r=await LRField.load(id,pose,signal);
      if(signal.aborted)return;
      if(!r.common.length)throw Error('缺少同一时刻的对照数据');
      spec=selected;pair=r;sums=rowsFor(id,pose);
      $('time').max=r.common.length-1;
      const pos=pose==='flat'?'灯面向上，底座架空':'竖放悬空，USB-C 向下';
      status([spec.ambient+' °C 环境',spec.soc+'% 初始电量',pos,r.common.length+' 个共同快照'].join(' · '));
      $('condition').textContent=spec.note+' RGB 电流不含灯珠静耗。';
      makeMarks();
      peakShortcuts();
      pinSecond(Number.isFinite(second)?second:pair.closed.seconds,push);
    } catch(error) {
      if(signal.aborted)return;
      pair=null;
      status('热场未能载入。'+error.message+'。也可查看下方工况表。',true);
      $('retry').onclick=()=>choose(id,pose,second,push);
    }
  }
  function setPose(p) {
    const t=pair?(pinned??now()):Infinity;
    catalog(p);flow(p);
    choose($('case').value,p,t);
  }
  many('#pose button').forEach(b=>b.onclick=()=>{if(study)setPose(b.dataset.pose);});
  $('case').onchange=()=>choose($('case').value,pose);
  function jump(id,p,key,sec) {
    $('layer').value=key;
    $('plotKey').value=id==='corner'?'U2_C':key+'_C';
    showDifference=id==='usb';chartLegend();
    catalog(p);flow(p);
    choose(id,p,sec);navigate('lab');
  }
  function catalog(p) {
    pressed('gridpose','table',p);
    const table=$('matrix');table.replaceChildren();
    for(const c of study.cases) {
      const rows=rowsFor(c.id,p), stops=rows.map(stopTime);
      const tr=table.insertRow();
      if(stops.some(Number.isFinite))tr.className='risk';
      const title=document.createElement('th');title.scope='row';tr.append(title);
      const b=document.createElement('button');b.textContent=c.title+' ↑';b.dataset.id=c.id;b.title=c.note;
      b.onclick=()=>jump(c.id,p,'pcb',rows[1].pcb_s);title.append(b);
      tr.insertCell().textContent=c.ambient+'° / '+rows[0].seconds/60+' min';
      for(const k of ['pcb_C','cell_C','surface_C']) for(const s of rows)tr.insertCell().textContent=temp(s[k]);
      stops.forEach(s=>{tr.insertCell().textContent=stopText(s);});
    }
  }
  function flow(p) {
    pressed('flowPose','air',p);
    const entries=study.sens.filter(k=>k.case==='medium'&&k.pose===p&&k.grid===84&&k.dt_s===1&&k.seconds===1800&&k.label==='base');
    const closed=entries.find(k=>k.variant==='closed');
    const lookup=mode=>entries.find(k=>k.variant==='vent'&&k.flow===mode);
    const shut=lookup('none'), open=lookup('duct'), ideal=lookup('ideal');
    $('flowTitle').textContent='开口高度差 '+(p==='flat'?'3.10':'44.99')+' mm';
    $('flowDetails').textContent='气路峰值流量 '+open.peak_flow_mL_min.toFixed(2)+' mL/min。半小时内，换气带走 '+open.vent_J.toFixed(3)+' J，约占 '+Math.round(open.heat_J)+' J 总发热量的 '+(100*open.vent_J/open.heat_J).toFixed(4)+'%。';
    $('onlyFlow').textContent=(shut.pcb_C-open.pcb_C).toFixed(5);
    $('flowBody').replaceChildren();
    for(const [label,k] of [['封闭底座',closed],['通风底座 · 关气流',shut],['通风底座 · 开气流',open],['无黏性阻力',ideal]]) {
      const row=$('flowBody').insertRow();
      row.insertCell().textContent=label;
      for(const key of ['pcb_C','cell_C'])row.insertCell().textContent=k[key].toFixed(5);
    }
    $('effect').textContent='只看气流，电芯峰值降低 '+(shut.cell_C-open.cell_C).toFixed(5)+' °C。若把底座也换掉，电芯峰值差扩大至 '+(closed.cell_C-open.cell_C).toFixed(3)+' °C。';
    $('fixedDown').href=p==='flat'?'fixed-medium.csv':'fixed-standing-medium.csv';
  }
  function comparison() {
    many('#gridpose button').forEach(b=>b.onclick=()=>catalog(b.dataset.table));
    many('#flowPose button').forEach(b=>b.onclick=()=>flow(b.dataset.air));
    many('[data-open]').forEach(b=>b.onclick=()=>{
      const d=b.dataset;
      const t=d.pos?+d.pos:rowsFor(d.open,d.posejump)[1].U2_s;
      jump(d.open,d.posejump,d.layer,t);
    });
    catalog(pose);flow(pose);
  }


  function chapterMenu() {
    const video=$('movie'),toc=$('toc');
    const chapters=study.chapters;
    let active=-1;
    function highlight(i) {
      if(i===active)return;
      active=i;
      Array.from(toc.children).forEach((b,j)=>current(b,j===i));
      const b=toc.children[i], y=b.getBoundingClientRect().top-toc.getBoundingClientRect().top;
      if(y+b.offsetHeight>toc.clientHeight||y<0)toc.scrollTop+=y-toc.clientHeight*.35;
    }
    function sync() {
      const t=video.currentTime;
      let index=chapters.length-1;
      while(index>0&&chapters[index].start>t+.001)--index;
      const c=chapters[index],elapsed=t-c.start;
      const phrase=c.lines.find(r=>r.start<=elapsed&&elapsed<r.end);
      highlight(index);
      $('sub').textContent=phrase?phrase.text:pad(index+1)+'　'+c.phase+' · '+c.label;
    }
    function cue(i,play) {
      const start=chapters[i].start;
      highlight(i);
      if(start>0&&video.preload==='none')video.preload='metadata';
      video.currentTime=start;
      if(play) {
        address({chapter:i+1},'#film');
        video.play().catch(()=>{$('sub').textContent='请选择画面上的播放按钮继续。';});
      }
    }
    chapters.forEach((c,i)=>{
      const b=document.createElement('button'),at=document.createElement('span');
      at.textContent=stamp(c.start);b.title='第 '+(i+1)+' 章 · '+c.phase;
      b.append(at,document.createTextNode(c.label));b.dataset.chapter=String(i+1);
      b.onclick=()=>cue(i,true);toc.append(b);
    });
    video.addEventListener('play',()=>{if(timer)pause();});
    for(const name of ['timeupdate','seeked','loadedmetadata','ended'])video.addEventListener(name,sync);
    const n=Number(params.get('chapter'));
    if(Number.isInteger(n)&&n>0&&n<=chapters.length&&location.hash==='#film')cue(n-1,false);
    else highlight(0);
  }
  const nav=many('header nav a');
  function markNav() {
    const position=window.innerHeight*.3;
    let i=0;
    nav.forEach((a,j)=>{if($(a.hash.slice(1)).getBoundingClientRect().top<=position)i=j;});
    nav.forEach((a,j)=>current(a,i===j));
  }
  window.addEventListener('scroll',markNav,{passive:true});
  const rootAnchor=location.hash.slice(1), startY=scrollY;
  async function init() {
    try {
      const response=await fetch('study.json');
      if(!response.ok)throw Error('HTTP '+response.status);
      study=await response.json();
      comparison();chapterMenu();
      const groups=new Map();
      $('case').replaceChildren();
      for(const c of study.cases) {
        if(!groups.has(c.group)){
          const group=document.createElement('optgroup');group.label=c.group;
          groups.set(c.group,group);$('case').append(group);
        }
        groups.get(c.group).append(option(c.id,c.title));
      }
      for(const [k,v] of Object.entries(layers))$('layer').append(option(k,v));
      for(const [k,v] of Object.entries(traces))$('plotKey').append(option(k,v[0]));
      if(Object.prototype.hasOwnProperty.call(layers,params.get('layer')))$('layer').value=params.get('layer');
      if(Object.prototype.hasOwnProperty.call(traces,params.get('plot')))$('plotKey').value=params.get('plot');
      pressed('scale','range',range);
      const id=study.cases.find(c=>c.id===params.get('case'))?.id||'medium';
      const t=params.has('t')?Number(params.get('t')):Infinity;
      const preserve=() => {
        if(rootAnchor && $(rootAnchor)&&location.hash==='#'+rootAnchor)navigate(rootAnchor);
        markNav();
      };
      const initY=scrollY;
      const task=choose(id,pose,t,false);
      if(startY===0||initY===startY)preserve();
      const top=$(rootAnchor)?.getBoundingClientRect().top;
      await task;
      if(top!=null&&Math.abs(top-$(rootAnchor).getBoundingClientRect().top)<150) preserve();
    } catch(error) {
      status('无法载入工况表。请重试，或直接下载 CSV。',true);
      $('retry').onclick=()=>location.reload();
      console.error(error);
    }
  }
  init();
})();
