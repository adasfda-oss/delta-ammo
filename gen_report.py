"""从 data/ammo_history.csv 生成一份行情复盘网页 docs/report.html

用法:
    python gen_report.py

页面自包含（只依赖 Chart.js CDN），手机浏览器直接打开即可。
"""

import csv
import json
import os
import statistics as st
from collections import defaultdict
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(BASE, "data", "ammo_history.csv")
OUT = os.path.join(BASE, "docs", "report.html")

# 已知站点标签错乱的弹种，不参与排名
EXCLUDE = {"9x19mm PSO", "9x19mm Pst"}

rows = list(csv.DictReader(open(CSV, encoding="utf-8")))
if not rows:
    raise SystemExit("没有数据")

ser = defaultdict(list)
name_of, grade_of = {}, {}
byslot = defaultdict(list)
for r in rows:
    if not r["price"].isdigit():
        continue
    p = int(r["price"])
    ser[r["id"]].append((r["date"], r["slot"], p))
    name_of[r["id"]] = r["name"]
    grade_of[r["id"]] = int(r["grade"] or 0)
    byslot[(r["date"], r["slot"])].append(p)

for k in ser:
    ser[k].sort()

slots = sorted(byslot)
t0 = datetime.strptime("%s %s" % slots[0], "%Y-%m-%d %H:%M")
t1 = datetime.strptime("%s %s" % slots[-1], "%Y-%m-%d %H:%M")
hours_span = (t1 - t0).total_seconds() / 3600

med0 = st.median(byslot[slots[0]])
med1 = st.median(byslot[slots[-1]])
water = (med1 / med0 - 1) * 100

# 各弹种全周期涨跌
chg = []
for pid, s in ser.items():
    if len(s) < 30:
        continue
    nm = name_of[pid]
    if nm in EXCLUDE:
        continue
    p0, p1 = s[0][2], s[-1][2]
    if p0:
        chg.append({
            "name": nm, "grade": grade_of[pid], "p0": p0, "p1": p1,
            "r": (p1 / p0 - 1) * 100,
        })

up = sum(1 for c in chg if c["r"] > 0.5)
dn = sum(1 for c in chg if c["r"] < -0.5)
flat = len(chg) - up - dn
med_all = st.median(c["r"] for c in chg)

# 等级分化
byg = defaultdict(list)
for c in chg:
    byg[c["grade"]].append(c["r"])
grade_rows = []
for g in sorted(byg):
    v = byg[g]
    grade_rows.append({
        "g": g, "n": len(v), "med": st.median(v),
        "up": sum(1 for x in v if x > 0.5), "dn": sum(1 for x in v if x < -0.5),
    })

# 日内规律
byh = defaultdict(list)
for (d, s), vals in byslot.items():
    byh[int(s[:2])].extend(vals)
hh = [(h, st.median(byh[h])) for h in sorted(byh)]
base_h = st.median(v for _, v in hh)
hour_dev = [round((v / base_h - 1) * 100, 1) for _, v in hh]
cheap_h = min(hh, key=lambda x: x[1])[0]
dear_h = max(hh, key=lambda x: x[1])[0]
night_avg = st.mean(v for h, v in hh if h <= 4)
eve_avg = st.mean(v for h, v in hh if 19 <= h <= 21)
day_spread = (eve_avg / night_avg - 1) * 100

top_up = sorted(chg, key=lambda x: -x["r"])[:10]
top_dn = sorted(chg, key=lambda x: x["r"])[:10]

DATA = {
    "hours": list(range(24)),
    "hourDev": hour_dev,
    "gradeLabels": ["%d 级" % g["g"] for g in grade_rows],
    "gradeMed": [round(g["med"], 1) for g in grade_rows],
}

# ---------- 片段 ----------
MAXABS = max(abs(g["med"]) for g in grade_rows) or 1.0


def grade_bar(row):
    """等级分化条：以中线为 0 双向延伸，最长占满半幅"""
    m = row["med"]
    width = min(abs(m) / MAXABS * 50, 50)
    side = "up" if m > 0.05 else ("dn" if m < -0.05 else "fl")
    pos = "left:50%" if m >= 0 else "right:50%"
    return f"""<div class="grow">
  <div class="glab"><b>{row['g']} 级</b><span>{row['n']} 种</span></div>
  <div class="gbar"><div class="gaxis"></div><i class="{side}" style="width:{width:.1f}%;{pos}"></i></div>
  <div class="gval {side}">{m:+.1f}%</div>
  <div class="gsub">{row['up']} 涨 / {row['dn']} 跌</div>
</div>"""


def rank_row(i, c, kind):
    arrow = "▲" if c["r"] > 0 else ("▼" if c["r"] < 0 else "—")
    return f"""<li>
  <span class="rk">{i}</span>
  <span class="nm">{c['name']}<span class="gr">{c['grade']} 级</span></span>
  <span class="px">{c['p0']:,} → {c['p1']:,}</span>
  <span class="pct {kind}">{arrow} {abs(c['r']):.1f}%</span>
</li>"""


grade_html = "".join(grade_bar(g) for g in grade_rows)
up_html = "".join(rank_row(i + 1, c, "up") for i, c in enumerate(top_up))
dn_html = "".join(rank_row(i + 1, c, "dn") for i, c in enumerate(top_dn))

report_day = slots[-1][0]
stamp = "%s → %s" % (slots[0][0], slots[-1][0])

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>三角洲行动 · 子弹交易行 行情复盘</title>
<style>
*{box-sizing:border-box}
html{overflow-x:hidden}
body{margin:0;overflow-x:hidden;background:#f4f5f7;color:#16181d;
  font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;
  -webkit-text-size-adjust:100%}
.wrap{max-width:880px;margin:0 auto;padding:24px 16px 64px}
header{padding:8px 0 22px;border-bottom:1px solid #e3e5e9;margin-bottom:22px}
.kicker{font-size:12px;color:#8b919c;letter-spacing:.08em;text-transform:uppercase;margin-bottom:8px}
h1{font-size:23px;line-height:1.35;margin:0 0 10px;letter-spacing:-.3px;font-weight:650}
.sub{color:#6b7280;font-size:13px;margin:0}
.sub b{color:#16181d;font-weight:600}

.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:26px}
.card{background:#fff;border:1px solid #e3e5e9;border-radius:10px;padding:13px 15px}
.card .k{font-size:12px;color:#8b919c;margin-bottom:5px}
.card .v{font-size:21px;font-weight:650;letter-spacing:-.5px;line-height:1.2}
.card .s{font-size:11px;color:#9ca3af;margin-top:3px}

section{background:#fff;border:1px solid #e3e5e9;border-radius:12px;padding:18px 18px 14px;margin-bottom:20px}
h2{font-size:15px;margin:0 0 4px;font-weight:650;letter-spacing:-.2px}
.lead{font-size:13px;color:#6b7280;margin:0 0 16px}

.chart-wrap{position:relative;width:100%;height:250px}

.grow{display:grid;grid-template-columns:76px 1fr 62px 74px;align-items:center;gap:10px;margin-bottom:11px}
.glab b{font-weight:600;font-size:13px} .glab span{color:#9ca3af;font-size:11px;margin-left:4px}
.gbar{position:relative;height:16px;background:#f4f5f7;border-radius:3px}
.gaxis{position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:#d8dbe0}
.gbar i{position:absolute;top:0;bottom:0;border-radius:3px}
.gbar i.up{background:#d92b2b} .gbar i.dn{background:#0a9d5c} .gbar i.fl{background:#c8ccd3}
.gval{text-align:right;font-size:13px;font-weight:600;font-variant-numeric:tabular-nums}
.gval.up{color:#d92b2b} .gval.dn{color:#0a9d5c} .gval.fl{color:#8b919c}
.gsub{font-size:11px;color:#9ca3af;text-align:right}
@media(max-width:520px){
  .grow{grid-template-columns:58px 1fr 52px;gap:8px}
  .gsub{display:none}
  h1{font-size:20px}
  .wrap{padding:20px 13px 52px}
  section{padding:16px 14px 12px}
}

.ranks{display:grid;grid-template-columns:1fr;gap:0}
@media(min-width:680px){.ranks{grid-template-columns:1fr 1fr;gap:26px}}
.rhead{font-size:12px;font-weight:600;margin:2px 0 8px;padding-bottom:6px;border-bottom:1px solid #eef0f3}
.rhead.a{color:#d92b2b} .rhead.b{color:#0a9d5c}
ul.rlist{list-style:none;margin:0;padding:0}
ul.rlist li{display:grid;grid-template-columns:18px 1fr auto;grid-template-areas:"i n p" "i x v";
  gap:0 8px;padding:7px 0;border-bottom:1px solid #f6f7f9;align-items:center}
ul.rlist li:last-child{border-bottom:none}
.rk{grid-area:i;color:#b9bec7;font-size:11px;font-variant-numeric:tabular-nums}
.nm{grid-area:n;font-size:13px;font-weight:520;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;min-width:0}
.px{grid-area:p;font-size:11px;color:#9ca3af;font-variant-numeric:tabular-nums;
  white-space:nowrap;text-align:right}
.pct{grid-area:v;font-size:13px;font-weight:600;font-variant-numeric:tabular-nums;text-align:right}
.pct.up{color:#d92b2b} .pct.dn{color:#0a9d5c}
.gr{display:inline-block;font-size:10px;line-height:15px;padding:0 4px;border-radius:3px;
  background:#f2f4f6;color:#8b919c;margin-left:5px;vertical-align:1px;font-weight:400}

.note{background:#fffdf7;border:1px solid #efe4cc;border-left:3px solid #d9a441;border-radius:8px;padding:14px 16px;font-size:13px;color:#4a3f28}
.note h3{margin:0 0 8px;font-size:13px;color:#7a5c1f;font-weight:650}
.note ul{margin:0;padding-left:17px} .note li{margin-bottom:5px}
.note code{background:#f5efe0;padding:1px 4px;border-radius:3px;font-size:12px}

.take{background:#f6f9f6;border:1px solid #dbe8dd;border-left:3px solid #3aa675;border-radius:8px;padding:14px 16px;font-size:13px;color:#2c4438;margin-top:20px}
.take h3{margin:0 0 8px;font-size:13px;color:#22563f;font-weight:650}
.take b{color:#12241b}

.foot{color:#9ca3af;font-size:11px;margin-top:22px;line-height:1.8}
.foot a{color:#5b6b7f}
.pill{display:inline-block;font-size:11px;padding:1px 7px;border-radius:99px;background:#eef1f5;color:#5b6470;margin-right:5px}
</style>
</head>
<body>
<div class="wrap">

<header>
  <div class="kicker">Delta Force · Auction House</div>
  <h1>三角洲行动 · 子弹交易行 行情复盘</h1>
  <p class="sub">采样 <b>__STAMP__</b> ｜ <b>__SLOTS__</b> 个时段 ｜ <b>90</b> 种弹药 ｜ 数据来自 orzice 公开行情</p>
</header>

<div class="cards">
  <div class="card"><div class="k">监控时长</div><div class="v">__DAYS__ 天</div><div class="s">__HOURS__ 小时连续采样</div></div>
  <div class="card"><div class="k">整体水位</div><div class="v up">__WATER__</div><div class="s">90 种中位价 __MED0__ → __MED1__</div></div>
  <div class="card"><div class="k">涨 / 跌 / 平</div><div class="v"><span class="up">__UP__</span> / <span class="dn">__DN__</span> / <span class="fl">__FLAT__</span></div><div class="s">中位 __MEDALL__</div></div>
  <div class="card"><div class="k">日内价差</div><div class="v">__SPREAD__</div><div class="s">夜盘 vs 晚盘</div></div>
</div>

<section>
  <h2>价格在一天里有明显的节律</h2>
  <p class="lead">把 __SLOTS__ 个时段按小时聚合，取 90 种弹药的中位价。凌晨在线人数少、挂单稀疏，价格被压在低位；晚间高峰需求集中释放。</p>
  <div class="chart-wrap"><canvas id="c1" role="img" aria-label="按小时的子弹价格相对全天均价的偏离百分比"></canvas></div>
  <p class="lead" style="margin:12px 0 0;font-size:12px">
    <span class="pill">最便宜 __CHEAP__ 时 · 低 __CHEAPV__</span>
    <span class="pill">最贵 __DEAR__ 时 · 高 __DEARV__</span>
  </p>
</section>

<section>
  <h2>只有 3 级弹在涨</h2>
  <p class="lead">按等级看全周期中位涨跌。低级弹消耗量大、制造跟不上，高级弹反而是存量博弈，几乎没动。</p>
  __GRADE__
</section>

<section>
  <h2>涨跌榜（8 天全周期）</h2>
  <p class="lead">已排除 9x19mm PSO / Pst —— 这两个弹种在采样期间被站点改了标签，前后价格不可比。</p>
  <div class="ranks">
    <div>
      <div class="rhead a">涨幅前十</div>
      <ul class="rlist">__UPHTML__</ul>
    </div>
    <div>
      <div class="rhead b">跌幅前十</div>
      <ul class="rlist">__DNHTML__</ul>
    </div>
  </div>
</section>

<div class="note">
  <h3>数据质量说明：12-10 站点串过数据</h3>
  <ul>
    <li>12-10 00:15 ~ 10:00 期间，orzice 的列表页出现批量串号，约 10 个弹种的价格被换成了别的弹的价（<code>7.62x51mm M62</code> 从 5967 掉到 1018、<code>5.7x28mm R37.F</code> 从 547 掉到 38），7 小时后自行恢复。</li>
    <li>这是站点数据源故障，不是抓取问题。已用「单档突变 &gt; 40% 且事后回跳」的规则识别出 12 处污染段、共 66 行，从数据集中剔除（占 0.46%），该规则已接入每次采集流程。</li>
    <li>此外采集本身有偶发失败：站点返回空页时完整性校验会拦住整次写入，宁可缺一档也不写脏数据。</li>
  </ul>
</div>

<div class="take">
  <h3>可以怎么用</h3>
  <ul style="margin:0;padding-left:17px">
    <li>省钱：<b>凌晨 0 点到 4 点</b>挂买单，比全天均价低约 7%。</li>
    <li>出手：<b>晚上 19 点到 21 点</b>挂卖单，比均价高约 4.6%。同样的弹两头操作，价差 12%。</li>
    <li>选品：真要囤就囤 <b>3 级弹</b>，这波系统性通胀还没停；5 级弹在阴跌，别追。</li>
  </ul>
</div>

<p class="foot">
  价格单位：哈夫币。数据为公开行情快照，含站点偶发错值已清洗，仍可能存在少量误差。<br>
  仅作行情参考，不构成任何交易建议。｜ <a href="./index.html">查看逐时段价格曲线 →</a>
</p>

</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>
<script>
const D = __DATA__;
const UP = '#d92b2b', DN = '#0a9d5c', GRID = '#eef0f3', TXT = '#8b919c';

new Chart(document.getElementById('c1'), {
  type: 'bar',
  data: {
    labels: D.hours.map(h => String(h).padStart(2, '0')),
    datasets: [{
      data: D.hourDev,
      backgroundColor: D.hourDev.map(v => v > 0 ? UP : DN),
      borderWidth: 0,
      borderRadius: 2
    }]
  },
  options: {
    responsive: true, maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: { callbacks: { label: c => (c.raw > 0 ? '+' : '') + c.raw + '% 相对全天均价' } }
    },
    scales: {
      x: { grid: { display: false }, ticks: { autoSkip: false, maxRotation: 0, color: TXT, font: { size: 10 } } },
      y: { grid: { color: GRID }, border: { display: false },
           ticks: { color: TXT, font: { size: 11 }, callback: v => (v > 0 ? '+' : '') + v + '%' } }
    }
  }
});
</script>
</body>
</html>"""

HTML = (HTML
        .replace("__STAMP__", stamp)
        .replace("__SLOTS__", str(len(slots)))
        .replace("__DAYS__", "%.1f" % (hours_span / 24))
        .replace("__HOURS__", "%.0f" % hours_span)
        .replace("__WATER__", "%+.1f%%" % water)
        .replace("__MED0__", "%.0f" % med0)
        .replace("__MED1__", "%.0f" % med1)
        .replace("__UP__", str(up))
        .replace("__DN__", str(dn))
        .replace("__FLAT__", str(flat))
        .replace("__MEDALL__", "%+.1f%%" % med_all)
        .replace("__SPREAD__", "%.1f%%" % day_spread)
        .replace("__CHEAP__", "%02d" % cheap_h)
        .replace("__CHEAPV__", "%.1f%%" % (min(v for _, v in hh) / base_h * 100 - 100))
        .replace("__DEAR__", "%02d" % dear_h)
        .replace("__DEARV__", "%.1f%%" % (max(v for _, v in hh) / base_h * 100 - 100))
        .replace("__GRADE__", grade_html)
        .replace("__UPHTML__", up_html)
        .replace("__DNHTML__", dn_html)
        .replace("__DATA__", json.dumps(DATA, ensure_ascii=False)))

os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w", encoding="utf-8").write(HTML)
print("已生成 %s（%.0f KB）" % (OUT, len(HTML) / 1024))
print("时长 %.1f 天 / %d 档 / 水位 %+.1f%% / 日内价差 %.1f%%" % (
    hours_span / 24, len(slots), water, day_spread))
