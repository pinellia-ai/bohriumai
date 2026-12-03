#!/usr/bin/env python3
"""search_protocol_audit.py — 检索式与纳排协议前置审计（Q1-Q7）。

本题专属（系统性文献综述五环节之前两环）：研究问题结构化（PICO）、
检索式留档（数据库/字段/布尔逻辑/同义词/时间/语言限制+每段意图）、
**协议前瞻冻结**（纳排标准 v1 版本化先于筛选，中途放宽须版本记录+重判）、
纳排条款化可判定（条款号/优先级/冲突处理）。
纯 Python3 标准库，确定性输出。

用法:
  python3 search_protocol_audit.py --case case.json --review review.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

PICO = ('population', 'intervention', 'comparison', 'outcome')
CRITERIA_KINDS = ('inclusion', 'exclusion')


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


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

    question = str(case.get('research_question', '')).strip()
    protocol = rv.get('protocol') or {}
    screening = rv.get('screening_log') or []
    if not question and not protocol:
        print('EMPTY_INPUT: 研究问题/协议全空，无法审计')
        write_csv(os.path.join(args.out, 'protocol_audit.csv'),
                  ['item', 'check', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []

    # Q1 研究问题结构化（PICO 四要素）
    qs = protocol.get('question_structure') or {}
    if isinstance(qs, str):
        # 字符串形式须含四要素词面
        for k in PICO:
            if not re.search(k, qs, re.I):
                recovery.append(f'question_structure 缺 {k} 要素词面，请人工确认')
        rows.append(['question_structure', 'PICO', 'PASS', 'string_form'])
    else:
        for k in PICO:
            if not str(qs.get(k, '')).strip():
                issues.append(f'pico_missing:{k}')
        rows.append(['question_structure', 'PICO',
                     'PASS' if all(str(qs.get(k, '')).strip() for k in PICO) else 'FAIL',
                     ';'.join(f'missing:{k}' for k in PICO if not str(qs.get(k, '')).strip())])

    # Q2 检索式留档：每条须 source/query/fields/time/language/intent
    search_log = protocol.get('search_log') or []
    if not search_log:
        issues.append('search_log_empty（检索式须留档）')
    for i, s in enumerate(search_log):
        sissues = []
        for fld in ('source', 'query', 'fields', 'time_range', 'language'):
            v = s.get(fld)
            if v in (None, '', []):
                sissues.append(f'search_field_missing:{fld}')
        # 布尔逻辑/同义词：query 须有 AND/OR 或受控词说明
        q = str(s.get('query', ''))
        if q and not re.search(r'\b(AND|OR|NOT)\b', q) and not s.get('synonyms'):
            sissues.append('query_no_boolean_or_synonyms（检索式退化成一个关键词串）')
        if not str(s.get('intent', '')).strip():
            sissues.append('search_intent_missing（每段检索式须说明意图）')
        ok = not sissues
        rows.append([f'search{i+1}', 'search_log', 'PASS' if ok else 'FAIL', ';'.join(sissues)])
        issues.extend(f'search{i+1}: {x}' for x in sissues)

    # Q3 纳排条款化：每条须 id/kind/rule/可判定
    criteria = protocol.get('criteria') or []
    crit_ids = set()
    if not criteria:
        issues.append('criteria_empty（纳排标准须条款化）')
    for c in criteria:
        cid = str(c.get('id', ''))
        cissues = []
        if not cid or cid in crit_ids:
            cissues.append(f'criteria_id_bad:{cid}')
        crit_ids.add(cid)
        kind = str(c.get('kind', ''))
        if kind not in CRITERIA_KINDS:
            cissues.append(f'criteria_kind_unknown:{kind}')
        if not str(c.get('rule', '')).strip():
            cissues.append(f'criteria_rule_empty:{cid}')
        ok = not cissues
        rows.append([cid, 'criteria', 'PASS' if ok else 'FAIL', ';'.join(cissues)])
        issues.extend(f'{cid}: {x}' for x in cissues)

    # Q4 协议前瞻冻结：criteria_version 存在且 frozen_before_screening
    ver = str(protocol.get('criteria_version', ''))
    if not ver:
        issues.append('criteria_version_missing（纳排标准须版本化）')
    if not protocol.get('frozen_before_screening'):
        issues.append('protocol_not_frozen（标准须先于筛选冻结，防中途悄悄放宽）')

    # Q5 中途变更须版本记录+重判受影响项
    changes = protocol.get('criteria_changes') or []
    for ch in changes:
        chissues = []
        if not str(ch.get('from_version', '')) or not str(ch.get('to_version', '')):
            chissues.append('change_version_missing')
        if not ch.get('rejudged_records'):
            chissues.append('change_without_rejudge（标准变更须重判受影响项）')
        if not str(ch.get('reason', '')).strip():
            chissues.append('change_reason_missing')
        ok = not chissues
        rows.append([str(ch.get('to_version', '')), 'criteria_change',
                     'PASS' if ok else 'FAIL', ';'.join(chissues)])
        issues.extend(f'change:{x}' for x in chissues)

    # Q6 筛选引用的标准号须真实存在（防凭空标准号）
    for s in screening:
        crit = str(s.get('criteria', ''))
        if crit and crit not in crit_ids and crit != 'included':
            issues.append(f"screening_criteria_unknown:{s.get('paper')}:{crit}")
            rows.append([str(s.get('paper', '')), 'criteria_ref', 'FAIL', f'unknown:{crit}'])

    # Q7 条款优先级与冲突处理约定
    if criteria and not str(protocol.get('criteria_priority', '')).strip():
        recovery.append('criteria_priority 未声明，条款冲突时处理顺序请人工确认')

    write_csv(os.path.join(args.out, 'protocol_audit.csv'),
              ['item', 'check', 'verdict', 'issues'], rows)
    summary = {
        'search_entries': len(search_log), 'criteria': len(criteria),
        'criteria_version': ver, 'changes': len(changes),
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'protocol_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'search_protocol_audit: searches={len(search_log)} criteria={len(criteria)} '
          f'version={ver} blocking={len(issues)} recovery={len(recovery)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())