#!/usr/bin/env python3
"""
fetch_comparison.py
维持竞品对比库的"复盘提醒"时戳。

不爬任何外部源 —— 真实数据靠人工编辑 data/comparison.json + git push。
脚本功能:
  - 读 last_updated.json.comparison.fetchedAt
  - 若距今 < 60 天 → skip
  - 若 ≥ 60 天 → 仅 bump fetchedAt 作为"该人工复盘了"的信号
  - 不修改 comparison.json 内容本身,只更新时戳
"""
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / 'data'
LAST_UPDATED_FILE = DATA_DIR / 'last_updated.json'
COMPARISON_FILE = DATA_DIR / 'comparison.json'

INTERVAL_DAYS = 60


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def should_skip():
    if not LAST_UPDATED_FILE.exists():
        return False
    try:
        with open(LAST_UPDATED_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        comp = data.get('comparison') or {}
        last = comp.get('fetchedAt')
        if not last:
            return False
        last_dt = datetime.fromisoformat(last.replace('Z', '+00:00'))
        age_days = (datetime.now(timezone.utc) - last_dt).days
        if age_days < INTERVAL_DAYS:
            print(f'comparison 距上次更新仅 {age_days} 天,skip', file=sys.stderr)
            return True
    except Exception as e:
        print(f'读 last_updated 失败:{e}', file=sys.stderr)
    return False


def count_items():
    if not COMPARISON_FILE.exists():
        return 0
    try:
        with open(COMPARISON_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        items = data.get('items') or []
        return len(items)
    except Exception as e:
        print(f'读 comparison.json 失败:{e}', file=sys.stderr)
        return 0


def bump_timestamp():
    """仅更新 last_updated.json.comparison 段的 fetchedAt(不动 comparison.json)"""
    data = {}
    if LAST_UPDATED_FILE.exists():
        try:
            with open(LAST_UPDATED_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            print(f'last_updated 解析失败,将新建:{e}', file=sys.stderr)

    total = count_items()
    data['comparison'] = {
        'fetchedAt': now_iso(),
        'counts': {'total': total},
        'note': 'manual curation; script only bumps fetchedAt as a refresh reminder'
    }
    with open(LAST_UPDATED_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f'comparison fetchedAt bumped; {total} models tracked')


def main():
    if should_skip():
        return
    bump_timestamp()


if __name__ == '__main__':
    main()
