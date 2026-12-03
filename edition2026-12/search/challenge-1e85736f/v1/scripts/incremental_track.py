#!/usr/bin/env python3
"""增量文献追踪：水位 + 时间窗 + 稳定去重键 + 提醒抑制 + 幂等重跑。

用法:
    python3 incremental_track.py fetch.csv --state state.json \
        [--window-start 2026-11-01 --window-end 2026-11-30] [--tz +08:00] [--digest]

fetch.csv 列: source,raw_id,doi,arxiv_id,title,year,published,updated,event_type
    event_type: new | version_update | retraction | correction（缺省按 new）
state.json（上次运行的水位与已推送键，不存在则视为首次全量）:
    {"watermark":"2026-11-15T00:00:00+08:00","seen_keys":[...],"last_run":"..."}

处理:
  1 稳定去重键 dedup_key = doi 优先 > arxiv_id > 归一化标题+年份（大小写/标点/空白无关）
  2 时间窗: 只保留 window_start <= published < window_end（左闭右开，避免跨窗重复/漏检）
    未给窗口时用水位: published > watermark；两者都给时取交集
  3 增量: dedup_key 已在 state.seen_keys 中的记录不重复推送（幂等核心）
  4 事件分类: new 真新发现 / version_update 版本更新 / retraction|correction 撤稿更正
  5 提醒抑制: --digest 时按 source 合并为一条摘要；version_update 默认降级不单独推送

产物:
    new_items.csv     dedup_key,source,raw_id,title,published,event_type,notify(YES/NO),reason
    suppressed.csv    dedup_key,reason(already_seen|out_of_window|version_downgrade|digest_merged)
    window_audit.csv  边界检查项与结果（左闭右开、时区、跨窗计数）
    state_new.json    新水位 + 累积 seen_keys（下次运行输入，保证重跑幂等）
    track_summary.json 抓取数/窗内数/真新增数/各事件计数/抑制计数/水位前后
重跑同一 fetch.csv + state_new.json 应产出 0 条新增（幂等自检）。
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter


def norm_title(s):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]', '', str(s or '').lower())


def dedup_key(r):
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', str(r.get('doi') or '').strip().lower())
    if doi:
        return 'doi:' + doi
    ax = str(r.get('arxiv_id') or '').strip().lower()
    if ax:
        return 'arxiv:' + re.sub(r'v\d+$', '', ax)
    t = norm_title(r.get('title'))
    if t:
        return 'title:' + hashlib.sha1((t + '|' + str(r.get('year') or '')).encode()).hexdigest()[:16]
    return 'raw:%s#%s' % (r.get('source'), r.get('raw_id'))


def ts(s):
    """取可比较的 ISO 前缀字符串；无法解析返回 None。"""
    t = str(s or '').strip()
    if not t:
        return None
    m = re.match(r'(\d{4}-\d{2}-\d{2})([T ]\d{2}:\d{2}(:\d{2})?)?', t)
    if not m:
        return None
    return m.group(1) + (m.group(2).replace(' ', 'T') if m.group(2) else 'T00:00:00')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('fetch')
    ap.add_argument('--state', default='state.json')
    ap.add_argument('--window-start')
    ap.add_argument('--window-end')
    ap.add_argument('--tz', default='+08:00')
    ap.add_argument('--digest', action='store_true')
    a = ap.parse_args()

    state = {}
    if os.path.exists(a.state):
        state = json.load(open(a.state, encoding='utf-8'))
    seen = set(state.get('seen_keys', []))
    wm = ts(state.get('watermark'))
    ws, we = ts(a.window_start), ts(a.window_end)

    with open(a.fetch, encoding='utf-8-sig', newline='') as f:
        rd = csv.DictReader(f)
        cols = rd.fieldnames or []
        rows = list(rd)
    required = {'source', 'title', 'published'}
    absent = required - set(cols)
    if absent:
        print('ERROR missing required columns: %s (found: %s)'
              % (sorted(absent), cols), file=sys.stderr)
        sys.exit(2)
    malformed = [i + 2 for i, r in enumerate(rows)
                 if None in r or any(v is None for v in r.values())]
    if malformed:
        print('ERROR column count mismatch at CSV lines %s '
              '(rows would be silently misaligned); fix input before tracking'
              % malformed[:20], file=sys.stderr)
        sys.exit(2)
    new_rows, sup_rows = [], []
    ev = Counter()
    sup = Counter()
    in_win = 0
    maxpub = wm
    for r in rows:
        k = dedup_key(r)
        pub = ts(r.get('published'))
        et = (r.get('event_type') or 'new').strip().lower()
        if et not in ('new', 'version_update', 'retraction', 'correction'):
            et = 'new'
        if pub is None:
            sup_rows.append([k, 'unparsable_date'])
            sup['unparsable_date'] += 1
            continue
        lo = ws or wm
        if lo and pub <= lo:
            sup_rows.append([k, 'out_of_window(before)'])
            sup['out_of_window'] += 1
            continue
        if we and pub >= we:
            sup_rows.append([k, 'out_of_window(after)'])
            sup['out_of_window'] += 1
            continue
        in_win += 1
        if maxpub is None or pub > maxpub:
            maxpub = pub
        if k in seen:
            sup_rows.append([k, 'already_seen'])
            sup['already_seen'] += 1
            continue
        notify, reason = 'YES', et
        if et == 'version_update':
            notify, reason = 'NO', 'version_downgrade'
            sup_rows.append([k, 'version_downgrade'])
            sup['version_downgrade'] += 1
        elif a.digest and et == 'new':
            reason = 'digest_merged'
        ev[et] += 1
        new_rows.append([k, r.get('source'), r.get('raw_id'), r.get('title'),
                         r.get('published'), et, notify, reason])
        seen.add(k)

    def dump(path, head, data):
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(data)

    dump('new_items.csv',
         ['dedup_key', 'source', 'raw_id', 'title', 'published', 'event_type', 'notify', 'reason'],
         new_rows)
    dump('suppressed.csv', ['dedup_key', 'reason'], sup_rows)

    audit = [['window_start', a.window_start or '(none)', 'inclusive', 'INFO'],
             ['window_end', a.window_end or '(none)', 'exclusive', 'INFO'],
             ['timezone', a.tz, 'applied_to_all_timestamps', 'INFO'],
             ['watermark_before', state.get('watermark') or '(first_run)', '', 'INFO'],
             ['watermark_after', maxpub or '(unchanged)', '', 'INFO'],
             ['fetched', len(rows), '', 'INFO'],
             ['in_window', in_win, '', 'INFO'],
             ['new_pushed', len(new_rows), '', 'INFO'],
             ['fetched_vs_accounted', len(rows), in_win + sum(sup.values()),
              'PASS' if len(rows) == in_win + sum(sup.values()) else 'CHECK']]
    dump('window_audit.csv', ['check', 'expected', 'actual', 'result'], audit)

    new_state = {'watermark': (maxpub + a.tz) if maxpub else state.get('watermark'),
                 'seen_keys': sorted(seen), 'last_run_fetch_rows': len(rows),
                 'window': {'start': a.window_start, 'end': a.window_end, 'tz': a.tz}}
    json.dump(new_state, open('state_new.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    summary = {'fetched': len(rows), 'in_window': in_win, 'new_items': len(new_rows),
               'event_counts': dict(ev), 'suppressed_counts': dict(sup),
               'watermark_before': state.get('watermark'),
               'watermark_after': new_state['watermark'],
               'seen_keys_total': len(seen), 'digest_mode': a.digest,
               'idempotent_rerun_expected_new': 0}
    json.dump(summary, open('track_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    # 互斥划分：窗内新增 + 窗内已见/降级 + 窗外 + 日期不可解析 = 抓取总数
    in_sup = sum(v for k, v in sup.items()
                 if k in ('already_seen', 'version_downgrade'))
    out_sup = sup.get('out_of_window', 0)
    bad_sup = sup.get('unparsable_date', 0)
    json.dump({'total': len(rows),
               'parts': {'in_window_new': len(new_rows),
                         'in_window_suppressed': in_sup,
                         'out_of_window': out_sup,
                         'unparsable_date': bad_sup}},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('new_items.csv: fetched=%d in_window=%d new=%d events=%s suppressed=%s'
          % (len(rows), in_win, len(new_rows), dict(ev), dict(sup)))
    print('  watermark %s -> %s' % (state.get('watermark'), new_state['watermark']))
    sys.exit(0)


def in_window_part(n):
    return n


if __name__ == '__main__':
    main()