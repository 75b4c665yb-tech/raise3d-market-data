# Raise3D 市场数据后端

私有仓库,存放自动抓取的 3D 打印市场数据,供 Raise3D 市场部通用工具读取。

## 仓库结构

```
raise3d-market-data/
├── .github/workflows/
│   └── refresh-data.yml        # GitHub Actions:每周一凌晨2点跑(cron),脚本内判断 14 天间隔
├── scripts/
│   ├── fetch_market_headlines.py   # 抓 Wohlers/AM Research press release
│   ├── fetch_trade_stats.py        # 调 UN Comtrade API(HS 8477.59/8477.81)
│   └── fetch_case_studies.py       # 抓 3Dnatives/3DPI/Raise3D 博客
├── data/                       # 产物,自动 commit 回此目录
│   ├── market_headlines.json
│   ├── trade_stats.json
│   ├── case_studies.json
│   └── last_updated.json
└── README.md
```

## 数据用途

主工具(Raise3D 市场部通用工具.html)通过 raw.githubusercontent.com 拉取 `data/*.json`:
- 启动时(7 天内不重复拉)
- 用户点"刷新市场数据"按钮

数据用在 AI 客户需求分析模块——把案例和市场要点喂给 AI,让它针对特定国家生成客户偏好分析。

## 手动触发

GitHub Actions 页面 → "Refresh Market Data" → Run workflow

## 数据源

| 脚本             | 数据源                                                                 |
| ---------------- | ---------------------------------------------------------------------- |
| headlines | Wohlers Associates press release / additive manufacturing news        |
| trade_stats      | UN Comtrade API HS 8477.59+8477.81                                    |
| case_studies     | 3Dnatives、3D Printing Industry、Raise3D 官方博客                     |

## 安全说明

- 仓库**公开**(已从私有改为公开),因为主工具需通过 raw.githubusercontent.com 直接 fetch 数据
- 数据仅为 metadata(title/url/summary/region/industry),不存全文版权内容
- 摘要由脚本提取 HTML meta description 或 RSS summary(属合理引用),标注 source URL 供溯源
- 若未来需要存放敏感数据(如客户名单、未公开规格),应另建私有仓库

## 14 天更新策略

GitHub Actions cron 不支持直接 2 周间隔。采用脚本内判断策略:
- cron `0 2 * * 1`(每周一凌晨2点 UTC 触发)
- 脚本启动时读 `data/last_updated.json`
- 若 `fetchedAt` 距今 < 14 天 → 全部脚本 skip,无 commit
- 若 ≥ 14 天 → 重新抓取,更新 `last_updated.json`
