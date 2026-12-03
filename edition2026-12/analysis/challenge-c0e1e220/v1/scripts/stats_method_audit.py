#!/usr/bin/env python3
"""stats_method_audit.py — 统计假设 / 检验选择 / 效应量 CI / 多重比较 / 解读边界审计

题面点名的统计误用全部做成可执行拦截：
  三组塞两样本 t 检验、正态性方差齐性从未检验、非正态小样本套参数方法、
  只有 p 没有效应量 CI、p=0.04 写成"证明有效"、多重比较未校正、相关写因果。

判据：
  1. 假设先于检验：每个 test 必须引用 assumption_checks（正态性/方差齐性/独立性），
     缺引用 ⇒ FAIL；小样本(n<30)非正态却用参数检验 ⇒ FAIL（须非参数替代）。
  2. 设计与方法匹配：groups>=3 用 two-sample t ⇒ FAIL（须 ANOVA/Kruskal）；
     配对数据用独立样本检验 ⇒ FAIL；分类结果用连续检验 ⇒ FAIL。
  3. 效应量+CI 必报：每个 test 须 effect{type,value,ci}；只有 p ⇒ FAIL；
     CI 与检验结论一致（显著时 CI 不含 0/1，依效应类型）。
  4. 多重比较：tests>=2 须 multiple_correction（方法+校正后 p）；未校正 ⇒ FAIL。
  5. 解读边界：interpretation 不得含"证明有效/证实因果"（p 显著≠证明）；
     相关设计写因果 ⇒ FAIL；边界 p(0.04~0.06)写成明确结论 ⇒ FAIL；
     探索性亚组须标 exploratory。
  6. 复跑要素：random_seed / 环境版本 / 代码路径必须登记（换机器可复跑）。

用法:
  python3 stats_method_audit.py --analysis analysis.json [--out OUTDIR]

analysis.json: {assumption_checks:[{check_id,kind,result,passed,evidence_ref}],
  tests:[{test_id,comparison,groups_n,design:"independent|paired",data_type:"continuous|categorical",
          n_per_group,test,stat:{...},p,assumption_refs:[...],
          effect:{type,value,ci:[lo,hi]},multiple_correction:{method,p_adjusted}}],
  interpretation:[{question,answer,magnitude,certainty,boundary,design:"correlational|experimental",
                   exploratory:bool,p_boundary:bool}],
  reproducibility:{random_seed,env_versions,code_path}}
产物: assumption_audit.csv / test_selection.csv / effect_ci.csv / interpretation_audit.csv /
      stats_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
"""
import argparse
import csv
import json
import os
import re
import sys

PARAM_TESTS = ('t-test', 't_test', 'welch', 'student', 'anova', 'pearson', 'linear', 'z-test')
NONPARAM_TESTS = ('mann-whitney', 'wilcoxon', 'kruskal', 'spearman', 'friedman', 'chi2', 'fisher')
OVERCLAIM = re.compile(r'(证明有效|证实因果|证明了|prove[ns]?\s+(?:effective|causal)|'
                       r'确证|必然导致|definitively)', re.I)
CAUSAL_WORDS = re.compile(r'(导致|引起|造成|causes?|leads? to|因果)', re.I)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def is_param(test):
    t = (test or '').lower()
    return any(k in t for k in PARAM_TESTS) and not any(k in t for k in NONPARAM_TESTS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--analysis', required=True)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    data = load_json(a.analysis)
    assumptions = data.get('assumption_checks', [])
    tests = data.get('tests', [])
    interps = data.get('interpretation', [])
    repro = data.get('reproducibility', {})

    blocking, recovery = [], []
    empty_input = (len(tests) == 0)
    if empty_input:
        recovery.append('empty_tests: 无检验，不得宣称统计结论')

    # ---- 假设检查 ----
    ac_rows = []
    ac_ids = set()
    for ac in sorted(assumptions, key=lambda x: x.get('check_id', '')):
        cid = ac.get('check_id', '')
        ac_ids.add(cid)
        issues = []
        if not ac.get('kind'):
            issues.append('kind_missing')
        if 'passed' not in ac:
            issues.append('passed_missing')
        if not ac.get('evidence_ref'):
            issues.append('evidence_ref_missing（检查结果须留档可回查）')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'assumption:{cid}', ';'.join(issues)))
        ac_rows.append([cid, ac.get('kind', ''), str(ac.get('passed', '')), v, ';'.join(issues)])
    ac_by_id = {ac.get('check_id'): ac for ac in assumptions}

    # ---- 检验选择 ----
    sel_rows, eff_rows = [], []
    for t in sorted(tests, key=lambda x: x.get('test_id', '')):
        tid = t.get('test_id', '')
        issues = []
        test_name = (t.get('test') or '').lower()
        groups = t.get('groups_n', 2)
        design = t.get('design', 'independent')
        dtype = t.get('data_type', 'continuous')
        n = t.get('n_per_group')
        p = t.get('p')
        # 假设引用
        refs = t.get('assumption_refs', [])
        if not refs:
            issues.append('no_assumption_refs（假设必须先于检验）')
        normality_ok = None
        for r in refs:
            if r not in ac_ids:
                issues.append(f'assumption_ref_unknown:{r}')
            else:
                ac = ac_by_id[r]
                if 'normal' in (ac.get('kind') or '').lower():
                    normality_ok = ac.get('passed')
        # 设计匹配
        if groups >= 3 and ('t-test' in test_name or 't_test' in test_name or 'welch' in test_name):
            issues.append(f'three_groups_two_sample_t（{groups} 组须 ANOVA/Kruskal）')
        if design == 'paired' and ('independent' in test_name or 'welch' in test_name or 'student' in test_name):
            issues.append('paired_data_independent_test')
        if dtype == 'categorical' and is_param(test_name) and 'chi' not in test_name:
            issues.append('categorical_data_continuous_test')
        # 小样本非正态套参数
        if is_param(test_name) and normality_ok is False:
            if n is not None and n < 30:
                issues.append(f'nonnormal_small_n_parametric（n={n}<30 非正态须非参数）')
            else:
                recovery.append(f'nonnormal_large_n_parametric:{tid}（n={n} 中心极限定理可辩护但须注明）')
        # 效应量 + CI
        eff = t.get('effect', {})
        if not eff:
            issues.append('no_effect_size（只有 p 不够）')
        else:
            if eff.get('value') is None:
                issues.append('effect_value_missing')
            ci = eff.get('ci')
            if not ci or len(ci) != 2:
                issues.append('effect_ci_missing')
            elif p is not None:
                lo, hi = ci
                etype = (eff.get('type') or '').lower()
                null_val = 1.0 if ('ratio' in etype or 'or' == etype or 'rr' in etype) else 0.0
                significant = p < 0.05
                contains_null = lo <= null_val <= hi
                if significant and contains_null:
                    issues.append(f'ci_contains_null_but_significant（CI 与检验结论不一致）')
                if not significant and not contains_null:
                    issues.append('ci_excludes_null_but_nonsignificant')
            eff_rows.append([tid, eff.get('type', ''), str(eff.get('value', '')),
                             str(ci), 'PASS' if not any('effect' in i or 'ci_' in i for i in issues) else 'FAIL'])
        # 多重比较
        if len(tests) >= 2 and not t.get('multiple_correction'):
            issues.append('multiple_comparison_uncorrected')
        if p is None:
            issues.append('p_missing')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'test:{tid}', ';'.join(issues)))
        sel_rows.append([tid, t.get('test', ''), groups, design, dtype, n, p, v, ';'.join(issues)])

    # ---- 解读边界 ----
    int_rows = []
    for it in sorted(interps, key=lambda x: x.get('question', '')):
        q = it.get('question', '')
        issues = []
        ans = it.get('answer', '')
        if OVERCLAIM.search(ans + ' ' + it.get('magnitude', '')):
            issues.append('overclaim（p 显著≠证明有效）')
        if it.get('design') == 'correlational' and CAUSAL_WORDS.search(ans):
            issues.append('correlational_causal_language（相关不写因果）')
        if it.get('p_boundary') and re.search(r'(明确|显著|确定有|clearly)', ans):
            issues.append('boundary_p_definitive（边界 p 不得写明确结论）')
        if it.get('exploratory') and 'exploratory' not in json.dumps(it, ensure_ascii=False).lower():
            issues.append('exploratory_not_labeled')
        for field in ('magnitude', 'certainty', 'boundary'):
            if not it.get(field):
                issues.append(f'{field}_missing（三层解读须齐）')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'interpretation:{q[:20]}', ';'.join(issues)))
        int_rows.append([q[:40], it.get('design', ''), v, ';'.join(issues)])

    # ---- 复跑要素 ----
    repro_issues = []
    for k in ('random_seed', 'env_versions', 'code_path'):
        if not repro.get(k):
            repro_issues.append(f'{k}_missing')
    if repro_issues:
        blocking.append(('reproducibility', ';'.join(repro_issues)))

    checks = [
        ('assumptions_eq_rows', len(assumptions), len(ac_rows)),
        ('tests_eq_rows', len(tests), len(sel_rows)),
        ('tests_pass_eq_total', len(tests), sum(1 for r in sel_rows if r[7] == 'PASS')),
        ('effects_eq_tests_with_effect', sum(1 for t in tests if t.get('effect')), len(eff_rows)),
        ('interpretations_pass_eq_total', len(interps), sum(1 for r in int_rows if r[2] == 'PASS')),
        ('no_overclaim', 0, sum(1 for r in int_rows if 'overclaim' in r[3])),
        ('reproducibility_complete', 0, len(repro_issues)),
    ]
    rec_rows = []
    all_pass = True
    for nm, exp, act in checks:
        ok = (exp == act)
        all_pass &= ok
        rec_rows.append([nm, exp, act, 'PASS' if ok else 'FAIL'])
    for nm, detail in blocking:
        all_pass = False
        rec_rows.append([nm, '0_issues', detail, 'FAIL'])

    def wcsv(fn, header, rows):
        with open(os.path.join(a.out, fn), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    wcsv('assumption_audit.csv', ['check_id', 'kind', 'passed', 'verdict', 'issues'], ac_rows)
    wcsv('test_selection.csv',
         ['test_id', 'test', 'groups', 'design', 'data_type', 'n', 'p', 'verdict', 'issues'], sel_rows)
    wcsv('effect_ci.csv', ['test_id', 'effect_type', 'value', 'ci', 'verdict'], eff_rows)
    wcsv('interpretation_audit.csv', ['question', 'design', 'verdict', 'issues'], int_rows)
    wcsv('stats_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'stats_summary.json'), 'w', encoding='utf-8') as f:
        json.dump({'tests': len(tests), 'assumptions': len(assumptions),
                   'interpretations': len(interps), 'recovery': sorted(recovery),
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'stats_method_audit: tests={len(tests)} assumptions={len(assumptions)} '
          f'interps={len(interps)}; checks={len(rec_rows)} blocking={len(blocking)}')
    if empty_input:
        print('EMPTY_INPUT', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
