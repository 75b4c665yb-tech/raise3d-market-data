#!/usr/bin/env python3
"""
fetch_case_studies.py
抓 3D 打印应用案例,输出 data/case_studies.json

数据源:
- 3Dnatives RSS
- 3D Printing Industry RSS
- Raise3D 官方博客

不做 AI 摘要(避免依赖 LLM key)。只抓 metadata + RSS summary,标注 source URL。
文本摘要留给前端 AI 现做。
"""
import json
import sys
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
import feedparser
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / 'data'
LAST_UPDATED_FILE = DATA_DIR / 'last_updated.json'
OUTPUT_FILE = DATA_DIR / 'case_studies.json'

INTERVAL_DAYS = 14
USER_AGENT = 'Mozilla/5.0 (compatible; raise3d-market-bot/1.0)'

SOURCES = [
    ('3dnatives', 'https://www.3dnatives.com/feed/', '3Dnatives'),
    ('3dpi', 'https://3dprintingindustry.com/feed/', '3D Printing Industry'),
    ('raise3d-blog', 'https://www.raise3d.com/blog/feed/', 'Raise3D Blog'),
    ('raise3d-cn', 'https://www.raise3d.cn/blog/feed/', 'Raise3D 中文博客'),
]

# 应用领域关键词分类
INDUSTRY_KEYWORDS = {
    'automotive': ['automotive', 'car', 'vehicle', '汽车', '车', 'engine', '动力', '新能源汽车'],
    'aerospace': ['aerospace', 'aviation', 'aircraft', '航空', '航天', '飞机', 'satellite'],
    'medical': ['medical', 'dental', 'surgical', '医疗', '齿科', '牙', '手术', 'implant', '骨科'],
    'education': ['education', 'school', 'university', 'student', '教育', '学校', '大学', '学生'],
    'tooling': ['tooling', 'jig', 'fixture', '工装', '夹具', '治具', '模具'],
    'prototype': ['prototype', 'prototyping', '原型', '样件', '研发'],
    'consumer': ['consumer', 'consumer goods', '消费品', '零售'],
    'tooling_mold': ['mold', 'mould', '模具', '注塑'],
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


def classify_industry(title, summary):
    """根据文本关键词分类应用领域"""
    blob = (title + ' ' + summary).lower()
    matches = []
    for ind, kws in INDUSTRY_KEYWORDS.items():
        if any(k.lower() in blob for k in kws):
            matches.append(ind)
    return matches[0] if matches else 'other'


def classify_region(title, summary):
    """简单按国家关键词识别地区"""
    blob = title + ' ' + summary
    region_map = {
        'USA': ['USA', 'United States', 'American', '美国'],
        'Germany': ['Germany', 'German', '德国'],
        'France': ['France', 'French', '法国'],
        'UK': ['UK', 'United Kingdom', 'British', '英国'],
        'Japan': ['Japan', 'Japanese', '日本'],
        'China': ['China', 'Chinese', '中国'],
        'India': ['India', 'Indian', '印度'],
        'Brazil': ['Brazil', 'Brazilian', '巴西'],
    }
    for region, kws in region_map.items():
        if any(k in blob for k in kws):
            return region
    return 'Global'


def clean_summary(html_text, max_len=300):
    """清洗 HTML,提取纯文本摘要"""
    if not html_text:
        return ''
    text = BeautifulSoup(html_text, 'html.parser').get_text(separator=' ', strip=True)
    text = re.sub(r'\s+', ' ', text)
    if len(text) > max_len:
        text = text[:max_len] + '...'
    return text


def parse_feed(url, source_name):
    try:
        feed = feedparser.parse(url, agent=USER_AGENT)
    except Exception as e:
        print(f'  feed 解析失败 {url}:{e}', file=sys.stderr)
        return []
    items = []
    for entry in feed.entries[:40]:
        title = entry.get('title', '').strip()
        if not title:
            continue
        link = entry.get('link', '')
        summary = entry.get('summary', '') or entry.get('description', '')
        summary_clean = clean_summary(summary)
        pub = entry.get('published', '') or entry.get('updated', '')
        items.append({
            'id': source_name.lower().replace(' ', '-') + '-' + str(abs(hash(link or title)) % (10 ** 10)),
            'source': source_name,
            'title': title[:200],
            'url': link,
            'summary': summary_clean,
            'industry': classify_industry(title, summary_clean),
            'region': classify_region(title, summary_clean),
            'publishedAt': pub[:25],
            'fetchedAt': datetime.now(timezone.utc).isoformat(),
        })
    return items


def main():
    if should_skip():
        print('skip(14 天内已更新)', file=sys.stderr)
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    all_items = []
    for src_id, url, src_name in SOURCES:
        print(f'抓取 {src_name} ...', file=sys.stderr)
        items = parse_feed(url, src_name)
        print(f'  得到 {len(items)} 条', file=sys.stderr)
        all_items.extend(items)
        time.sleep(1)

    # 写 last_updated.json(本仓库的 14 天间隔判断用)
    now = datetime.now(timezone.utc)
    last_updated = {
        'fetchedAt': now.isoformat(),
        'sources': [s[2] for s in SOURCES],
        'counts': {
            'caseStudies': len(all_items),
        },
    }
    with open(LAST_UPDATED_FILE, 'w', encoding='utf-8') as f:
        json.dump(last_updated, f, ensure_ascii=False, indent=2)
    print(f'写入 {LAST_UPDATED_FILE}', file=sys.stderr)

    output = {
        'fetchedAt': now.isoformat(),
        'count': len(all_items),
        'items': all_items,
    }
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f'写入 {OUTPUT_FILE} ({len(all_items)} 条)', file=sys.stderr)


if __name__ == '__main__':
    main()
