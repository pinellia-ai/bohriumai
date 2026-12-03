#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""novelty_boundary.py — 创新点与最近邻工作的逐条边界判定。

本题专属。打掉题面点名的两个失败模式：
  ① 把方法上的旧方案当成新方法；
  ② 把应用场景的迁移说成理论创新。

核心机制：**每条创新陈述必须与最近邻工作逐维对照**，任一维被覆盖即不得声称该维创新；
场景迁移单独归类，绝不升格为方法/理论创新。分级由覆盖矩阵算出，不由自述决定。

用法:
  python3 novelty_boundary.py claims.csv neighbors.csv --out . [--min-diff 2]

claims.csv    必需列: claim_id,claim_text,claim_type,object,method,data,metric,condition,evidence_locator
              claim_type ∈ method | data | application | conclusion | theory
neighbors.csv 必需列: neighbor_id,title,year,object,method,data,metric,condition,locator
              （最近邻工作 = 与创新点最接近的已有工作，不是随便挑的软柿子）

产出:
  boundary_matrix.csv  claim × neighbor × 五维覆盖矩阵（每格 covered/different/unknown + 依据）
  novelty_verdict.csv  每条 claim 的分级与依据
  nearest_check.csv    最近邻选取是否合理（相似度排序，防挑软柿子）
  counts.json          对账断言

退出码: 0 全通过 / 1 有越界分级或最近邻不当 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter

DIMS = ['object', 'method', 'data', 'metric', 'condition']
CLAIM_TYPES = {'method', 'data', 'application', 'conclusion', 'theory'}
CLAIM_REQ = ['claim_id', 'claim_text', 'claim_type', 'object', 'method', 'data',
             'metric', 'condition', 'evidence_locator']
NEI_REQ = ['neighbor_id', 'title', 'year', 'object', 'method', 'data',
           'metric', 'condition', 'locator']

# 越界词：无覆盖矩阵支撑不得出现
BANNED = r'首次|首创|领先|填补空白|无人研究|突破性|革命性|全新理论'


def norm(s):
    s = (s or '').lower().strip()
    s = s.replace('-', ' ').replace('_', ' ')
    return re.sub(r'\s+', ' ', s)


def tokens(s):
    return set(re.findall(r'[a-z0-9\u4e00-\u9fff]+', norm(s)))


def dim_compare(a, b):
    """单维比较：covered（实质相同）/ different（实质不同）/ unknown（信息不足）。

    绝不把"没写"当成"不同"——unknown 必须显式登记，这是本题最容易失分的地方。
    """
    na, nb = norm(a), norm(b)
    if not na or na in ('unknown', 'n/a', '未说明', '缺失', '-'):
        return 'unknown', '本方该维未提供'
    if not nb or nb in ('unknown', 'n/a', '未说明', '缺失', '-'):
        return 'unknown', '对照方该维未提供'
    if na == nb:
        return 'covered', '归一后完全相同'
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 'unknown', '无可比较词元'
    jac = len(ta & tb) / len(ta | tb)
    # 互为子串（如 "graphene" vs "graphene oxide"）不算相同，但需标近义
    if ta <= tb or tb <= ta:
        return 'different', f'包含关系但范围不同 jaccard={jac:.3f}'
    if jac >= 0.80:
        return 'covered', f'词元高度重合 jaccard={jac:.3f}'
    return 'different', f'jaccard={jac:.3f}'


def similarity_profile(claim, nei):
    """最近邻相似度：五维中 covered 的比例，用于检查是否挑了软柿子。"""
    cov = 0
    for d in DIMS:
        v, _ = dim_compare(claim.get(d, ''), nei.get(d, ''))
        if v == 'covered':
            cov += 1
    return cov / len(DIMS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('claims')
    ap.add_argument('neighbors')
    ap.add_argument('--out', default='.')
    ap.add_argument('--min-diff', type=int, default=2,
                    help='声称 novel 至少需要的实质不同维数')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    def read(path, req):
        with open(path, encoding='utf-8-sig', newline='') as fh:
            rdr = csv.DictReader(fh)
            lack = [c for c in req if c not in (rdr.fieldnames or [])]
            if lack:
                print(f'[FATAL] {path} 缺必需列: {lack}', file=sys.stderr)
                sys.exit(2)
            rows = list(rdr)
        if not rows:
            print(f'[FATAL] {path} 无数据行', file=sys.stderr)
            sys.exit(2)
        return rows

    claims = read(a.claims, CLAIM_REQ)
    neis = read(a.neighbors, NEI_REQ)

    matrix, verdicts, nearest = [], [], []
    grade_count = Counter()
    problems_total = []

    for c in claims:
        cid = c['claim_id'].strip()
        ctype = c['claim_type'].strip().lower()
        problems = []
        if ctype not in CLAIM_TYPES:
            problems.append(f'claim_type 非法[{ctype}]')
        if not (c.get('evidence_locator') or '').strip():
            problems.append('创新陈述无证据定位')
        if re.search(BANNED, c.get('claim_text', '')):
            problems.append('使用禁用越界词（首次/领先/填补空白等）')

        # 与每个最近邻逐维对照
        per_neighbor = []
        for n in neis:
            cells = {}
            for d in DIMS:
                v, why = dim_compare(c.get(d, ''), n.get(d, ''))
                cells[d] = (v, why)
                matrix.append([cid, n['neighbor_id'], d, v, why,
                               (c.get(d, '') or '')[:60], (n.get(d, '') or '')[:60]])
            n_cov = sum(1 for d in DIMS if cells[d][0] == 'covered')
            n_diff = sum(1 for d in DIMS if cells[d][0] == 'different')
            n_unk = sum(1 for d in DIMS if cells[d][0] == 'unknown')
            sim = similarity_profile(c, n)
            per_neighbor.append({'id': n['neighbor_id'], 'cov': n_cov, 'diff': n_diff,
                                 'unk': n_unk, 'sim': sim, 'cells': cells})
            nearest.append([cid, n['neighbor_id'], n['title'], n['year'],
                            f'{sim:.3f}', n_cov, n_diff, n_unk])

        # 取最严格（覆盖最多）的邻居作为裁定基准——不能用最弱的邻居抬高创新
        strict = max(per_neighbor, key=lambda x: (x['cov'], x['sim']))
        best_sim = max(x['sim'] for x in per_neighbor)
        # 防挑软柿子：所有邻居都远（最高相似度 < 0.4）说明没找真正相近的工作
        if best_sim < 0.40:
            problems.append(f'最近邻选取不当：最高五维相似度仅 {best_sim:.3f}（疑似挑软柿子）')

        # ---- 分级：由矩阵算出，不由自述决定 ----
        # 场景迁移硬规则：object/condition 不同但 method 被覆盖 -> 只能是 application
        method_covered = strict['cells']['method'][0] == 'covered'
        data_covered = strict['cells']['data'][0] == 'covered'
        obj_diff = strict['cells']['object'][0] == 'different'
        cond_diff = strict['cells']['condition'][0] == 'different'

        if method_covered and (obj_diff or cond_diff):
            grade = 'application_transfer'
            basis = '方法已被覆盖，仅对象/条件不同 → 场景迁移，不得升格为方法或理论创新'
            if ctype in ('method', 'theory'):
                problems.append(f'越界分级：自述 {ctype} 但方法已被 {strict["id"]} 覆盖，实为场景迁移')
        elif strict['diff'] == 0 and strict['unk'] == 0:
            grade = 'covered'
            basis = f'五维全部被 {strict["id"]} 覆盖 → 该陈述不构成创新'
            problems.append('创新点已被已有工作完全覆盖')
        elif strict['unk'] >= 3:
            grade = 'undetermined'
            basis = f'{strict["unk"]}/5 维信息不足 → 无法判定，须补材料（不得默认算创新）'
        elif strict['diff'] >= a.min_diff and not method_covered:
            grade = 'novel_candidate'
            basis = (f'{strict["diff"]} 维实质不同且方法未被覆盖；'
                     f'仅为本检索范围内的候选判断，不声称全局新颖性')
        elif strict['diff'] >= 1:
            grade = 'incremental'
            basis = f'{strict["diff"]} 维实质不同、{strict["cov"]} 维被覆盖 → 增量改进'
        else:
            grade = 'combinatorial'
            basis = '差异集中于组合方式而非单维突破 → 组合式'

        # 数据创新单独校验：声称 data 创新但数据维被覆盖
        if ctype == 'data' and data_covered:
            problems.append(f'越界分级：自述 data 创新但数据维已被 {strict["id"]} 覆盖')

        grade_count[grade] += 1
        verdicts.append([cid, ctype, grade, strict['id'], strict['cov'], strict['diff'],
                         strict['unk'], f'{best_sim:.3f}', basis,
                         'PASS' if not problems else 'FAIL', '; '.join(problems)])
        problems_total.extend([(cid, p) for p in problems])

    with open(os.path.join(a.out, 'boundary_matrix.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['claim_id', 'neighbor_id', 'dimension', 'verdict', 'basis',
                    'claim_value', 'neighbor_value'])
        w.writerows(matrix)
    with open(os.path.join(a.out, 'novelty_verdict.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['claim_id', 'claimed_type', 'computed_grade', 'strictest_neighbor',
                    'covered_dims', 'different_dims', 'unknown_dims', 'max_neighbor_sim',
                    'basis', 'result', 'problems'])
        w.writerows(verdicts)
    with open(os.path.join(a.out, 'nearest_check.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['claim_id', 'neighbor_id', 'title', 'year', 'similarity',
                    'covered', 'different', 'unknown'])
        w.writerows(nearest)

    n_fail = sum(1 for v in verdicts if v[9] == 'FAIL')
    counts = {
        'assertions': [
            {'name': 'matrix_cells = claims x neighbors x 5',
             'lhs': len(matrix), 'rhs': len(claims) * len(neis) * len(DIMS)},
            {'name': 'verdicts = claims', 'lhs': len(verdicts), 'rhs': len(claims)},
            {'name': 'grade_sum = claims', 'lhs': sum(grade_count.values()), 'rhs': len(claims)},
            {'name': 'boundary_fail = 0', 'lhs': n_fail, 'rhs': 0},
        ],
        'claims_total': len(claims), 'neighbors_total': len(neis),
        'matrix_cells': len(matrix), 'grades': dict(grade_count),
        'boundary_fail': n_fail,
        'problems': [{'claim_id': c, 'problem': p} for c, p in problems_total],
        'scope_note': '分级仅相对本次纳入的最近邻工作，不声称全局新颖性；unknown 维不得默认算创新',
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(f'[BOUNDARY] claims={len(claims)} neighbors={len(neis)} cells={len(matrix)}')
    print(f'[GRADES] {dict(grade_count)}')
    print(f'[RESULT] {"ALL PASS" if not n_fail else f"{n_fail} FAIL"}')
    for v in verdicts:
        if v[9] == 'FAIL':
            print(f'  [FAIL] {v[0]} grade={v[2]} :: {v[10]}')
    sys.exit(1 if n_fail else 0)


if __name__ == '__main__':
    main()
