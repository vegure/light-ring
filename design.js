'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const plates = {
    layers: ['exploded','explode','进入交互爆炸图','通风版整机分解图','沿轴向拉开各层，配色用于区分零件。603450 为参考包络，实物待定。'],
    baffle: ['overview','fit','拖动上下隔光环','四颗螺钉锁下架、四片压垫托上环的对应剖面','按压垫和螺钉所在的方位剖开。橙色上环支在四个软垫上。'],
    fit: ['sections','root','查看弹臂根部','卡扣根部、螺母窝与隔光槽剖面','单臂应变来自平面应力模型，拆装耐久性仍需用样件验证。']
  };
  document.querySelectorAll('[data-plate]').forEach(button => {
    button.onclick = () => {
      const id = button.dataset.plate;
      const [name, link, action, alt, note] = plates[id];
      const img = byId('plate-image');
      img.src = 'media/' + name + '.png';
      img.alt = alt;
      img.dataset.state = id;
      byId('detail').href = byId('full-plate').href = img.src;
      byId('plate-note').textContent = note;
      byId('scene').href = 'v0.6.7/#' + link;
      byId('scene').textContent = action + ' ↗';
      document.querySelectorAll('[data-plate]').forEach(b =>
        b.setAttribute('aria-pressed', String(button === b)));
    };
  });
  const promo = byId('promo');
  const start = byId('start-film');
  promo.controls = false;
  start.hidden = false;
  function showPlayer() {
    promo.controls = true;
    start.hidden = true;
  }
  start.onclick = () => {
    showPlayer();
    promo.play().catch(() => promo.focus());
  };
  promo.addEventListener('play', showPlayer);
  document.querySelectorAll('[data-seek]').forEach(b => {
    b.onclick = () => {
      showPlayer();
      const jump = () => { promo.currentTime = Number(b.dataset.seek); };
      if (promo.readyState >= 1) jump();
      else promo.addEventListener('loadedmetadata', jump, {once:true});
      promo.play().catch(() => promo.focus());
    };
  });
  const portrait = byId('short-film');
  const shortVideo = portrait.querySelector('video');
  if (typeof portrait.showModal === 'function') {
    byId('play-short').onclick = e => {
      e.preventDefault();
      portrait.showModal();
      shortVideo.play().catch(() => shortVideo.focus());
    };
    portrait.querySelector('button').onclick = () => portrait.close();
    portrait.addEventListener('close', () => shortVideo.pause());
  }
  for (const player of document.querySelectorAll('video')) {
    player.addEventListener('play', () => {
      for (const other of document.querySelectorAll('video'))
        if (other !== player && !other.paused) other.pause();
    });
  }
  const movie = document.querySelector('details.movie');
  movie.addEventListener('toggle', () => {
    const video = movie.querySelector('video');
    if (!movie.open) video.pause();
    else if (video.paused && !video.readyState) video.preload = 'metadata';
  });
  document.addEventListener('play', e => {
    if (e.target instanceof HTMLVideoElement)
      document.querySelectorAll('video').forEach(v => {
        if(v !== e.target && !v.paused) v.pause();
      });
  }, true);

  const values = JSON.parse(byId('quote-data').textContent);
  const hours = byId('hours'), batch = byId('batch');
  function calculate() {
    const id = batch.value, time = hours.value;
    const chosen = values[id === 'five' && time === '72' ? 'fast' : id];
    const amount = chosen.prices[time].toFixed(2);
    const single = id === 'one' || id === 'five';
    byId('price').textContent = '¥' + amount;
    byId('quote-scope').textContent = batch.selectedOptions[0].text + ' · ' +
      chosen.rows.length + ' 款 ' + chosen.count + ' 件';
    byId('quote-body').textContent = single ?
      '每套 ¥' + (chosen.prices[time] / (id === 'five' ? 5 : 1)).toFixed(2) :
      (id === 'tools' ? '含一组共用工装' :
      '含一组共用工装与 ' + (id === 'all' || id === 'pilot' ? 9 : 3) + ' 件试片');
    const evidence = byId('evidence');
    evidence.href = 'v0.6.7/production/' + chosen.screenshot;
    const detailed = String(chosen.hours) === time;
    evidence.textContent = detailed ? '核对原始截图 ↗' : '查看各档总价截图 ↗';
    byId('row-caption').textContent = detailed ? time+' 小时档逐件明细' :
      time+' 小时档仅记录整组总价，以下列出数量';
    const body = byId('items');
    body.replaceChildren();
    for (const [part,material,qty,price,total] of chosen.rows) {
      const row = body.insertRow();
      for (const text of [part,material,qty,detailed ? price.toFixed(2) : '—',detailed ? total.toFixed(2) : '—'])
        row.insertCell().textContent = text;
    }
  }
  hours.onchange = batch.onchange = calculate;
  calculate();
  const anchors = Array.from(document.querySelectorAll('.mast nav a'));
  const chapters = anchors.map(a => byId(a.hash.slice(1) === 'bom' ? 'materials' : a.hash.slice(1)));
  let selected = -1, pending = false;
  function indicate() {
    pending = false;
    const margin = document.querySelector('.mast').getBoundingClientRect().height + 50;
    let n = 0;
    chapters.forEach((c,i) => {if(c.getBoundingClientRect().top <= margin) n=i;});
    if (window.scrollY + innerHeight >= document.documentElement.scrollHeight - 6) n = chapters.length-1;
    if (n === selected) return;
    selected = n;
    anchors.forEach((link,i) => {
      if (i===n) link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    });
    const nav = anchors[n].parentNode, r = nav.getBoundingClientRect(), s = anchors[n].getBoundingClientRect();
    if (s.right>r.right-10 || s.left<r.left+10) nav.scrollLeft += (s.left+s.right-r.left-r.right)*0.5;
  }
  for(const ev of ['scroll','resize','load','pageshow']) window.addEventListener(ev, () => {
    if(!pending){pending=true;requestAnimationFrame(indicate);}
  }, {passive:true});
  indicate();
})();
