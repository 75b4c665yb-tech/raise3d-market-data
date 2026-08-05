#!/usr/bin/env python3
"""
fetch_market_headlines.py
抓 3D 打印市场规模/增速相关 press release,输出 data/market_headlines.json

数据源:
- Wohlers Associates press release 页
- additive manufacturing news RSS
- 14 天间隔判断:last_updated.json 距今 < 14 天则 skip
"""
import json
import os
import sys
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
import feedparser

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / 'data'
LAST_UPDATED_FILE = DATA_DIR / 'last_updated.json'
OUTPUT_FILE = DATA_DIR / 'market_headlines.json'

INTERVAL_DAYS = 14
USER_AGENT = 'Mozilla/5.0 (compatible; raise3d-market-bot/1.0)'

SOURCES = [
    # (id, type, url, source_name)
    ('wohlers-pr', 'html', 'https://wohlersassociates.com/press.html', 'Wohlers Associates'),
    ('3dpi-feed', 'rss', 'https://3dprintingindustry.com/feed/', '3D Printing Industry'),
    ('3dnatives-feed', 'rss', 'https://www.3dnatives.com/feed/', '3Dnatives'),
]

# 市场规模/增速关键词
KEYWORDS = [
    'market size', 'market value', 'market grow', 'billion', 'million',
    'cagr', 'compound annual', 'forecast', 'industry report',
    '市场规模', '增速', '复合年增长率', '亿美元',
]


def should_skip():
    """距上次更新不到 14 天就 skip"""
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
            print(f'距上次更新仅 {age_days} 天 (< {INTERVAL_DAYS}),skip', file=sys.stderr)
            return True
    except Exception as e:
        print(f'读 last_updated 失败:{e},继续执行', file=sys.stderr)
    return False


def fetch_html(url):
    try:
        resp = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=30)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        print(f'fetch_html {url} 失败:{e}', file=sys.stderr)
        return None


def fetch_rss(url):
    try:
        feed = feedparser.parse(url, agent=USER_AGENT)
        return feed
    except Exception as e:
        print(f'fetch_rss {url} 失败:{e}', file=sys.stderr)
        return None


def extract_market_numbers(text):
    """从文本里提取市场规模/增速数字"""
    out = []
    # 金额 $X.X billion / $X.X million
    for m in re.finditer(r'\$?(\d+(?:\.\d+)?)\s*(billion|million|万亿|亿|万亿美元|亿美元)', text, re.I):
        out.append({'value': float(m.group(1)), 'unit': m.group(2), 'raw': m.group(0)})
    # CAGR X.X%
    for m in re.finditer(r'CAGR\s*(?:of\s*)?(\d+(?:\.\d+)?)\s*%', text, re.I):
        out.append({'value': float(m.group(1)), 'unit': '% CAGR', 'raw': m.group(0)})
    # 增速 X.X%
    for m in re.finditer(r'(?:增速|增长率|增长率达)\s*(\d+(?:\.\d+)?)\s*%', text):
        out.append({'value': float(m.group(1)), 'unit': '%', 'raw': m.group(0)})
    return out[:3]  # 每条最多 3 个数字


def parse_html_press(url, source_name):
    """解析 Wohlers press release 列表页"""
    html = fetch_html(url)
    if not html:
        return []
    soup = BeautifulSoup(html, 'html.parser')
    items = []
    # Wohlers press 页通常是文章列表
    for a in soup.find_all('a', href=True):
        text = a.get_text(strip=True)
        if not text or len(text) < 15:
            continue
        # 只保留含市场关键词的
        if not any(k.lower() in text.lower() for k in KEYWORDS):
            continue
        href = a['href']
        if not href.startswith('http'):
            href = 'https://wohlersassociates.com' + href
        items.append({
            'id': 'wohlers-' + str(abs(hash(href)) % (10 ** 10)),
            'source': source_name,
            'title': text[:200],
            'url': href,
            'publishedAt': '',  # 列表页通常无日期,留空
            'region': 'Global',
            'value': None,
            'unit': '',
        })
    return items[:10]


def parse_rss_feed(url, source_name):
    feed = fetch_rss(url)
    if not feed or not feed.entries:
        return []
    items = []
    for entry in feed.entries[:30]:
        title = entry.get('title', '').strip()
        summary = entry.get('summary', '') or entry.get('description', '')
        if not title:
            continue
        # 关键词筛选
        blob = (title + ' ' + summary).lower()
        if not any(k.lower() in blob for k in KEYWORDS):
            continue
        pub = entry.get('published', '') or entry.get('updated', '')
        nums = extract_market_numbers(title + ' ' + summary)
        value = nums[0]['value'] if nums else None
        unit = nums[0]['unit'] if nums else ''
        items.append({
            'id': source_name.lower().replace(' ', '-') + '-' + str(abs(hash(entry.get('link', title))) % (10 ** 10)),
            'source': source_name,
            'title': title[:200],
            'url': entry.get('link', ''),
            'publishedAt': pub[:25],
            'region': 'Global',
            'value': value,
            'unit': unit,
        })
    return items


def main():
    if should_skip():
        print('skip(14 天内已更新)', file=sys.stderr)
        # 仍然写一份占位 last_updated(不让 workflow 报错)
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    all_items = []
    for src_id, src_type, url, src_name in SOURCES:
        print(f'抓取 {src_name} ...', file=sys.stderr)
        if src_type == 'html':
            items = parse_html_press(url, src_name)
        else:
            items = parse_rss_feed(url, src_name)
        print(f'  得到 {len(items)} 条', file=sys.stderr)
        all_items.extend(items)
        time.sleep(1)  # 礼貌延时

    now = datetime.now(timezone.utc).isoformat()
    output = {
        'fetchedAt': now,
        'count': len(all_items),
        'items': all_items,
    }
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f'写入 {OUTPUT_FILE} ({len(all_items)} 条)', file=sys.stderr)


if __name__ == '__main__':
    main()
