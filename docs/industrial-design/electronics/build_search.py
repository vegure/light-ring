#!/usr/bin/env python3
"""Build an offline BOM fragment from assembly D and enclosure/product/v0.6.10/production."""
import argparse
import csv
import json
import math
import os
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def require(test, message):
    if not test:
        raise ValueError(message)


def quantity(row, single, five):
    n = Decimal(row[single])
    require(n.is_finite() and n > 0 and Decimal(row[five]) == 5*n, f"单套与五套数量不符 {row}")
    if row.get("单位") == "µL":
        return float(n)
    require(n == int(n), f"零件数量须为整数 {row}")
    return int(n)


def compact(refs):
    runs = []
    for ref in refs:
        prefix, number = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
        value = int(number)
        if runs and runs[-1][0] == prefix and value == runs[-1][2]+1:
            runs[-1][2] = value
        else:
            runs.append([prefix, value, value])
    return "、".join(f"{k}{a}" + (f"–{k}{b}" if a != b else "") for k, a, b in runs)


def url(s):
    if s in ("../../../hardware/lceda/release/LightRing-v0.6.10-Gerber.zip",
             "../../../hardware/lceda/assembly/charge.md", "../../../hardware/lceda/assembly/rt2.md"):
        return s
    require(not s or (urlsplit(s).scheme == "https" and urlsplit(s).netloc), "无效资料链接 "+s)
    return s


def inventory(electronics, production):
    locations = records(electronics / "placements.csv")
    sites = {p["位号"]: p for p in locations}
    require(len(sites) == len(locations) == 250, "核对贴片位号或重复记录")
    require(Counter(p["面别"] for p in locations) == {"Top": 153, "Bottom": 97}, "核对正背面")
    categories = {"SMT":"贴片", "裸板":"裸板", "手装":"后焊", "自备":"另备", "待定":"另备",
                  "无线功能":"选配", "扬声器选配":"选配"}
    rows = []
    for r in records(electronics / "bom.csv"):
        group, name, mark = r["类别"], r["型号或物料"], r["位号或部位"]
        n = quantity(r, "一套净量", "五套净量")
        label = {"待定":"电池待定", "无线功能":"无线功能", "扬声器选配":"扬声器选配"}.get(group, "")
        item = dict(cat=categories[group], label=label, name=name, ref=mark,
                    qty=n, unit=r["单位"], note=r["说明"], maker=r["制造商"], code=r["立创编号"],
                    catalog=r["TDK目录号"], package=r["封装"], link=url(r["嘉立创SMT或资料链接"]),
                    vendor=url(r["LCSC链接"]))
        if group == "SMT":
            refs = mark.split(",")
            require(len(refs) == n and re.fullmatch(r"C\d+", item["code"]), "贴片数量或编号异常 "+name)
            item["ref"] = compact(refs)
            item["sites"] = []
            for ref in refs:
                p = sites.pop(ref)
                require([p[k] for k in ("完整型号","制造商","封装","立创编号","TDK目录号","LCSC链接","嘉立创SMT链接")]
                        == [item[k] for k in ("name","maker","package","code","catalog","vendor","link")], ref)
                require(quantity(p, "一套净量", "五套净量") == 1, ref)
                x,y,a = (float(p[k]) for k in ("X_mm","Y_mm","转角_deg"))
                require(math.hypot(x-100,y+100) <= 37 and math.isfinite(a), ref)
                item["sites"].append([ref, int(p["面别"] == "Bottom"), round(x,6), round(y,6), round(a,5),
                                      int(p["锡膏开口"]), p["EDA标值"]])
            top = sum(site[1] == 0 for site in item["sites"])
            require((top,n-top) == (int(r["正面位数"]),int(r["背面位数"])), name)
        rows.append(item)
    require(not sites, "坐标表中有未匹配的位号")
    # Assembly references in the enclosure BOM already exist in the electronics BOM.
    merged = {"四层 PCBA":"裸板", "保护板软包":"电池待定", "电池贴包测温":"探头"}
    for r in records(production.parent / "BOM.csv"):
        name, info = r["项目"], r["规格或文件"]
        if r["类别"] in ("SLA 正式件", "共用工装", "装配辅料"):
            continue
        n = quantity(r, "单套净用", "五套净用")
        if r["类别"] == "参照":
            key = merged.pop(name)
            if key == "探头":
                probes = [x for x in rows if x["cat"] == "后焊" and "电芯" in x["ref"]]
                require(n == 1 and len(probes) == 2, name)
            else:
                match, = (x for x in rows if x.get("label") == key or x["cat"] == key)
                require(match["qty"] == n, name)
                match["memo"] = info+"。"+r["验收要点"]
        else:
            rows.append(dict(cat="五金软料", name=name, ref=info, qty=n, unit=r["单位"],
                             note=r["验收要点"], link="v0.6.10/BOM.csv"))
    require(not merged, "未找到结构参照行")
    for r in records(production / "five.csv"):
        if r["分组"] == "合计":
            continue
        require(r["版本"] == "v0.6.10" and int(r["件数"]) == 5, "检查五套打印清单")
        rows.append(dict(cat="打印件", name=r["名称"], ref=r["文件名"], qty=int(r["件数"])//5,
                         unit="件", note=" · ".join([r["材料"],r["颜色"],r["可选后处理"]]),
                         memo="封闭版正式件，试片和共用工具另计。", link="v0.6.10/production/five.csv"))
    require(Counter(r["cat"] for r in rows) ==
            {"裸板":1,"贴片":46,"后焊":3,"另备":4,"选配":3,"打印件":5,"五金软料":10}, "检查分组与总数")
    # Show representative components first. Every remaining group follows its source order.
    order = ["PCB", "U6", "D101–D176", "U9", "RT2 U2 顶面 · J6/J7", "front.stl", "全牙黄铜半圆头内六角螺钉", "单节带保护板电池"]
    priority = {key:i for i,key in enumerate(order)}
    return sorted(rows, key=lambda r:min(priority.get(r["ref"],99),priority.get(r["name"],99)))


HTML = r'''<section id="bom" aria-label="交互物料清单">
<style>
#bom{
  --lr-ink:#102838;--lr-dim:#526169;--lr-teal:#00675f;--lr-paper:#fffefa;--lr-line:#d6dbd7;
  --lr-tint:#ecf4ef;--lr-base:#f6f5f0;--lr-mono:ui-monospace,"SFMono-Regular",Consolas,monospace;
  font:15px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
  font-variant-numeric:tabular-nums;color:var(--lr-ink);text-align:left;letter-spacing:normal;
  width:100%;max-width:1120px;min-width:0;margin-inline:auto;padding:0;scroll-margin-top:88px
}
#bom,#bom *{box-sizing:border-box}
#bom [hidden]{display:none!important}
#bom :is(input,select,button){color:inherit;background:none;min-width:0;box-shadow:none;border:none;font:inherit;letter-spacing:inherit;text-align:inherit;padding:0;margin:0;border-radius:0}
#bom :is(button,select,summary){cursor:pointer}
#bom a{color:var(--lr-teal);text-decoration:underline;text-underline-offset:3px;text-decoration-color:#93b5aa;overflow-wrap:anywhere}
#bom a:hover{color:#00413f;text-decoration-color:currentColor}
#bom :focus-visible{outline:3px solid #039b91;outline-offset:3px}
#bom .lrm-controls{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap}
#bom .lrm-search{display:flex;gap:10px;align-items:center;flex:1 1 260px;padding:0 12px;border:1px solid #9faca9;background:var(--lr-paper);border-radius:6px;min-width:0}
#bom .lrm-search:focus-within{border-color:var(--lr-teal);box-shadow:0 0 0 2px #b5d8ce}
#bom .lrm-search svg{width:20px;height:20px;flex:none;color:var(--lr-teal)}
#bom .lrm-search input{height:46px;font-size:16px;outline:none;width:100%;appearance:none}
#bom .lrm-search input::-webkit-search-cancel-button{display:none}
#bom .lrm-search input::placeholder{font-size:14px;color:#697476;opacity:1}
#bom .lrm-search button{flex:none;width:36px;text-align:right;color:var(--lr-teal);font-size:13px;white-space:nowrap;min-height:40px}
#bom .lrm-counts,#bom .lrm-group,#bom .lrm-filter,#bom .lrm-pages,#bom .lrm-side,#bom .lrm-actions,#bom .lrm-buttons{display:flex;align-items:center}
#bom .lrm-counts{gap:12px;font-size:14px;color:var(--lr-dim)}
#bom .lrm-group{border:1px solid #9faca9;border-radius:6px;padding:3px;background:var(--lr-paper)}
#bom .lrm-group button{padding:8px 20px;font-weight:600;min-height:38px;border-radius:4px;color:var(--lr-ink)}
#bom .lrm-group button[aria-pressed=true]{background:var(--lr-teal);color:white}
#bom .lrm-filter{gap:4px 18px;margin:12px 0 0;border-bottom:1px solid #bac6c2;flex-wrap:wrap}
#bom .lrm-filter button{min-height:44px;display:inline-flex;align-items:center;gap:6px;color:var(--lr-dim);font-size:14px;border-bottom:3px solid transparent}
#bom .lrm-filter button[aria-pressed=true]{font-weight:650;color:var(--lr-teal);border-bottom-color:currentColor}
#bom .lrm-filter button:hover{color:var(--lr-teal)}
#bom .lrm-filter small{font:12px var(--lr-mono);color:inherit}
#bom .lrm-mobile{display:none}
#bom .lrm-report{display:flex;align-items:baseline;justify-content:space-between;padding:13px 0;gap:6px 16px;font-size:13px;flex-wrap:wrap;color:var(--lr-dim)}
#bom .lrm-report strong{color:var(--lr-ink);font-size:14px}
#bom .lrm-report span{white-space:nowrap}
#bom .lrm-results{border-block:1px solid #8e9f9e;background:var(--lr-paper);scroll-margin-top:96px}
#bom .lrm-row{display:grid;grid-template-columns:80px minmax(0,1.5fr) minmax(0,1fr) 80px 160px 22px;gap:12px;align-items:center;line-height:1.45;padding:11px 15px;overflow-wrap:anywhere}
#bom .lrm-head{background:#e8ebe6;color:#46575e;font-size:13px;font-weight:600;padding-block:8px}
#bom .lrm-row>:nth-child(4){text-align:right}
#bom .lrm-row>:nth-child(5){padding-left:14px}
#bom .lrm-entry{margin:0;padding:0;border:0;border-bottom:1px solid var(--lr-line);border-radius:0;background:none}
#bom .lrm-entry:last-child{border-bottom:0}
#bom summary.lrm-row{list-style:none;background:none;color:inherit;font-weight:400;font-size:14px}
#bom summary.lrm-row::-webkit-details-marker{display:none}
#bom summary.lrm-row::marker{content:""}
#bom summary.lrm-row::after{display:none}
#bom summary.lrm-row:is(:hover,:focus-visible),#bom .lrm-entry[open] summary.lrm-row{background:var(--lr-tint)}
#bom .lrm-cat{font-size:13px;color:var(--lr-dim)}
#bom .lrm-name strong{display:block;font-weight:630;font-size:15px}
#bom .lrm-row small{display:block;color:var(--lr-dim);font-size:13px;font-weight:400;line-height:1.5;margin-top:3px}
#bom .lrm-row .lrm-warn{color:#8f450f}
#bom .lrm-num{white-space:nowrap;display:inline-flex;align-items:baseline;justify-content:flex-end;gap:4px;font-size:13px}
#bom .lrm-num b{font:600 18px var(--lr-mono)}
#bom .lrm-side{gap:4px 10px;flex-wrap:wrap;font-size:13px}
#bom .lrm-side a{font-weight:550}
#bom .lrm-plus{font-size:22px;display:block;text-align:center;font-weight:400;color:var(--lr-teal)}
#bom .lrm-plus::before{content:"+"}
#bom .lrm-entry[open] .lrm-plus::before{content:"−"}
#bom .lrm-entry[open] .lrm-cat{color:var(--lr-teal);font-weight:600}
#bom .lrm-focus{color:var(--lr-teal);font-weight:700}
#bom .lrm-detail{padding:12px 18px 16px;background:#f4f8f4;color:#27404a;font-size:14px;overflow-wrap:anywhere;line-height:1.65;box-shadow:inset 3px 0 var(--lr-teal)}
#bom .lrm-detail p{margin:0 0 5px;color:inherit;font:inherit;max-width:none;letter-spacing:normal}
#bom .lrm-detail p:last-child{margin:0}
#bom .lrm-locate{display:grid;gap:12px 24px;grid-template-columns:148px minmax(0,1fr) minmax(0,1fr);align-items:center}
#bom .lrm-map{display:block;width:100%;max-width:144px;height:auto;margin:0 auto}
#bom .lrm-text{font-size:13px;color:var(--lr-dim)}
#bom .lrm-detail select,#bom .lrm-mobile select{min-height:40px;max-width:100%;border:1px solid #93ada5;border-radius:4px;padding:5px 10px;background:var(--lr-paper);font-size:16px;font-weight:600}
#bom .lrm-detail select{margin:0 10px 6px 0}
#bom .lrm-pages{justify-content:space-between;font-size:13px;color:var(--lr-dim);padding:12px 0;gap:8px;flex-wrap:wrap}
#bom .lrm-buttons{gap:12px}
#bom .lrm-buttons button,#bom .lrm-reset{font-size:14px;color:var(--lr-teal);font-weight:600;border:1px solid #95b3ac;min-height:40px;border-radius:5px;padding:5px 12px;background:var(--lr-paper)}
#bom button:disabled{color:#727f80;opacity:.65;cursor:default}
#bom .lrm-empty{text-align:center;padding:26px 12px}
#bom .lrm-empty button{display:block;margin:12px auto 0}
#bom .lrm-actions{gap:6px 18px;flex-wrap:wrap;font-size:14px;margin-top:12px}
#bom .lrm-actions a{padding-block:5px}
#bom .lrm-actions a:last-child{margin-left:auto;font-weight:650}
#bom .lrm-note{font-size:13px;color:var(--lr-dim);margin:9px 0 0;max-width:none;line-height:1.6}
@media(max-width:940px){
 #bom .lrm-row{grid-template-columns:66px minmax(0,1.44fr) minmax(0,1fr) 69px 103px 20px;gap:8px;padding-inline:10px}
 #bom .lrm-row>:nth-child(5){padding-left:4px}
 #bom .lrm-filter{gap:0 12px}
 #bom .lrm-locate{gap:10px 18px;grid-template-columns:120px 1fr 1fr}
}
@media(max-width:760px){
 #bom .lrm-controls{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px}
 #bom .lrm-search{grid-column:1/-1}
 #bom .lrm-filter,#bom .lrm-counts>span,#bom .lrm-head{display:none}
 #bom .lrm-mobile{display:block;min-width:0}
 #bom .lrm-mobile select{width:100%;min-height:44px;font-size:15px}
 #bom .lrm-group button{padding:6px 14px}
 #bom .lrm-report{line-height:1.6;display:block}
 #bom .lrm-report>span{display:none}
 #bom summary.lrm-row{grid-template-columns:minmax(0,1fr) auto 20px;grid-template-areas:"cat num btn" "model model model" "ref ref ref" "link link link";gap:4px 8px;padding:11px 12px}
 #bom .lrm-cat{grid-area:cat;font-weight:600;color:var(--lr-teal)}
 #bom .lrm-name{grid-area:model}
 #bom .lrm-ref{grid-area:ref}
 #bom .lrm-row small{display:inline;margin:0}
 #bom .lrm-name small{display:block}
 #bom .lrm-ref small::before{content:" · "}
 #bom .lrm-num{grid-area:num}
 #bom .lrm-side{grid-area:link;padding-left:0!important;gap:2px 18px}
 #bom .lrm-side a{padding:5px 0;font-size:14px}
 #bom .lrm-plus{grid-area:btn;line-height:1}
 #bom .lrm-detail{padding:10px 12px 14px}
 #bom .lrm-locate{grid-template-columns:minmax(88px,32%) minmax(0,1fr);gap:10px 12px}
 #bom .lrm-caption{grid-column:1/-1}
 #bom .lrm-buttons{gap:8px}
 #bom .lrm-pages{justify-content:center}
 #bom .lrm-actions{display:grid;grid-template-columns:1fr 1fr;gap:3px 10px}
 #bom .lrm-actions a:last-child{margin-left:0;grid-column:1/-1}
}
@media(max-width:390px){
 #bom .lrm-group button{padding-inline:10px}
 #bom .lrm-actions a{font-size:13px}
 #bom .lrm-pages>span{width:100%;text-align:center}
 #bom .lrm-search input::placeholder{font-size:13px}
 #bom .lrm-detail{font-size:13px}
}
</style>
<div class="lrm-controls">
  <div class="lrm-search" role="search">
    <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8" cy="8" r="6" stroke="currentColor" fill="none" stroke-width="1.8"/><path d="M13 13L18 18" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>
    <input type="search" aria-label="查物料、位号、型号或立创编号" placeholder="查位号、型号、立创编号或零件名" autocomplete="off" spellcheck="false">
    <button type="button" hidden>清除</button>
  </div>
  <div class="lrm-mobile"><select aria-label="物料类别"></select></div>
  <div class="lrm-counts"><span>净用量</span><div class="lrm-group" role="group" aria-label="套数">
    <button type="button" data-kits="1" aria-pressed="true">1 套</button><button type="button" data-kits="5" aria-pressed="false">5 套</button>
  </div></div>
</div>
<div class="lrm-filter" role="group" aria-label="按类别筛选"></div>
<div class="lrm-report"><div aria-live="polite"></div><span>展开条目查看位号图或验料要求</span></div>
<div class="lrm-results">
  <div class="lrm-row lrm-head" aria-hidden="true"><span>类别</span><span>型号与名称</span><span>位号或规格</span><span>净用量</span><span>原始资料</span><span></span></div>
  <div class="lrm-list"></div>
</div>
<div class="lrm-pages">
  <span></span><div class="lrm-buttons"><button type="button">上一页</button><span></span><button type="button">下一页</button></div>
</div>
<noscript>本页需要 JavaScript 才能筛选。也可打开下方的四张 CSV 表。</noscript>
<div class="lrm-actions">
  <a download href="electronics/bom.csv">电子物料 CSV ↓</a>
  <a download href="electronics/placements.csv">贴装位号 CSV ↓</a>
  <a download href="v0.6.10/BOM.csv">结构件 CSV ↓</a>
  <a download href="v0.6.10/production/five.csv">五套打印件 CSV ↓</a>
  <a target="_blank" rel="noopener" href="electronics/README.md">电路与制造说明 ↗</a>
</div>
<p class="lrm-note">按物料整行显示净用量，已合并主板和电池的重复参照。选配件按启用该功能列量。未计损耗、工装与试片。电池型号待定，先用模拟器验证，严禁短接 J3 与 J5。</p>
<script>
(() => {
'use strict';
const root=document.getElementById('bom');
const pick=s=>root.querySelector(s), all=s=>Array.from(root.querySelectorAll(s));
const rows=__DATA__;
const input=pick('.lrm-search input'), clear=pick('.lrm-search button');
const list=pick('.lrm-list'), menu=pick('.lrm-mobile select'), pages=pick('.lrm-pages');
const [prev,next]=all('.lrm-buttons button'), report=pick('.lrm-report div');
const classes=['全部','贴片','后焊','裸板','打印件','五金软料','另备','选配'];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const norm=s=>String(s).normalize('NFKC').toUpperCase().replace(/×/g,'X').replace(/[Μµ]/g,'U').replace(/Ω/g,'').replace(/\s+/g,'');
const excluded=new Set('C5 C25 C30 C31 D2 Q4 R5 U10 U11'.split(' '));
const pageSize=8;
let group=classes[0], kits=1, page=0, hits=[], query='';
const data=rows.map((r,id)=>{
  const refs=r.sites?r.sites.map(s=>s[0]):(r.ref.match(/\b(?:RT|U|J)\d+\b/g)||[]);
  const search=[r.cat,r.label,r.name,r.maker,r.ref,r.package,r.code,r.catalog,r.note,r.memo,...refs];
  if(r.sites)search.push(...new Set(r.sites.map(s=>s[6])));
  return {...r,id,refs,text:norm(search.filter(Boolean).join('|'))};
});
const sets=new Map(classes.map(k=>[k,k===classes[0]?data:data.filter(r=>r.cat===k)]));
const patterns=classes.map(k=>[esc(k),sets.get(k).length]);
pick('.lrm-filter').innerHTML=patterns.map(([k,n])=>'<button type="button">'+k+' <small>'+n+'</small></button>').join('');
menu.innerHTML=patterns.map(([k,n])=>'<option value="'+k+'">'+k+' · '+n+'</option>').join('');
const filters=all('.lrm-filter button');
function score(row){
  if(!query)return 0;
  if(row.sites&&row.refs.includes(query))return 0;
  if(row.code===query||norm(row.name)===query||(row.catalog&&norm(row.catalog)===query))return 1;
  if(row.refs.includes(query))return row.cat==='另备'?3:2;
  if(excluded.has(query))return Infinity;
  if(row.text.includes(query))return 4;
  return Infinity;
}
function link(url,title){
  const target=url.startsWith('https:')?' target="_blank" rel="noopener noreferrer"':' download';
  return '<a href="'+esc(url)+'"'+target+'>'+esc(title)+'</a>';
}
function sitePanel(node,row,index){
  const [ref,back,x,y,angle,windows,value]=row.sites[index];
  // Same orientation as the released artwork. Flip X only for the back view.
  const focus=node.parentElement.querySelector('.lrm-focus');
  if(focus)focus.textContent=ref;
  const point=(a,b)=>[(a-100)*(back?-1:1),-(b+100)];
  const [u,v]=point(x,y);
  let dots='';
  for(const [,side,a,b] of row.sites){
    if(side!==back)continue;
    const [cx,cy]=point(a,b);
    dots+='<circle cx="'+cx+'" cy="'+cy+'" r="1.03" fill="#548d86"/>';
  }
  const options=row.sites.map(([id,side],i)=>'<option value="'+i+'"'+(index===i?' selected':'')+'>'+id+' · '+(side?'背面':'灯面')+'</option>').join('');
  const selector=row.sites.length===1?'<strong>'+ref+' · '+(back?'背面':'灯面')+'</strong>':
    '<select aria-label="定位同型号贴装位">'+options+'</select>';
  node.innerHTML='<svg class="lrm-map" viewBox="-43 -43 86 92" role="img" aria-label="'+ref+' 位号位置，USB-C 向下">'+
    '<circle r="37" stroke="#517278" stroke-width=".8" fill="#fffefa"/>'+
    '<g stroke="#d7e2dc" stroke-width=".5" fill="none"><circle r="28.5"/><circle r="13"/><path d="M-37 0H37M0-37V37"/></g>'+
    '<path d="M-5 37H5" stroke="#314c51" stroke-width="2.5"/>'+dots+
    '<circle cx="'+u+'" cy="'+v+'" r="3.3" stroke="#c14c20" stroke-width=".9" fill="none"/>'+
    '<circle cx="'+u+'" cy="'+v+'" r="1.18" fill="#c14c20" stroke="#fffefa" stroke-width=".35"/>'+
    '<text x="0" y="45" font-size="5.8" text-anchor="middle" fill="#36525c">USB-C</text></svg>'+
    '<div>'+selector+'<p>X '+x+' mm<br>Y '+y+' mm<br>转角 '+angle+'° · '+windows+' 个膏窗</p>'+
    '<p class="lrm-text">板心 (100, −100) mm</p></div>'+
    '<div class="lrm-caption"><p><b>'+esc(row.maker)+' · '+esc(row.package)+'</b></p>'+
    '<p>'+esc(row.note||value)+'</p>'+(row.catalog?'<p>TDK 目录号 '+esc(row.catalog)+'</p>':'')+
    '<p class="lrm-text">橙点为 '+ref+'，每板该位一件。'+(row.sites.some(s=>s[1]===back&&s[0]!==ref)?'青点表示同面同料。':'')+
    (back?'背视图已左右翻转，表中坐标仍用原始值。':'灯面朝上，USB-C 在下。')+'</p></div>';
  const select=node.querySelector('select');
  if(select)select.onchange=()=>{
    sitePanel(node,row,Number(select.value));
    node.querySelector('select').focus({preventScroll:true});
  };
}
function renderRow(r,auto){
  const el=document.createElement('details');
  el.className='lrm-entry';
  el.dataset.row=r.id;
  const exact=!!r.sites&&r.refs.includes(query);
  const ref=exact&&r.sites.length>1?'<b class="lrm-focus">'+query+'</b> · 同料 '+r.qty+' 位':esc(r.ref);
  const sub=r.sites?[r.maker,r.package].join(' · '):r.cat==='打印件'?r.note:r.maker||r.label;
  let note='';
  if(r.sites){
    const b=r.sites.filter(s=>s[1]).length;
    note=(r.qty>b?'灯面 '+(r.qty-b):'')+(b&&b<r.qty?' / ':'')+(b?'背面 '+b:'');
  }
  const source=r.code?link(r.vendor,r.code)+link(r.link,'SMT ↗'):
    link(r.link,r.link.startsWith('https:')?(r.cat==='裸板'?'Gerber ↗':'资料 ↗'):'原表 ↓');
  el.innerHTML='<summary class="lrm-row"><span class="lrm-cat">'+esc(r.cat)+'</span>'+
    '<span class="lrm-name"><strong>'+esc(r.name)+'</strong>'+(sub?'<small'+(r.label==='电池待定'?' class="lrm-warn"':'')+'>'+esc(sub)+'</small>':'')+'</span>'+
    '<span class="lrm-ref">'+ref+(note?'<small>'+note+'</small>':'')+'</span>'+
    '<span class="lrm-num"><b>'+r.qty*kits+'</b>'+esc(r.unit)+'</span>'+
    '<span class="lrm-side">'+source+'</span><span class="lrm-plus" aria-hidden="true"></span></summary>'+
    '<div class="lrm-detail'+(r.sites?' lrm-locate':'')+'"></div>';
  const panel=el.lastElementChild;
  if(r.sites)sitePanel(panel,r,exact?r.refs.indexOf(query):0);
  else panel.innerHTML='<p>'+esc(r.note)+'</p>'+(r.memo?'<p>'+esc(r.memo)+'</p>':'');
  el.open=auto;
  return el;
}
function draw(){
  const start=pageSize*page, shown=hits.slice(start,start+pageSize), n=hits.length;
  const stats=['贴片','后焊','打印件'].map((cat,i)=>{
    const count=hits.filter(r=>r.cat===cat).reduce((sum,r)=>sum+r.qty,0)*kits;
    return !count?'':count+[' 件贴片',' 只探头',' 件打印件'][i];
  }).filter(Boolean);
  report.innerHTML='<strong>匹配 '+n+' 项</strong> · '+kits+' 套'+(stats.length?'含 '+stats.join('、'):'净用量');
  list.replaceChildren();
  shown.forEach((r,i)=>list.appendChild(renderRow(r,!!query&&!page&&!i&&score(r)<=2)));
  if(!n){
    const somewhere=query&&data.some(r=>Number.isFinite(score(r)));
    const message=excluded.has(query)?query+' 是本版空贴位，无需备料。':
      somewhere?'当前分类没有匹配项。试试在全部类别中查找。':'未找到匹配项。可输入 U9、C1525 或「上盖」。';
    list.innerHTML='<div class="lrm-empty">'+esc(message)+'<button class="lrm-reset" type="button">'+
      (somewhere?'搜索全部类别':'重置筛选')+'</button></div>';
    pick('.lrm-reset').onclick=()=>{if(!somewhere)input.value='';apply(classes[0]);input.focus({preventScroll:true})};
  }
  pages.hidden=n<=pageSize;
  pick('.lrm-pages>span').textContent='显示 '+(start+1)+'–'+(start+shown.length)+' 项，共 '+n+' 项';
  pick('.lrm-buttons span').textContent=(page+1)+' / '+Math.ceil(n/pageSize);
  prev.disabled=page===0;
  next.disabled=start+pageSize>=n;
  pick('.lrm-head span:nth-child(4)').textContent=kits+' 套净量';
}
function apply(cat){
  group=cat;page=0;query=norm(input.value);
  clear.hidden=!input.value;
  filters.forEach((button,i)=>button.setAttribute('aria-pressed',String(classes[i]===group)));
  menu.value=group;
  hits=sets.get(group).filter(r=>Number.isFinite(score(r))).sort((a,b)=>score(a)-score(b));
  draw();
}
function turn(delta){
  page+=delta;draw();
  const target=pick('.lrm-results');
  if(target.getBoundingClientRect().top<0)target.scrollIntoView({block:'start'});
  pick('.lrm-entry summary')?.focus({preventScroll:true});
}
filters.forEach((button,i)=>button.onclick=()=>apply(classes[i]));
menu.onchange=()=>apply(menu.value);
all('.lrm-group button').forEach(button=>button.onclick=()=>{
  kits=Number(button.dataset.kits);
  for(const b of all('.lrm-group button'))b.setAttribute('aria-pressed',String(b===button));
  const open=all('.lrm-entry').map(e=>[e.open,e.querySelector('select')?.value]);
  draw();
  all('.lrm-entry').forEach((e,i)=>{
    const [expanded,site]=open[i];
    e.open=expanded;
    if(site!==undefined)sitePanel(e.lastElementChild,data[e.dataset.row],Number(site));
  });
});
input.oninput=()=>apply(group);
clear.onclick=()=>{input.value='';apply(group);input.focus({preventScroll:true})};
prev.onclick=()=>turn(-1);next.onclick=()=>turn(1);
apply(group);
})();
</script>
</section>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("electronics", "production", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    data = inventory(args.electronics, args.production)
    # Keep an offline export on the same branch as its source BOM.
    def local_link(path):
        return Path(os.path.relpath(path.resolve(), args.output.parent.resolve())).as_posix()

    for item in data:
        link = item.get("link", "")
        if link.startswith("../../../hardware/lceda/"):
            item["link"] = local_link(args.electronics / link)
        elif link.startswith("v0.6.10/"):
            item["link"] = local_link(args.production.parent / link.split("/", 1)[1])
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    fragment = HTML.replace("__DATA__", payload.replace("<", r"\u003c"))
    for name, folder in (("electronics", args.electronics), ("v0.6.10", args.production.parent)):
        fragment = fragment.replace('href="' + name + '/', 'href="' + local_link(folder) + '/')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(fragment + "\n", encoding="utf-8")
    print(f"{args.output} · {len(data)} 项 · {args.output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
