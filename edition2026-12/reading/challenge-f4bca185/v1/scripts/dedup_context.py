#!/usr/bin/env python3
"""上下文感知去重判定（本题「合得对」核心：不同条件/来源上下文不可错并）。

用法:
    python3 dedup_context.py cleaned.csv --key substance,metric \
        --context temperature,pressure --source source_ref --value value_std \
        [--tol 0.01] [--ctx-tol 1.0]

判定键 = 规范化 key 字段 + 上下文桶(按 ctx-tol 分桶) + source_ref。
verdict 四值枚举:
    duplicate_record     同键同上下文同来源且数值一致 -> 建议合并(只出建议不删行)
    replicate_experiment 同 key 不同上下文/来源但数值可比 -> 保留全部标 replicate
    distinct_context     上下文字段不同 -> 禁止合并，写明差异字段
    scientific_conflict  同键同上下文同来源但换算后数值仍不一致 -> 两条都留待人工裁决

输出 dedup_suggestions.csv:
    group_key,row_ids,verdict,action,reason,differing_fields,rel_diff
另打印 counts.json 片段供 reconcile.py 对账（输出行数必须等于输入行数）。
"""
import argparse
import csv
import json
import sys
from collections import defaultdict


def norm(s):
    return ' '.join(str(s or '').strip().lower().split())


def fnum(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def bucket(v, tol):
    n = fnum(v)
    if n is None:
        return norm(v) or '<empty>'
    if tol <= 0:
        return str(n)
    return str(round(n / tol) * tol)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csvfile')
    ap.add_argument('--key', required=True)
    ap.add_argument('--context', default='')
    ap.add_argument('--source', default='')
    ap.add_argument('--value', default='')
    ap.add_argument('--tol', type=float, default=0.01, help='数值一致相对容差')
    ap.add_argument('--ctx-tol', type=float, default=1.0, help='上下文数值分桶容差')
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.csvfile, encoding='utf-8-sig')))
    keys = [k.strip() for k in a.key.split(',') if k.strip()]
    ctxs = [c.strip() for c in a.context.split(',') if c.strip()]
    idcol = 'row_id' if rows and 'row_id' in rows[0] else None

    groups = defaultdict(list)
    for i, r in enumerate(rows):
        rid = r.get(idcol) if idcol else i + 1
        kpart = '|'.join(norm(r.get(k)) for k in keys)
        cpart = '|'.join('%s=%s' % (c, bucket(r.get(c), a.ctx_tol)) for c in ctxs)
        spart = norm(r.get(a.source)) if a.source else ''
        groups[(kpart, cpart, spart)].append((rid, r))

    out, stats = [], defaultdict(int)
    for (kpart, cpart, spart), items in groups.items():
        gk = '%s|%s|%s' % (kpart, cpart, spart)
        rids = [str(x[0]) for x in items]
        if len(items) == 1:
            v, act, reason, diff, rd = 'unique', 'keep', '唯一键，无重复', '', ''
        else:
            vals = [fnum(x[1].get(a.value)) for x in items] if a.value else []
            nums = [v for v in vals if v is not None]
            if nums and (max(nums) - min(nums)) > a.tol * max(abs(max(nums)), 1e-12):
                rel = (max(nums) - min(nums)) / max(abs(sum(nums) / len(nums)), 1e-12)
                v, act = 'scientific_conflict', 'keep_all_pending_human_adjudication'
                reason = '判定键相同但标准化后数值不一致，字面换算不能替代科学裁决'
                diff, rd = a.value, round(rel, 6)
            else:
                v, act = 'duplicate_record', 'suggest_merge_keep_first_with_source'
                reason = '同物质同指标同上下文同来源且数值一致，判为重复录入（仅建议，不删行）'
                diff, rd = '', ''
        stats[v] += 1
        out.append([gk, ';'.join(rids), v, act, reason, diff, rd])

    # 跨上下文比较：同 key 不同 context/source 的组，显式标注禁止错并
    bykey = defaultdict(list)
    for (kpart, cpart, spart), items in groups.items():
        bykey[kpart].append((cpart, spart, items))
    for kpart, gl in bykey.items():
        if len(gl) < 2:
            continue
        for i in range(len(gl)):
            for j in range(i + 1, len(gl)):
                c1, s1, it1 = gl[i]
                c2, s2, it2 = gl[j]
                df = []
                d1 = dict(x.split('=', 1) for x in c1.split('|') if '=' in x)
                d2 = dict(x.split('=', 1) for x in c2.split('|') if '=' in x)
                for c in ctxs:
                    if d1.get(c) != d2.get(c):
                        df.append('%s:%s vs %s' % (c, d1.get(c), d2.get(c)))
                if s1 != s2:
                    df.append('source:%s vs %s' % (s1, s2))
                rids = [str(x[0]) for x in it1 + it2]
                v = 'distinct_context' if df else 'replicate_experiment'
                reason = ('上下文/来源不同，禁止合并' if df
                          else '同上下文不同实验记录，保留全部并标 replicate')
                stats[v] += 1
                out.append([kpart + '|CROSS', ';'.join(rids), v,
                            'do_not_merge' if df else 'keep_all_as_replicates',
                            reason, ';'.join(df), ''])

    with open('dedup_suggestions.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['group_key', 'row_ids', 'verdict', 'action', 'reason',
                    'differing_fields', 'rel_diff'])
        w.writerows(out)
    json.dump({'input_rows': len(rows), 'groups': len(groups),
               'verdicts': dict(stats)},
              open('dedup_counts.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('dedup_suggestions.csv: %d rows in, %d groups, verdicts=%s'
          % (len(rows), len(groups), dict(stats)))
    bad = stats.get('scientific_conflict', 0)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()