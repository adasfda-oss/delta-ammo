#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 data/ammo_history.csv 渲染成一张可交互的曲线图

用法:
    python3 build_chart.py                # 输出到 docs/index.html
    python3 build_chart.py 路径.html      # 输出到指定路径

生成的是单文件网页，不依赖任何外部资源，本地双击也能看。
"""

import os
import sys
import csv
import json
from collections import OrderedDict

BASE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE, "data", "ammo_history.csv")
_DEFAULT_OUT = os.path.join(BASE, "docs", "index.html")
OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else _DEFAULT_OUT


def load():
    if not os.path.exists(CSV_PATH):
        return [], {}
    rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8")))
    if not rows:
        return [], {}

    # 时间轴（15 分钟一档）
    stamps = sorted({(r["date"], r["slot"]) for r in rows})
    hours = ["%s %s" % (d[5:], s) for d, s in stamps]
    idx = {s: i for i, s in enumerate(stamps)}

    series = OrderedDict()
    for r in rows:
        pid = r["id"]
        if pid not in series:
            series[pid] = {
                "name": r["name"], "grade": int(r["grade"] or 0),
                "v": [None] * len(stamps),
            }
        try:
            series[pid]["v"][idx[(r["date"], r["slot"])]] = int(r["price"])
        except (ValueError, KeyError):
            pass
    return hours, series


def build():
    hours, series = load()
    if not hours:
        html = "<!doctype html><meta charset='utf-8'><body style='font:16px sans-serif;padding:40px'>" \
               "还没有数据。先跑 <code>python3 collect.py</code>，攒够 2 个小时以上再来。</body>"
        open(OUT_PATH, "w", encoding="utf-8").write(html)
        print("无数据，已生成提示页")
        return

    # 计算每条的波动幅度，用于默认排序/选中
    stats = []
    for pid, s in series.items():
        vals = [v for v in s["v"] if v is not None]
        if len(vals) < 2:
            stats.append({"id": pid, "name": s["name"], "grade": s["grade"],
                          "lo": vals[0] if vals else 0, "hi": vals[0] if vals else 0,
                          "chg": 0.0, "n": len(vals)})
            continue
        chg = (vals[-1] / vals[0] - 1) * 100 if vals[0] else 0.0
        stats.append({"id": pid, "name": s["name"], "grade": s["grade"],
                      "lo": min(vals), "hi": max(vals), "chg": chg, "n": len(vals)})

    stats.sort(key=lambda x: -abs(x["chg"]))
    default_on = [s["id"] for s in stats[:5]]

    payload = {
        "hours": hours,
        "series": {pid: {"name": s["name"], "grade": s["grade"], "v": s["v"]}
                   for pid, s in series.items()},
        "list": stats,
        "defaultOn": default_on,
    }

    html = TEMPLATE.replace("__DATA__", json.dumps(payload, ensure_ascii=False))
    _out_dir = os.path.dirname(OUT_PATH)
    if _out_dir:
        os.makedirs(_out_dir, exist_ok=True)
    open(OUT_PATH, "w", encoding="utf-8").write(html)
    print("已生成 %s（%d 个时间点 × %d 个弹种）" % (OUT_PATH, len(hours), len(stats)))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>三角洲子弹价格曲线</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:#f5f6f8;color:#1a1d21;font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1150px;margin:0 auto;padding:20px 14px 50px}
h1{font-size:19px;margin:0 0 4px}
.meta{color:#6b7280;font-size:12px;margin-bottom:16px}
.layout{display:grid;grid-template-columns:250px 1fr;gap:14px;align-items:start}
@media(max-width:820px){.layout{grid-template-columns:1fr}}
.panel{background:#fff;border:1px solid #e6e8ec;border-radius:10px}
.side{padding:12px;max-height:640px;display:flex;flex-direction:column}
.side h2{font-size:12px;margin:0 0 8px;color:#4b5563;font-weight:650}
#q{width:100%;padding:7px 10px;border:1px solid #dfe3e8;border-radius:6px;font-size:13px;margin-bottom:8px;outline:none}
#q:focus{border-color:#7aa7d9}
.list{overflow:auto;flex:1;margin:-2px}
.it{display:flex;align-items:center;gap:7px;padding:5px 6px;border-radius:5px;cursor:pointer;font-size:12.5px}
.it:hover{background:#f6f8fa}
.it input{margin:0;accent-color:#2b6cb0}
.it .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.it .ch{font-variant-numeric:tabular-nums;font-size:11.5px;min-width:46px;text-align:right}
.up{color:#d92b2b}.dn{color:#0a9d5c}.fl{color:#98a0aa}
.main{padding:14px}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
.tab{padding:5px 12px;border:1px solid #dfe3e8;background:#fff;border-radius:6px;font-size:12.5px;cursor:pointer;color:#4b5563}
.tab.on{background:#2b6cb0;border-color:#2b6cb0;color:#fff}
.hint{color:#9ca3af;font-size:11.5px;margin-left:auto}
#chart{width:100%;height:auto;display:block;touch-action:pan-y}
.empty{color:#9ca3af;text-align:center;padding:80px 20px;font-size:13px}
.legend{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px;font-size:12px}
.lg{display:flex;align-items:center;gap:5px;color:#4b5563}
.lg i{width:12px;height:3px;border-radius:2px;display:block}
.nav a{display:inline-block;font-size:12px;color:#5b6b7f;background:#fff;
  border:1px solid #e6e8ec;border-radius:99px;padding:3px 11px;text-decoration:none}
.nav a:hover{border-color:#c9ced6;color:#16181d}
.tip{position:fixed;pointer-events:none;background:#1f2937;color:#fff;font-size:11.5px;
  padding:5px 8px;border-radius:5px;opacity:0;transition:opacity .1s;white-space:nowrap;z-index:9}
</style></head><body><div class="wrap">
<h1>三角洲行动 · 子弹交易行价格曲线</h1>
<div class="meta" id="meta"></div>
<div class="nav"><a href="./report.html">看 8 天行情复盘：日内节律与涨跌榜 →</a></div>
<div class="layout">
  <div class="panel side">
    <h2>选择弹种（按波动排序）</h2>
    <input id="q" placeholder="搜索…">
    <div class="list" id="list"></div>
  </div>
  <div class="panel main">
    <div class="bar">
      <button class="tab on" data-m="abs">绝对价格</button>
      <button class="tab" data-m="rel">涨跌幅 %</button>
      <button class="tab" data-m="norm">归一化</button>
      <span class="hint" id="hint"></span>
    </div>
    <svg id="chart" viewBox="0 0 900 400" preserveAspectRatio="xMidYMid meet"></svg>
    <div class="legend" id="legend"></div>
  </div>
</div>
<div class="tip" id="tip"></div>
</div>
<script>
const D = __DATA__;
const C = ['#2b6cb0','#d97706','#0a9d5c','#b83280','#6b46c1','#dc2626','#0891b2','#65a30d','#c2410c','#7c3aed'];
const sel = new Set(D.defaultOn);
let mode = 'abs';

document.getElementById('meta').textContent =
  `时间点 ${D.hours.length} 个（${D.hours[0]} → ${D.hours[D.hours.length-1]}）· 弹种 ${D.list.length} · 每 15 分钟一档，再攒 ${Math.max(0,672-D.hours.length)} 档满 7 天`;

const listEl = document.getElementById('list');
function renderList(kw=''){
  listEl.innerHTML = '';
  D.list.filter(s => !kw || s.name.toLowerCase().includes(kw)).forEach(s => {
    const d = document.createElement('div');
    d.className = 'it';
    const c = s.chg > 0.05 ? 'up' : s.chg < -0.05 ? 'dn' : 'fl';
    d.innerHTML = `<input type="checkbox" ${sel.has(s.id)?'checked':''}>
      <span class="nm">${s.name}</span>
      <span class="ch ${c}">${s.chg>0?'+':''}${s.chg.toFixed(1)}%</span>`;
    d.onclick = e => {
      if (e.target.tagName !== 'INPUT') { e.preventDefault(); }
      if (sel.has(s.id)) sel.delete(s.id); else if (sel.size < 10) sel.add(s.id);
      renderList(document.getElementById('q').value.toLowerCase());
      draw();
    };
    listEl.appendChild(d);
  });
}

function draw(){
  const svg = document.getElementById('chart');
  const W=900,H=400,ml=52,mr=16,mt=16,mb=34;
  const iw=W-ml-mr, ih=H-mt-mb;
  const ids = [...sel].filter(id => D.series[id]);
  document.getElementById('legend').innerHTML = ids.map((id,i)=>
    `<span class="lg"><i style="background:${C[i%C.length]}"></i>${D.series[id].name}</span>`).join('');

  if(!ids.length){ svg.innerHTML = `<text x="${W/2}" y="${H/2}" text-anchor="middle" fill="#9ca3af" font-size="13">左侧勾选弹种</text>`; return; }
  if(D.hours.length < 2){ svg.innerHTML = `<text x="${W/2}" y="${H/2}" text-anchor="middle" fill="#9ca3af" font-size="13">目前只有 1 个时间点，等下一个 15 分钟档的数据就能成线</text>`; return; }

  let vals = [];
  ids.forEach(id => D.series[id].v.forEach(v => { if(v!==null) vals.push(v); }));
  if(!vals.length){ svg.innerHTML=''; return; }

  let data = ids.map(id => {
    const raw = D.series[id].v;
    if(mode==='abs') return {id, p: raw};
    const base = raw.find(v=>v!==null) || 1;
    if(mode==='rel') return {id, p: raw.map(v=> v===null?null:(v/base-1)*100)};
    const mn = Math.min(...raw.filter(v=>v!==null)), mx = Math.max(...raw.filter(v=>v!==null));
    const sp = (mx-mn)||1;
    return {id, p: raw.map(v=> v===null?null:(v-mn)/sp)};
  });

  let all = [];
  data.forEach(d => d.p.forEach(v=>{ if(v!==null) all.push(v); }));
  let lo = Math.min(...all), hi = Math.max(...all);
  if(lo===hi){ lo-=1; hi+=1; }
  const pad=(hi-lo)*0.12; lo-=pad; hi+=pad;

  const X = i => ml + iw * (i/(D.hours.length-1));
  const Y = v => mt + ih * (1 - (v-lo)/(hi-lo));

  let s = '';
  // 网格 + Y 轴
  for(let g=0; g<=4; g++){
    const v = lo + (hi-lo)*g/4, y = Y(v);
    s += `<line x1="${ml}" y1="${y}" x2="${W-mr}" y2="${y}" stroke="#eef1f4" stroke-width="1"/>`;
    const lab = mode==='abs' ? Math.round(v).toLocaleString()
              : mode==='rel' ? v.toFixed(0)+'%' : v.toFixed(2);
    s += `<text x="${ml-8}" y="${y+4}" text-anchor="end" fill="#98a0aa" font-size="10.5">${lab}</text>`;
  }
  // X 轴刻度
  const step = Math.max(1, Math.ceil(D.hours.length/6));
  for(let i=0;i<D.hours.length;i+=step){
    s += `<text x="${X(i)}" y="${H-12}" text-anchor="middle" fill="#98a0aa" font-size="10">${D.hours[i]}</text>`;
  }

  data.forEach((d,di)=>{
    const col = C[di%C.length];
    let path='', started=false;
    d.p.forEach((v,i)=>{
      if(v===null){ started=false; return; }
      path += (started?'L':'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1) + ' ';
      started=true;
    });
    s += `<path d="${path}" fill="none" stroke="${col}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`;
    if(D.hours.length <= 220){       // 点太密就不画点，避免手机卡顿
      d.p.forEach((v,i)=>{
        if(v===null) return;
        s += `<circle cx="${X(i)}" cy="${Y(v)}" r="2.4" fill="#fff" stroke="${col}" stroke-width="1.4"/>`;
      });
    }
  });
  svg.innerHTML = s;
  window.__pts = {data, X, Y, ml, iw};
}

// hover
const tip = document.getElementById('tip');
const svgEl = document.getElementById('chart');
svgEl.addEventListener('mousemove', ev=>{
  const p = window.__pts; if(!p) return;
  const r = svgEl.getBoundingClientRect();
  const x = (ev.clientX - r.left) / r.width * 900;
  let i = Math.round((x - p.ml)/p.iw*(D.hours.length-1));
  if(i<0||i>=D.hours.length){ tip.style.opacity=0; return; }
  let txt = D.hours[i];
  p.data.forEach((d,di)=>{
    const v = d.p[i]; if(v===null) return;
    const show = mode==='abs' ? Math.round(v).toLocaleString()
               : mode==='rel' ? v.toFixed(1)+'%' : v.toFixed(2);
    txt += `<br><span style="color:${C[di%C.length]}">■</span> ${D.series[d.id].name}: ${show}`;
  });
  tip.innerHTML = txt;
  tip.style.left = (ev.clientX+14)+'px';
  tip.style.top = (ev.clientY+14)+'px';
  tip.style.opacity = 1;
});
svgEl.addEventListener('mouseleave', ()=> tip.style.opacity=0);

document.querySelectorAll('.tab').forEach(b=>{
  b.onclick = ()=>{
    document.querySelectorAll('.tab').forEach(x=>x.classList.remove('on'));
    b.classList.add('on'); mode = b.dataset.m; draw();
  };
});
document.getElementById('q').oninput = e => renderList(e.target.value.trim().toLowerCase());
document.getElementById('hint').textContent = '最多同时看 10 条';

renderList(); draw();
</script></body></html>"""

if __name__ == "__main__":
    build()
