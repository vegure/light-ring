(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const db = JSON.parse($("payload").textContent);
  const modeMap = new Map(db.modes.map(v => [v.id, v]));
  const loads = new Map(db.scenarios.map(v => [v.id, v]));
  const states = {
    ambient:"三圈逐灯计算彩虹色。每秒刷新 50 次，一次要串行送出 76 × 24 位。",
    sound:"麦克风每 16 ms 产生 512 个样本。计算音量时用到双精度运算，任务与灯带刷新可能落在同一拍。",
    level:"读取惯性传感器，算出低侧角度并更新光点。放平后用绿色提示，主要负担在采样和灯带发送。",
    spin:"同一组倾角和角速度驱动逐灯光迹。C 运算事件多，但每个事件的代价不同。",
    compass:"在惯性测量之外，每秒还读 50 次磁场数据。校准与实际磁干扰需另测。",
    record:"麦克风采样、滤波、降采样和 μ-law 编码都在设备上完成。这一阶段的源运算数量最多。",
    wait:"语音网关负责生成回答。设备维持等待灯效，本模型按拍预留网络开销，不预测回答要等多久。",
    play:"设备把回复 PCM 分块转换为扬声器数据。可将 20 ms 一批的处理错开一拍，查看峰值如何变化。"
  };
  const url = new URL(location.href);
  const param = key => url.searchParams.get(key);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const limits = db.period_us;
  const fmt = (us, digits=3) => (us / 1000).toFixed(digits);
  const count = value => Math.round(value).toLocaleString("en-US");
  let app = modeMap.has(param("mode")) ? param("mode") : "ambient";
  let load = loads.has(param("load")) ? param("load") : "loaded";
  let phase = param("phase")==="10";
  let extra = Math.max(0,Math.min(5000,50*Math.round(Number(param("us"))/50))) || 0;
  let selected, frame = 0, timer = 0, framesRunning = !reduced;
  const activate = (id,key,value) => $(id).querySelectorAll("button").forEach(b =>
    b.setAttribute("aria-pressed",String(b.dataset[key]===value)));
  const bindGroup=(id,key,cb)=>$(id).addEventListener("click",ev=>{
    const item=ev.target.closest("button");
    if (item) cb(item.dataset[key]);
  });
  function remember(){
    url.searchParams.set("mode",app);
    url.searchParams.set("load",load);
    if (phase) url.searchParams.set("phase","10"); else url.searchParams.delete("phase");
    if (extra) url.searchParams.set("us",String(extra)); else url.searchParams.delete("us");
    url.hash = location.hash;
    if (location.protocol.startsWith("http")) history.replaceState(null,"",url);
  }

  function calculate(v, shifted=phase && v.id==="play"){
    const run = shifted ? db.offset : v;
    const peak = run.scenarios.find(s=>s.id===load);
    const raw = (shifted ? run.ticks_us : v.timeline)[load];
    const total = raw.map(t=>t+extra);
    let lag=0;
    const queued=total.map(t=>(lag=Math.max(0,lag+t-limits)));
    const misses=total.filter(t=>t>limits).length;
    return {v,peak,shifted,raw,total,queued,misses,
      queueMisses:queued.filter(t=>t>0).length,
      max:Math.max(...total),mean:peak.mean_us+extra,slack:limits-Math.max(...total)};
  }

  function meter(run){
    const {peak:p,v,slack,max,misses}=run;
    const s=loads.get(load);
    $("peak").textContent=fmt(max);
    $("slack").textContent=fmt(Math.abs(slack));
    $("leftName").textContent=slack<0?"峰值超时":"最小余量";
    $("status").classList.toggle("over",slack<0);
    $("miss").textContent=misses;
    $("miss").classList.toggle("over",misses>0);
    $("added").textContent="+"+fmt(extra,2)+" ms";
    $("budgetNote").textContent=extra ? `按单核 160 MHz 折算，每拍新增 ${count(extra*db.cpu_mhz)} 周期。` : "";
    $("cost").value=extra;
    $("cost").setAttribute("aria-valuetext",fmt(extra,2)+" 毫秒");
    $("align").hidden=app!=="play";
    $("shift").checked=phase;
    if(app==="play") $("phaseEffect").textContent = `同相 ${calculate(v,false).misses} 拍越限，错开后 ${calculate(v,true).misses} 拍`;
    $("story").textContent=states[app];
    const values=[
      ["硬件串行",p.floor_us,"#7af1cd"],["主任务",p.algorithm_us,"#94c9ff"],
      ["音频叠加",p.worker_us,"#c3abfc"],["其余预留",p.other_us,"#ffbc89"],
      ["追加",extra,"#f39eb5"]
    ];
    const scale=Math.max(limits,Math.ceil(max/2000)*2000);
    $("bar").innerHTML=values.filter(e=>e[1]).map(([name,x,c])=>
      `<span style="width:${x/scale*100}%;background:${c}" title="${name} ${fmt(x)} ms"></span>`).join("");
    $("bar").setAttribute("aria-label",values.map(([name,x])=>name+" "+fmt(x)+" 毫秒").join("，"));
    $("parts").innerHTML=values.filter(u=>u[1] || u[0]!=="追加").map(([name,x,c])=>
      `<span><i style="background:${c}"></i>${name} <b>${fmt(x)} ms</b></span>`).join("");
    $("deadline").style.left=limits/scale*100+"%";
    $("traceIntro").textContent=`${v.name} · ${s.label}。拖动图上的竖线查看各拍，绿色在预算内，橙色表示超过 10 ms。`;
    const radio=["wait","play"].includes(app)?s.radio_us:0;
    const event=v.io[p.peak_tick-1];
    const wire=event.led*db.led_us;
    const reset=event.led*db.reset_us;
    const bus=p.floor_us-db.cc_busy_us-wire-reset;
    $("sourceLine").textContent=`平均每拍记录 ${count(v.algorithm.main_ops)} 次主任务源运算，音频任务 ${count(v.algorithm.worker_ops)} 次。回放窗口起点 ${(v.start_ms/1000).toFixed(2)} s。若积压带到下一拍，${run.queueMisses} 拍将错过截止时间，最大滞后 ${fmt(Math.max(...run.queued))} ms。`;
    $("details").innerHTML=
      `<p>第 ${p.peak_tick} 拍，USB-C CC 恢复忙等 ${fmt(db.cc_busy_us)} ms，I²C 总线 ${fmt(bus,4)} ms，灯珠数据线 ${fmt(wire)} ms，复位忙等 ${fmt(reset)} ms。合计 ${fmt(p.floor_us,4)} ms，其中外设等待时还可能调度其他任务。</p>`+
      `<p>主任务 ${fmt(p.algorithm_us)} ms。音频任务总计 ${fmt(p.worker_full_us)} ms，假设其中 ${s.worker_share*100}% 与主任务争用时间，计入 ${fmt(p.worker_us)} ms。</p>`+
      `<p>其余预留包括 ${event.adc} 次 ADC 转换与校准摊销（每次 ${s.adc_us} µs）、后台 ${s.background_us} µs、无线 ${radio} µs。另加同步工作 ${extra} µs，合计 ${fmt(max)} ms。各项分别取整，末位可能有差异。</p>`;
    $("factors").textContent=`当前为${s.label}。每次整数标量事件按 ${s.cycles.scalar} 周期、单精度 ${s.cycles.float} 周期、双精度 ${s.cycles.double} 周期估算。音频任务按 ${s.worker_share*100}% 计入同核时间，等待和播放每拍另预留 ${s.radio_us} µs 无线时间。详细分类见模型方法。`;
  }

  function drawChart(run){
    const bound=Math.max(12000,Math.ceil(run.max/2000)*2000);
    $("ymax").textContent=fmt(bound,0)+" ms";
    $("guide").style.top=(1-limits/bound)*100+"%";
    let good="",over="";
    run.total.forEach((t,i)=>{
      const path="M"+(i*5+2.5)+" 144V"+(144-144*t/bound).toFixed(3);
      if(t<=limits) good+=path;
      else over+=path;
    });
    $("ticks").innerHTML=`<path d="${good}" stroke="#198577" stroke-width="3.5"/><path d="${over}" stroke="#c45126" stroke-width="3.5"/>`;
    cursor(run.peak.peak_tick);
  }

  function cursor(n){
    const {v,total,queued,shifted}=selected, j=n-1;
    const {led,mag,rx,adc}=v.io[j];
    const audioIndex=shifted ? (j+199)%200 : j;
    const tx=v.io[audioIndex].tx;
    const ops=v.events[j][0]+v.events[audioIndex][1];
    $("cursor").value=n;
    $("needle").style.left=(n-.5)/2+"%";
    $("tickValue").textContent=`第 ${n} 拍 · ${fmt(total[j])} ms · ${total[j]>limits?"越限":"预算内"}`;
    $("tickEvents").textContent=[led?"发送 LED":"不发 LED",mag?"读磁场":"",rx?"采样 "+rx+" × 16 ms":"",tx?"播放转换 "+tx+" × 5 ms":"",
      "ADC "+adc+" 次",count(ops)+" 次源运算"].filter(Boolean).join(" · ");
    $("tickLag").textContent="积压 "+fmt(queued[j])+" ms";
    $("cursor").setAttribute("aria-valuetext",$("tickValue").textContent+"，"+$("tickEvents").textContent);
  }

  function compare(all){
    const scale=Math.max(limits,Math.ceil(Math.max(...all.map(x=>x.max))/2000)*2000);
    $("comparisonLabel").textContent=loads.get(load).label+" · 追加 "+fmt(extra,2)+" ms · 播放"+(phase?"错开":"同相");
    $("rows").innerHTML=all.map(({v,max,mean,slack,misses})=>{
      const hot=slack<0;
      return `<tr class="${v.id===app?"active":""}"><td><button type="button" data-to="${v.id}">${v.name}</button></td>
        <td class="eventcol">${count(v.algorithm.total_ops)}</td><td class="avgcol">${fmt(mean)}</td>
        <td class="minibar"><div class="spark"><i style="left:${100*limits/scale}%"></i><div style="width:${max*100/scale}%;background:${hot?"#be5229":"#218576"}"></div></div></td>
        <td>${fmt(max)}</td><td class="${hot?"negative":""}">${fmt(slack)}</td><td class="${hot?"negative":""}">${misses}</td></tr>`;
    }).join("");
    $("results").querySelector(".minibar span").textContent="标线 10 ms";
    const tight=db.modes.slice(0,5).map(v=>v.scenarios[2].slack_us);
    const [record,wait,play]=db.modes.slice(5).map(v=>v.scenarios[2].misses);
    $("finding").textContent=`单独看高开销、无追加任务的基准，五种本地玩法均未越限。音乐律动最紧一拍只剩 ${fmt(Math.min(...tight))} ms。录音、等待与播放分别有 ${record}、${wait}、${play} 拍越限。只把播放处理移后 10 ms，总工作量不变，播放越限减少到 ${db.offset.scenarios[2].misses} 拍。这个结果反映任务重叠的影响，实际丢帧率要上板测量。`;
  }

  function memory(key){
    const b=db.memory.profiles[key];
    activate("profiles","build",key);
    const graph=(label,used,cap)=>`<div class="indicator"><span>${label}</span><span><strong>${count(used)}</strong> / ${count(cap)} B</span></div><div class="memline"><span style="width:${used*100/cap}%"></span></div>`;
    const rest=b.diram_free_bytes-b.task_stack_request_bytes-b.dma_payload_bytes;
    $("memdata").innerHTML=graph("应用镜像",b.app_bytes,b.app_partition_bytes)+
      graph("静态 DIRAM",b.diram_used_bytes,b.diram_total_bytes)+
      `<p class="muted">应用分区剩 ${count(b.app_free_bytes)} B。共享内存静态余量 ${count(b.diram_free_bytes)} B，扣除应用栈 ${count(b.task_stack_request_bytes)} B 和 DMA 载荷 ${count(b.dma_payload_bytes)} B，估算还剩 <strong>${count(rest)} B</strong>，仍需负担系统和驱动。实际可用堆待测。</p>`;
  }

  // Coordinates follow ring.c, counter-clockwise from the right when facing the LEDs.
  const pins=[];
  for(const ring of db.rgb.rings) for(let i=0;i<ring.count;i++){
    const a=(ring.angle_deg+ring.step_deg*i)*Math.PI/180;
    pins.push([ring.radius_mm*4.77*Math.cos(a),-ring.radius_mm*4.77*Math.sin(a)]);
  }
  function lamp(canvas,rgb,toy=false){
    const g=canvas.getContext("2d");
    const scale=canvas.width/440;
    g.setTransform(scale,0,0,scale,canvas.width/2,canvas.width/2);
    g.clearRect(-220,-220,440,440);
    function disc(x,y,r,fill,line,width=1){
      g.beginPath();g.arc(x,y,r,0,Math.PI*2);
      if(fill){g.fillStyle=fill;g.fill();}
      if(line){g.lineWidth=width;g.strokeStyle=line;g.stroke();}
    }
    const material=g.createLinearGradient(-115,-190,145,160);
    material.addColorStop(0,"#203b48");
    material.addColorStop(.55,"#0a202c");
    material.addColorStop(1,"#06131d");
    disc(0,5,195,"#040e16","#233d49",1);
    disc(0,0,195,material,"#3a596a",1.5);
    disc(0,0,188,"#0b1c27","#35505b",1);
    for(let i=0;i<120;i++){
      g.save();g.rotate(i*Math.PI/60);
      g.fillStyle=i%10?"#365661":"#81a2ae";
      g.fillRect(-.55,-191,1.1,i%10?3:7);g.restore();
    }
    for (const boundary of [70,114,162]) disc(0,0,boundary,null,"#193341",24);
    const points=[];
    rgb.forEach((raw,i)=>{
      const [x,y]=pins[i], level=Math.max(...raw);
      disc(x,y,8,"#203e4d","#30525f");
      if(!level) return;
      const c=raw.map(q=>Math.round(Math.min(255,255*Math.pow(q/Math.max(42,level),.74)*Math.min(1,level/12))));
      const color=c.join(",");
      const blur=g.createRadialGradient(x,y,0,x,y,32);
      blur.addColorStop(0,"rgba("+color+",.75)");
      blur.addColorStop(.38,"rgba("+color+",.37)");
      blur.addColorStop(1,"rgba("+color+",0)");
      g.globalCompositeOperation="lighter";
      disc(x,y,32,blur);
      g.globalCompositeOperation="source-over";
      points.push([x,y,color]);
    });
    for(const [x,y,c] of points) disc(x,y,toy?10:8.2,"rgb("+c+")","rgba(255,255,255,.42)",1.4);
    disc(0,2,46,"#06131c");disc(0,0,45,material,"#436776",1.3);
    if(!toy){
      g.font="600 20px -apple-system, sans-serif";g.textAlign="center";g.fillStyle="#d3e8ef";
      g.fillText("50",0,2);
      g.font="12px ui-monospace,monospace";g.fillStyle="#a0bfcd";g.fillText("Hz",0,19);
      disc(0,203,3,"#7693a0");
    }
  }
  function light(){
    lamp($("ring"),db.rgb.frames[app][frame]);
    $("ring").setAttribute("aria-label",modeMap.get(app).name+"，76 颗 LED，固件 RGB 回放");
  }
  function animate(on){
    framesRunning=on;
    clearInterval(timer);
    $("animate").textContent=on?"暂停":"播放";
    if(on&&!document.hidden) timer=setInterval(()=>{
      frame=(frame+1)%db.rgb.frames[app].length;light();
    },db.rgb.interval_ms);
  }
  function render(){
    activate("modes","mode",app);
    activate("loads","load",load);
    const all=db.modes.map(v=>calculate(v));
    selected=all.find(x=>x.v.id===app);
    meter(selected);compare(all);drawChart(selected);light();remember();
  }
  function choose(k,jump){
    if(jump && location.hash && location.protocol.startsWith("http")) history.replaceState(null,"",location.href.split("#")[0]);
    app=k;frame=0;render();
    if(jump){
      $("experiment").scrollIntoView({block:"start"});
      document.querySelector('[data-mode="'+app+'"]').focus({preventScroll:true});
    }
  }
  bindGroup("modes","mode",k=>choose(k,false));
  bindGroup("loads","load",k=>{load=k;render();});
  bindGroup("profiles","build",memory);
  bindGroup("rows","to",k=>choose(k,true));
  $("shift").addEventListener("change",ev=>{phase=ev.target.checked;render();});
  $("cost").addEventListener("input",ev=>{extra=Number(ev.target.value);render();});
  $("cursor").addEventListener("input",ev=>{cursor(Number(ev.target.value));});
  $("locate").addEventListener("click",()=>{cursor(selected.peak.peak_tick);$("cursor").focus({preventScroll:true});});
  $("testPhase").addEventListener("click",()=>{load="stress";phase=true;extra=0;choose("play",true);});
  $("reset").addEventListener("click",()=>{load="loaded";phase=false;extra=0;choose("ambient",false);});
  $("animate").addEventListener("click",()=>animate(!framesRunning));
  document.addEventListener("visibilitychange",()=>animate(framesRunning));
  $("exceptions").innerHTML=db.stress.map(v=>`<li>${v.label}约 ${fmt(v.us)} ms，参考窗口 ${fmt(v.limit_us,0)} ms，余量 ${fmt(v.slack_us)} ms。${v.note}</li>`).join("");
  render();animate(framesRunning);memory("voice");

  // Standalone browser concept, deliberately isolated from the measured build and replay.
  let active=false, goal=9, start=0, position=0, next=0;
  const step=60;
  const distance=(a,b)=>Math.min((a-b+36)%36,(b-a+36)%36);
  function gameFrame(){
    const rgb=Array.from({length:76},()=>[0,0,0]);
    for(let i=0;i<36;i++)if(distance(i,goal)<=1)rgb[i]=[128,70,8];
    rgb[(position+34)%36]=[0,10,11];
    rgb[(position+35)%36]=[0,29,24];
    rgb[position]=[28,125,104];
    lamp($("trial"),rgb,true);
  }
  function spin(){
    if(!active) return;
    const elapsed=performance.now()-start;
    position=Math.floor(elapsed/step)%36;
    gameFrame();
    next=setTimeout(spin,step-elapsed%step+1);
  }
  $("toy").addEventListener("click",()=>{
    if(active){
      clearTimeout(next);
      active=false;
      position=Math.floor((performance.now()-start)/step)%36;
      const error=distance(goal,position);
      $("toyInfo").textContent=(error<=1?"命中！":"差 "+(error-1)+" 格到达目标区。")+" 再来一次，寻找琥珀色目标。";
      $("hit").textContent="再来";$("toy").setAttribute("aria-label","重新挑战");
      gameFrame();
    }else{
      goal=7+Math.floor(Math.random()*23);
      $("hit").textContent="截停";$("toy").setAttribute("aria-label","截停光点");
      $("toyInfo").textContent="光点进入目标时再按一次";
      active=true;start=performance.now();spin();
    }
  });
  gameFrame();
})();
