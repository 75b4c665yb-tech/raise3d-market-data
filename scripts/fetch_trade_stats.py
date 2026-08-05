#!/usr/bin/env python3
"""
fetch_trade_stats.py
调 UN Comtrade API,拉 HS 8477.59 / 8477.81(3D 打印机相关)的进出口统计
输出 data/trade_stats.json

API docs: https://comtradeapi.un.org/data/v1/get/{typeCode}/{freqCode}/{clCode}
公开预览接口(无需 key,有限流): https://comtradeapi.un.org/public/v1/preview/C/A/HS?...
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / 'data'
LAST_UPDATED_FILE = DATA_DIR / 'last_updated.json'
OUTPUT_FILE = DATA_DIR / 'trade_stats.json'

INTERVAL_DAYS = 14
USER_AGENT = 'Mozilla/5.0 (compatible; raise3d-market-bot/1.0)'

# UN Comtrade 公开预览 API(无 key)
# typeCode=C (商品), freqCode=A (年度), clCode=HS
COMTRADE_PREVIEW = 'https://comtradeapi.un.org/public/v1/preview/C/A/HS'

# HS 8477.59 = 其他注塑机;8477.81 = 其他成型机(3D 打印机归在此码下)
HS_CODES = ['847759', '847781']

# Top 进出口国(报告国)
REPORTERS = {
    '842': '美国', '276': '德国', '251': '法国', '826': '英国',
    '392': '日本', '156': '中国', '699': '印度', '076': '巴西',
}


def should_skip():
    if not LAST_UPDATED_FILE.exists():
        return False
    try:
        with open(LAST_UPDATED_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        last = data.get('fetchedAt')
        if not last:
            return False
        last_dt = datetime.fromisoformat(last.replace('Z', '+00:00'))
        age_days = (datetime.now(timezone.utc) - last_dt).days
        if age_days < INTERVAL_DAYS:
            print(f'距上次更新仅 {age_days} 天,skip', file=sys.stderr)
            return True
    except Exception as e:
        print(f'读 last_updated 失败:{e}', file=sys.stderr)
    return False


def query_comtrade(hs_code, reporter_code, year):
    """查某年某报告国某 HS 码的进出口额"""
    params = {
        'reporterCode': reporter_code,
        'period': str(year),
        'cmdCode': hs_code,
        'flowCode': 'X',  # 出口(也可 M 进口)
    }
    try:
        resp = requests.get(COMTRADE_PREVIEW, params=params,
                            headers={'User-Agent': USER_AGENT}, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return data.get('data', [])
    except Exception as e:
        print(f'  Comtrade 查询失败(reporter={reporter_code}, hs={hs_code}, year={year}):{e}',
              file=sys.stderr)
        return []


def main():
    if should_skip():
        print('skip(14 天内已更新)', file=sys.stderr)
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 用最近一年的数据(Comtrade 年度数据有滞后,试最近 2 年)
    now = datetime.now(timezone.utc)
    years_to_try = [now.year - 1, now.year - 2]

    records = []
    for hs in HS_CODES:
        for rcode, rname in REPORTERS.items():
            for year in years_to_try:
                print(f'查 {rname} {hs} {year} ...', file=sys.stderr)
                rows = query_comtrade(hs, rcode, year)
                for r in rows[:5]:  # 每组合最多 5 条
                    records.append({
                        'id': f'{hs}-{rcode}-{year}-{r.get("partnerCode","?")}-{r.get("flowCode","?")}',
                        'year': year,
                        'reporter': rname,
                        'reporterCode': rcode,
                        'partner': r.get('partnerDesc', ''),
                        'partnerCode': str(r.get('partnerCode', '')),
                        'flow': r.get('flowDesc', ''),
                        'flowCode': r.get('flowCode', ''),
                        'hsCode': hs,
                        'valueUsd': r.get('primaryValue', 0),
                        'fetchedAt': now.isoformat(),
                    })
                time.sleep(0.5)  # 公开 API 限流,慢一点

    output = {
        'fetchedAt': now.isoformat(),
        'source': 'UN Comtrade (public preview)',
        'count': len(records),
        'items': records,
    }
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f'写入 {OUTPUT_FILE} ({len(records)} 条)', file=sys.stderr)


if __name__ == '__main__':
    main()
