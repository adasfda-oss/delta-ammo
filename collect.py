#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
三角洲行动 · 交易行子弹价格 采集器（15 分钟一档）

用法:
    python3 collect.py            # 采集一次(当前 15 分钟档已采过则跳过)
    python3 collect.py --force    # 强制再采一次
    python3 collect.py --status   # 只看已积累多少数据

只依赖 Python 3 标准库，手机 Termux / 服务器 / Windows 都能直接跑。
数据追加到 data/ammo_history.csv，一行一个「弹种 × 15分钟档位」。

一个 15 分钟档位 = 00 / 15 / 30 / 45 分，同一档内重复运行只记一次。
"""

import os
import re
import sys
import csv
import time
import json
import random
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
CSV_PATH = os.path.join(DATA_DIR, "ammo_history.csv")
LOG_PATH = os.path.join(DATA_DIR, "collect.log")

SOURCE = "https://orzice.com/v/ammo?p={}"
PAGES = 9
TZ = timezone(timedelta(hours=8))          # 北京时间
UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0 Safari/537.36 Edg/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
]

FIELDS = ["ts", "date", "slot", "id", "name", "grade",
          "price", "today_pct", "d3", "d3_pct", "d7", "d7_pct", "d30", "d30_pct"]

STEP_MIN = 15          # 采集粒度：每 15 分钟
SLOTS_PER_DAY = 24 * 60 // STEP_MIN

ROW_RE = re.compile(r"<tr.*?</tr>", re.S)
NAME_RE = re.compile(r'href="/v/info/(\d+)"[^>]*title="[^"]*【([^】]+)】')
GRADE_RE = re.compile(r'data-grade="(\d+)"')
PRICE_RE = re.compile(r'<span class="icon-gold ui-num">([0-9,]+)</span>')
QFW_RE = re.compile(r"NumQfw\(([0-9]+)\)")
PCT_RE = re.compile(r">\s*(-?[0-9.]+)%")


def log(msg):
    line = "[%s] %s" % (datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line)
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        # 日志超过 4000 行就截断，防止无限增长
        if os.path.getsize(LOG_PATH) > 500_000:
            lines = open(LOG_PATH, encoding="utf-8").readlines()[-1000:]
            open(LOG_PATH, "w", encoding="utf-8").writelines(lines)
    except Exception:
        pass


def fetch(url, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": random.choice(UA_POOL),
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://orzice.com/v/ammo",
            })
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            time.sleep(2 + i * 3)
    raise last


def parse_page(html_text):
    out = []
    for tr in ROW_RE.findall(html_text):
        m = NAME_RE.search(tr)
        if not m:
            continue
        pid, name = m.group(1), m.group(2)
        g = GRADE_RE.search(tr)
        prices = PRICE_RE.findall(tr)
        qfw = QFW_RE.findall(tr)
        pcts = [float(x) for x in PCT_RE.findall(tr)]
        if not prices:
            continue

        def pct(i):
            return pcts[i] if len(pcts) > i else None

        def num(lst, i):
            return int(lst[i]) if len(lst) > i else None

        out.append({
            "id": pid,
            "name": name.replace("&#43;", "+").replace("&amp;", "&"),
            "grade": int(g.group(1)) if g else 0,
            "price": int(prices[0].replace(",", "")),
            "today_pct": pct(0),
            "d3": num(qfw, 0), "d3_pct": pct(1),
            "d7": num(qfw, 1), "d7_pct": pct(2),
            "d30": num(qfw, 2), "d30_pct": pct(3),
        })
    return out


def scrape():
    """并发抓 9 页。串行抓要 9 秒，期间列表按涨幅重排会造成条目漂移重复，
    并发压到 1~2 秒能显著减少丢条。"""
    pages = list(range(1, PAGES + 1))
    htmls = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(fetch, SOURCE.format(p)): p for p in pages}
        for fut in as_completed(futs):
            p = futs[fut]
            try:
                htmls[p] = fut.result()
            except Exception as e:
                log("第 %d 页抓取失败: %s" % (p, e))

    rows, seen = [], set()
    for p in pages:                      # 按页序拼，保持站点原始排序
        if p not in htmls:
            continue
        for r in parse_page(htmls[p]):
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            rows.append(r)

    log("抓取 %d/%d 页，解析到 %d 条" % (len(htmls), PAGES, len(rows)))
    return rows


def existing_keys():
    """已采集过的 (date, slot) 集合，用于同一档位去重"""
    keys = set()
    if not os.path.exists(CSV_PATH):
        return keys
    with open(CSV_PATH, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            keys.add((r["date"], r["slot"]))
    return keys


def write_rows(ts, date_part, slot, rows):
    os.makedirs(DATA_DIR, exist_ok=True)
    newfile = not os.path.exists(CSV_PATH)
    with open(CSV_PATH, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if newfile:
            w.writeheader()
        for r in rows:
            rec = dict(r)
            rec["ts"] = ts
            rec["date"] = date_part
            rec["slot"] = slot
            w.writerow({k: rec.get(k, "") for k in FIELDS})


def main():
    force = "--force" in sys.argv
    if "--status" in sys.argv:
        if not os.path.exists(CSV_PATH):
            print("还没有数据。")
            return
        with open(CSV_PATH, encoding="utf-8") as f:
            rs = list(csv.DictReader(f))
        if not rs:
            print("还没有数据。")
            return
        slots = sorted({(r["date"], r["slot"]) for r in rs})
        print("已采集 %d 个档位，%d 行记录" % (len(slots), len(rs)))
        print("首个: %s %s" % slots[0])
        print("最新: %s %s" % slots[-1])
        full = 7 * SLOTS_PER_DAY
        pct = min(100, len(slots) / full * 100)
        print("7天进度: %.1f%% (%d/%d 档)" % (pct, len(slots), full))
        return

    now = datetime.now(TZ)
    date_s = now.strftime("%Y-%m-%d")
    slot = "%02d:%02d" % (now.hour, (now.minute // STEP_MIN) * STEP_MIN)

    if not force and (date_s, slot) in existing_keys():
        log("%s %s 档位已采集，跳过" % (date_s, slot))
        return

    log("开始采集 ...")
    rows = scrape()

    # 完整性校验：正常应是 85+ 条，太少说明站点改版或抓取异常
    if len(rows) < 50:
        log("!! 异常：只解析到 %d 条（正常应 85+），本次不写入。可能站点改版。" % len(rows))
        sys.exit(2)

    write_rows(now.strftime("%Y-%m-%d %H:%M:%S"), date_s, slot, rows)
    log("完成：写入 %d 条 @ %s %s" % (len(rows), date_s, slot))


if __name__ == "__main__":
    main()
