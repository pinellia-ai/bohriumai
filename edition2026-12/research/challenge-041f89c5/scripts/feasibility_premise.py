#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feasibility_premise.py — 可行性结论的前提逐条核查（带条件裁定）。

本题专属。打掉题面点名的失败模式：可行性判断只给一句"技术路线可行"。

硬规则：**每个前提必须是 sourced（有来源）/ assumed（明确标为假设）/ unknown（无法确定）
三态之一**；sourced 必须给可核定位；assumed 必须给验证方式与失效后果；
unknown 不得被当作满足。裁定由前提状态算出，不由自述决定。

用法:
  python3 feasibility_premise.py premises.csv --out . [--have have.json]

premises.csv 必需列:
  premise_id,category,statement,status,source_locator,need,have,verification,
  failure_impact,mitigation
  category ∈ data | compute | equipment | time | personnel | method | ethics
  status   ∈ sourced | assumed | unknown
  need/have 为可比较的量（数字或带单位字符串；留空表示未提供）

产出:
  premise_audit.csv   逐条前提三态判定 + 缺口 + 缓解路径
  risk_register.csv   失败风险登记（按严重度排序）
  feasibility.json    带条件的可行性裁定（go / conditional / hold）
  counts.json         对账断言

退出码: 0 全通过 / 1 存在无来源/无缓解的硬缺口 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter

REQ = ['premise_id', 'category', 'statement', 'status', 'source_locator',
       'need', 'have', 'verification', 'failure_impact', 'mitigation']
CATS = {'data', 'compute', 'equipment', 'time', 'personnel', 'method', 'ethics'}
STATES = {'sourced', 'assumed', 'unknown'}
# 伦理/合规与数据可得性是硬约束：不满足直接 hold，不可用"假设"绕过
HARD_CATS = {'ethics', 'data'}


def num(s):
    """从带单位字符串取首个数值，用于 need/have 量化比较。取不到返回 None。"""
    m = re.search(r'-?\d+(?:\.\d+)?', (s or '').replace(',', ''))
    return float(m.group(0)) if m else None


def gap_of(need, have):
    """量化缺口。返回 (state, detail)。非数值则做存在性判断，绝不猜数。"""
    n, h = num(need), num(have)
    if n is not None and h is not None:
        if h >= n:
            return 'met', f'have {h:g} >= need {n:g}'
        return 'short', f'缺口 {n - h:g}（need {n:g} / have {h:g}）'
    if not (have or '').strip():
        return 'unspecified', 'have 未提供，无法判断是否满足'
    if not (need or '').strip():
        return 'unspecified', 'need 未提供，无法量化比较'
    nn, nh = (need or '').strip().lower(), (have or '').strip().lower()
    if nn == nh:
        return 'met', '定性描述一致'
    return 'qualitative', f'非数值条件：need[{need}] vs have[{have}]，须人工确认'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('premises')
    ap.add_argument('--out', default='.')
    ap.add_argument('--have', default='')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    with open(a.premises, encoding='utf-8-sig', newline='') as fh:
        rdr = csv.DictReader(fh)
        lack = [c for c in REQ if c not in (rdr.fieldnames or [])]
        if lack:
            print(f'[FATAL] premises.csv 缺必需列: {lack}', file=sys.stderr)
            sys.exit(2)
        rows = list(rdr)
    if not rows:
        print('[FATAL] premises.csv 无数据行', file=sys.stderr)
        sys.exit(2)

    have_map = {}
    if a.have and os.path.isfile(a.have):
        have_map = json.load(open(a.have, encoding='utf-8'))

    audit, risks = [], []
    states = Counter()
    cats = Counter()
    hard_block = []
    for r in rows:
        pid = r['premise_id'].strip()
        cat = r['category'].strip().lower()
        st = r['status'].strip().lower()
        problems = []
        if cat not in CATS:
            problems.append(f'category 非法[{cat}]')
        if st not in STATES:
            problems.append(f'status 非法[{st}]（必须 sourced/assumed/unknown）')
            st = 'unknown'
        states[st] += 1
        cats[cat] += 1

        # 三态各自的硬性要求
        if st == 'sourced' and not (r.get('source_locator') or '').strip():
            problems.append('标 sourced 但无来源定位（等于无来源）')
        if st == 'assumed':
            if not (r.get('verification') or '').strip():
                problems.append('标 assumed 但未给验证方式')
            if not (r.get('failure_impact') or '').strip():
                problems.append('标 assumed 但未给失效后果')
        if st == 'unknown' and cat in HARD_CATS:
            problems.append(f'硬约束类别 {cat} 状态 unknown，不得视为满足')

        need = r.get('need', '')
        have = r.get('have', '') or have_map.get(pid, '')
        gstate, gdetail = gap_of(need, have)
        if gstate in ('short', 'unspecified'):
            if not (r.get('mitigation') or '').strip():
                problems.append('存在缺口但无缓解路径')
            if cat in HARD_CATS:
                hard_block.append({'premise_id': pid, 'category': cat, 'gap': gdetail})

        # 严重度：硬约束缺口 critical / 假设未验证 high / 一般缺口 medium / 无缺口 low
        if cat in HARD_CATS and gstate in ('short', 'unspecified'):
            sev = 'critical'
        elif st == 'assumed' and gstate != 'met':
            sev = 'high'
        elif st == 'unknown':
            sev = 'high'
        elif gstate in ('short', 'unspecified', 'qualitative'):
            sev = 'medium'
        else:
            sev = 'low'
        if sev != 'low':
            risks.append([pid, cat, sev, st, gdetail,
                          r.get('failure_impact', ''), r.get('mitigation', ''),
                          r.get('verification', '')])

        audit.append([pid, cat, r['statement'], st, r.get('source_locator', ''),
                      need, have, gstate, gdetail, sev,
                      'PASS' if not problems else 'FAIL', '; '.join(problems)])

    order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    risks.sort(key=lambda x: order.get(x[2], 9))

    with open(os.path.join(a.out, 'premise_audit.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['premise_id', 'category', 'statement', 'status', 'source_locator',
                    'need', 'have', 'gap_state', 'gap_detail', 'severity', 'result', 'problems'])
        w.writerows(audit)
    with open(os.path.join(a.out, 'risk_register.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['premise_id', 'category', 'severity', 'status', 'gap',
                    'failure_impact', 'mitigation', 'verification'])
        w.writerows(risks)

    n_fail = sum(1 for x in audit if x[10] == 'FAIL')
    n_assumed = states['assumed']
    n_unknown = states['unknown']
    # 裁定：硬阻断 -> hold；有假设/未知 -> conditional（必须列出条件）；否则 go
    if hard_block:
        verdict = 'hold'
        basis = f'{len(hard_block)} 项硬约束（数据/伦理）未满足，不可用假设绕过'
    elif n_assumed or n_unknown or any(x[2] == 'medium' for x in risks):
        verdict = 'conditional'
        basis = (f'{n_assumed} 项假设 + {n_unknown} 项未知；'
                 f'结论仅在 risk_register.csv 所列条件成立时有效')
    else:
        verdict = 'go'
        basis = '全部前提有来源且量化满足'

    feas = {
        'verdict': verdict, 'basis': basis,
        'premises_total': len(rows), 'states': dict(states), 'categories': dict(cats),
        'hard_blockers': hard_block,
        'conditions': [x[0] for x in risks if x[2] in ('critical', 'high')],
        'risks_by_severity': dict(Counter(x[2] for x in risks)),
        'audit_fail': n_fail,
        'scope_note': '本裁定仅针对本次登记的前提与所给条件，不声称项目整体必然成功',
    }
    json.dump(feas, open(os.path.join(a.out, 'feasibility.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    counts = {
        'assertions': [
            {'name': 'audited = premises_total', 'lhs': len(audit), 'rhs': len(rows)},
            {'name': 'state_sum = premises_total', 'lhs': sum(states.values()), 'rhs': len(rows)},
            {'name': 'category_sum = premises_total', 'lhs': sum(cats.values()), 'rhs': len(rows)},
            {'name': 'sourced_without_locator = 0',
             'lhs': sum(1 for x in audit if x[3] == 'sourced' and not x[4].strip()), 'rhs': 0},
            {'name': 'gap_without_mitigation = 0',
             'lhs': sum(1 for x in audit if x[7] in ('short', 'unspecified')
                        and '无缓解路径' in x[11]), 'rhs': 0},
            {'name': 'premise_fail = 0', 'lhs': n_fail, 'rhs': 0},
        ],
        'feasibility_verdict': verdict,
        'states': dict(states), 'hard_blockers': len(hard_block),
        'risks_total': len(risks), 'audit_fail': n_fail,
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(f'[PREMISE] total={len(rows)} states={dict(states)}')
    print(f'[RISK] {len(risks)} 项 severity={dict(Counter(x[2] for x in risks))}')
    print(f'[VERDICT] {verdict} :: {basis}')
    print(f'[RESULT] {"ALL PASS" if not n_fail else f"{n_fail} FAIL"}')
    for x in audit:
        if x[10] == 'FAIL':
            print(f'  [FAIL] {x[0]} {x[11]}')
    sys.exit(1 if n_fail else 0)


if __name__ == '__main__':
    main()
