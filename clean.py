"""剔除站点数据故障造成的离群价格段。

背景：orzice 在 2026-12-10 03:00~10:00 出现过一次数据源串号，
几个弹种的价格被换成了别人的价（如 7.62x51mm M62 从 5967 掉到 1018，
7 小时后自己又跳回 5867）。列表页本身是错的，不是抓取问题。

判据（台阶检测）：
  某档相对上一档突变超过 40%  → 异常段开始
  之后某一档又回跳到起点附近   → 异常段结束
  则中间这段全部判为污染。

真实行情即使暴涨暴跌也是多档渐进，不会跳出去再原地跳回来。
"""

import csv
import os
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(BASE, "data", "ammo_history.csv")
JUMP = 0.40       # 单档突变阈值
BACK = 0.15       # 回跳容差
DRY = "--dry" in os.sys.argv

rows = list(csv.DictReader(open(CSV, encoding="utf-8")))
if not rows:
    print("没有数据")
    raise SystemExit
FIELDS = list(rows[0].keys())

by_id = defaultdict(list)
for r in rows:
    by_id[r["id"]].append(r)

drop = set()
segments = []

for pid, lst in by_id.items():
    vals = [int(r["price"]) if r["price"].isdigit() else None for r in lst]
    n = len(vals)
    i = 1
    while i < n:
        a, b = vals[i-1], vals[i]
        if a and b and a >= 20 and abs(b/a - 1) > JUMP:
            # 从 i 开始找回跳点
            for j in range(i+1, n):
                c = vals[j]
                if c and c >= 20 and abs(c/a - 1) <= BACK:
                    for k in range(i, j):
                        if vals[k] is not None:
                            drop.add(id(lst[k]))
                    segments.append((lst[i]["name"], lst[i]["date"], lst[i]["slot"],
                                     lst[j-1]["slot"], lst[i-1]["date"], a, b, c))
                    i = j
                    break
            else:
                i += 1
            continue
        i += 1

print("检出污染段 %d 处，涉及 %d 行" % (len(segments), len(drop)))
for s in segments:
    print("  %-22s %s %s~%s   正常 %d → 错值 %d → 回归 %d" % (s[0], s[1][5:], s[2], s[3], s[5], s[6], s[7]))

if not drop:
    print("数据干净，无需清理")
elif DRY:
    print("（dry run，未写入）")
else:
    keep = [r for r in rows if id(r) not in drop]
    with open(CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(keep)
    print("已清理：%d → %d 行（删除 %.2f%%）" % (len(rows), len(keep), len(drop)/len(rows)*100))
