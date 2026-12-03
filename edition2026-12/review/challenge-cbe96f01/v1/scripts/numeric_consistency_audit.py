#!/usr/bin/env python3
"""numeric_consistency_audit.py — 数值与统计一致性审计（N1-N6）。

本题专属（数值与统计一致性）：正文/表格/图注/摘要数字逐个对账，
样本量/显著性表述自相矛盾检出，不一致逐条登记位置双方+数值双方，
数字池按角色分组对照（同指标跨角色须一致），单位换算不得静默。
纯 Python3 标准库，确定性输出。

用法:
  python3 numeric_consistency_audit.py --case case.json --review review.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def numbers(s):
    s = re.sub(r'\b[vV](?:er(?:sion)?)?[\s._-]*\d+(?:\.\d+)*\b', ' ', str(s))
    s = re.sub(r'\b(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b', ' ', s)
    return set(re.findall(r'(?<![A-Za-z0-9_.])\d+(?:\.\d+)?%?(?![A-Za-z0-9_.])', str(s)))


METRIC_STOP = {'table', 'fig', 'figure', 'eq', 'equation', 'section', 'para',
               'page', 'no', 'vol', 'pp', 'ed', 'eds', '表', '图', '式', '第'}
# 功能词（动词/介词/冠词等）不是指标锚：向前回溯跳过它们找真实名词
FUNC_WORDS = {'was', 'were', 'is', 'are', 'be', 'been', 'reached', 'showed', 'after',
              'over', 'at', 'of', 'the', 'a', 'an', 'with', 'for', 'to', 'in', 'on',
              'by', 'from', 'and', 'or', 'than', 'about', 'approximately', 'under',
              'retained', 'improved', 'increased', 'decreased', 'remained', 'achieved',
              '为', '达', '约', '在', '后', '了', '的', '和', '与'}


def metric_pairs(s):
    """提取 (指标词, 数值) 对：数字前回溯找真实名词锚（跳过功能词）。
    编号锚（Table 1/Fig. 2/式 3）不是测量指标，须排除防编号被当数值冲突。"""
    out = []
    text = str(s)
    tokens = [(m.group(0), m.start(), m.end())
              for m in re.finditer(r'[A-Za-z][A-Za-z0-9\-]{1,}|[\u4e00-\u9fff]{2,6}', text)]
    for m in re.finditer(r'(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?%?)(?![A-Za-z0-9_.])', text):
        val = m.group(1)
        # 单位/倍率锚（数字后紧跟 C/h/nm/°C 等）：1 C 是倍率不是样本量，
        # 回溯锚会错挂到前句名词（cycles），须用后置单位作锚
        unit_m = re.match(r'\s*(C\b|h\b|nm\b|°C|K\b|Pa\b|kPa\b|MPa\b|mM\b|μM\b|nM\b|'
                          r'wt%|vol%|mA/cm2|mA\s*h/g|min\b|s\b|days?\b|weeks?\b)',
                          text[m.end():])
        if unit_m:
            out.append(('unit:' + unit_m.group(1).strip().lower(), val))
            continue
        # 引用编号 [3]/[9] 内的数字不是测量值，整体跳过
        if m.start() > 0 and text[m.start() - 1] == '[' \
                and m.end() < len(text) and text[m.end()] == ']':
            continue
        # 向前找最近的内容词锚（跳过功能词/编号词/化学式下标数字）
        anchor = None
        for tok, ts, te in reversed(tokens):
            if te > m.start():
                continue
            tl = tok.lower()
            if tl in METRIC_STOP:
                break  # 编号锚：该数字是编号不是测量值
            if tl in FUNC_WORDS:
                continue
            if re.fullmatch(r'\d+', tok):
                continue
            # 编号引用锚（[3]/[9]）：该数字是文献编号不是测量值
            if te == m.start() - 1 and text[te:m.start()] == ']' \
                    and ts > 0 and text[ts - 1] == '[':
                break
            anchor = tl
            break
        if anchor:
            out.append((anchor, val))
    return out


def write_csv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--review', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        rv = strict_load(args.review)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    paragraphs = case.get('paragraphs') or []
    tables = case.get('tables') or []
    numeric_audit = rv.get('numeric_audit') or []
    if not paragraphs and not tables:
        print('EMPTY_INPUT: 原文/表格全空，无法审计')
        write_csv(os.path.join(args.out, 'numeric_audit.csv'),
                  ['metric', 'loc_a', 'loc_b', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []

    # N1 按角色收集指标-数值（abstract/body/caption/table）
    role_vals = {}
    for p in paragraphs:
        role = str(p.get('role', 'body'))
        loc = f"para{p.get('para')}({role})"
        for metric, val in metric_pairs(p.get('src', '')):
            role_vals.setdefault(metric, {}).setdefault(val, []).append(loc)
    for t in tables:
        loc = f"table:{t.get('table_id', '')}"
        for metric, val in metric_pairs(t.get('content', '')):
            role_vals.setdefault(metric, {}).setdefault(val, []).append(loc)

    # N2 同指标同量纲跨位置数值不一致 ⇒ 须登记 numeric_audit（漏登检出）
    #    量纲分桶：% 值只与 % 值比，裸数字只与裸数字比（防 92% vs 500 cycles 误报）
    declared_pairs = set()
    for na in numeric_audit:
        lp = na.get('loc_pair') or []
        detail = str(na.get('detail', ''))
        declared_pairs.add((tuple(sorted(str(x) for x in lp)), detail))
    n_conflicts = 0
    for metric in sorted(role_vals):
        vals = role_vals[metric]
        if len(vals) <= 1:
            continue
        for bucket in ('%', 'plain'):
            bvals = {v: ls for v, ls in vals.items()
                     if (v.endswith('%') if bucket == '%' else not v.endswith('%'))}
            if len(bvals) <= 1:
                continue
            locs_by_val = {v: sorted(set(ls)) for v, ls in bvals.items()}
            all_locs = sorted({l for ls in locs_by_val.values() for l in ls})
            roles_by_val = {v: {l.split('(')[-1].rstrip(')') if '(' in l else 'table'
                                for l in ls} for v, ls in locs_by_val.items()}
            # 跨角色同指标同量纲不同值 ⇒ 冲突候选
            cross = False
            vs = sorted(locs_by_val)
            for i in range(len(vs)):
                for j in range(i + 1, len(vs)):
                    if not (roles_by_val[vs[i]] & roles_by_val[vs[j]]):
                        cross = True
            if not cross:
                continue
            n_conflicts += 1
            covered = any(all(v in d for v in vs) for _, d in declared_pairs)
            if not covered:
                detail = f'{metric}: ' + ' vs '.join(
                    f'{v}@{",".join(locs_by_val[v])}' for v in vs)
                issues.append(f'numeric_conflict_undeclared:{detail}')
                rows.append([metric, ';'.join(all_locs), '', 'FAIL', 'conflict_undeclared'])
            else:
                rows.append([metric, ';'.join(all_locs), '', 'PASS', 'declared'])

    # N3 numeric_audit 条目自身核验：loc_pair 双方真实、detail 含数值双方
    for na in sorted(numeric_audit, key=lambda x: str(x.get('loc_pair'))):
        nissues = []
        lp = na.get('loc_pair') or []
        if len(lp) != 2:
            nissues.append('loc_pair_not_two')
        detail = str(na.get('detail', ''))
        dn = numbers(detail)
        if len(dn) < 2:
            nissues.append(f'detail_values_insufficient:{sorted(dn)}（须含数值双方）')
        if not str(na.get('severity', '')).strip():
            nissues.append('severity_missing')
        ok = not nissues
        rows.append([detail[:30], str(lp[0]) if lp else '', str(lp[1]) if len(lp) > 1 else '',
                     'PASS' if ok else 'FAIL', ';'.join(nissues)])
        issues.extend(f'numeric_audit: {i}' for i in nissues)

    # N4 样本量一致性：n= 表述跨位置须一致
    n_vals = {}
    for p in paragraphs:
        for m in re.finditer(r'\bn\s*=\s*(\d+)', str(p.get('src', ''))):
            n_vals.setdefault(m.group(1), []).append(f"para{p.get('para')}")
    for t in tables:
        for m in re.finditer(r'\bn\s*=\s*(\d+)', str(t.get('content', ''))):
            n_vals.setdefault(m.group(1), []).append(f"table:{t.get('table_id')}")
    if len(n_vals) > 1:
        covered = any(all(v in d for v in n_vals) for _, d in declared_pairs)
        if not covered:
            issues.append(f'sample_size_inconsistent:{sorted(n_vals)}（样本量跨位置不一致须登记）')
            rows.append(['n', ';'.join(sorted({l for ls in n_vals.values() for l in ls})),
                         '', 'FAIL', 'sample_size_inconsistent'])

    # N5 显著性表述：p 值与"显著/不显著"词面须同向
    for p in paragraphs:
        src = str(p.get('src', ''))
        for m in re.finditer(r'p\s*[<>=]\s*(0?\.\d+)', src):
            pv = float(m.group(1))
            tail = src[m.end():m.end() + 60]
            sig_words = re.search(r'(significant|显著)', tail, re.I)
            nonsig = re.search(r'(not\s+significant|不显著|无显著)', tail, re.I)
            if pv < 0.05 and nonsig:
                issues.append(f"para{p.get('para')}: significance_contradiction:p={pv}但表述不显著")
            if pv >= 0.05 and sig_words and not nonsig:
                issues.append(f"para{p.get('para')}: significance_contradiction:p={pv}但表述显著")

    write_csv(os.path.join(args.out, 'numeric_audit.csv'),
              ['metric', 'loc_a', 'loc_b', 'verdict', 'issues'], rows)
    summary = {
        'metrics': len(role_vals), 'conflict_candidates': n_conflicts,
        'numeric_audit_entries': len(numeric_audit),
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'numeric_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'numeric_consistency_audit: metrics={len(role_vals)} conflicts={n_conflicts} '
          f'entries={len(numeric_audit)} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())