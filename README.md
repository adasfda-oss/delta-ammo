# 三角洲行动 · 子弹交易行价格曲线

每 15 分钟自动采集一次全量子弹价格（GitHub Actions 定时触发，实际约 20~30 分钟一次）。

- `collect.py` 抓取 orzice.com 的公开行情页，解析成 CSV
- `build_chart.py` 把 CSV 渲染成 `docs/index.html` 交互曲线
- `data/ammo_history.csv` 全部历史数据，一行 = 一个弹种 × 一个时段

曲线页面：开启 GitHub Pages（source 选 main / docs）后访问
`https://<用户名>.github.io/<仓库名>/`

数据仅供个人行情参考。
