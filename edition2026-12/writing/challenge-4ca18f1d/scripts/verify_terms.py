#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立核验器：**不采信产物自报的任何值**。

与 build_terms 的关系是**互相独立**：
  build_terms 负责产出，verify_terms 负责**重新到材料里取证**再判。
  它不读 raw/auto-result.json 的结论，只读七产物 + 原始材料，
  逐条把 quote 拿回来源里找、把 support_type 重新分类、把 status 重新推。

覆盖的判据（编号与 SKILL.md 异常表一一对应）：
  V01 七产物齐全（空数组也必须留文件）
  V02 每条 quote 逐字命中来源材料（防编者转述）
  V03 quote 不含转述框架
  V04 excerpt_id 在该 source 中真实存在
  V05 support_type 与重新分类结果一致（防自报升档）
  V06 status 与证据档位一致（仅 term_usage 不得 collected）
  V07 evidence_ids / term_id 双向关联完整
  V08 来源按作品去重，同论文不同入口不重复计数
  V09 term_id 保留（audit/maintain 不得静默删条目）
  V10 合并必须记录去向（merged_from / merged_into）
  V11 修订必须有 before 与 after
  V12 四种读不到状态不混用
  V13 不得为凑数编造（definition 为空却标 collected → 违规）
  V14 pending 必须写明缺口
  V15 raw/ 原始输出存在
  V16 不同概念未被强行合并
  V17 网络声明与实际一致（离线不得声称已联网检索）

退出码：0 全通过 / 1 有 critical / 2 输入不可用 / 3 只有 warning
"""
import json
import os
import sys

import build_terms as bt
import prepare_terms as pt
import term_core as tc

SEVEN = ('terms.json', 'pending.json', 'sources.json', 'evidence.json',
         'changes.json', 'run-log.json', 'summary.md')


def rj(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def issue(code, severity, detail, **kw):
    d = {'code': code, 'severity': severity, 'detail': detail}
    d.update(kw)
    return d


def load_outputs(d):
    got, missing = {}, []
    for f in SEVEN:
        p = os.path.join(d, f)
        if not os.path.isfile(p):
            missing.append(f)
            continue
        if f.endswith('.json'):
            try:
                got[f] = rj(p)
            except Exception as e:
                missing.append('%s(unparsable:%s)' % (f, type(e).__name__))
        else:
            got[f] = pt.read_text(p)
    return got, missing


def material_pool(pkg):
    """**重新**从原始材料建回查池，不用产物里的 sources.json。

    这一点很关键：若用产物自报的 sources.json 当基准，
    产物把 quote 和 source 一起改写了就会自证通过（假核验）。
    """
    sobj = pkg.get('sources') or {}
    texts = []
    by_id = {}
    for s in sobj.get('sources', []) or []:
        by_id[s.get('source_id')] = s
        for ex in s.get('excerpts', []) or []:
            if ex.get('quote'):
                texts.append(ex['quote'])
    for name in sorted(pkg.get('source_cards') or {}):
        texts.append(pkg['source_cards'][name])
    return by_id, texts


def verify(pkg, out_dir):
    issues = []
    got, missing = load_outputs(out_dir)
    if missing:
        issues.append(issue('V01_outputs_incomplete', 'critical', missing))
    if 'terms.json' not in got or 'evidence.json' not in got:
        return {'pass': False, 'issues': issues, 'checked': 0,
                'status_hint': 'outputs_unusable'}
    terms = got['terms.json'].get('terms', []) or []
    pend = (got.get('pending.json') or {}).get('terms', []) or []
    ev = (got['evidence.json'].get('evidence', []) or [])
    srcs_out = (got.get('sources.json') or {}).get('sources', []) or []
    changes = (got.get('changes.json') or {}).get('changes', []) or []
    log = got.get('run-log.json') or {}
    all_terms = terms + pend
    by_id, texts = material_pool(pkg)
    ev_by_id = {e.get('evidence_id'): e for e in ev if e.get('evidence_id')}
    terms_by_id = {t.get('term_id'): t for t in all_terms if t.get('term_id')}

    # ---- V02/V03/V04/V05 逐条证据重新取证
    for e in ev:
        eid = e.get('evidence_id')
        q = e.get('quote') or ''
        vb = tc.quote_verbatim(q, texts)
        if not vb['verbatim']:
            issues.append(issue('V02_quote_not_verbatim', 'critical',
                                '引文在原始材料中查不到', evidence_id=eid))
        if vb['paraphrase_cues']:
            issues.append(issue('V03_paraphrase_in_quote', 'critical',
                                vb['paraphrase_cues'], evidence_id=eid))
        sid = e.get('source_id')
        src = by_id.get(sid)
        if src is None:
            issues.append(issue('V04_source_unknown', 'critical', sid,
                                evidence_id=eid))
        else:
            ex_ids = {x.get('excerpt_id') for x in src.get('excerpts', []) or []}
            if e.get('excerpt_id') and ex_ids and e['excerpt_id'] not in ex_ids:
                issues.append(issue('V04_excerpt_unknown', 'critical',
                                    e['excerpt_id'], evidence_id=eid,
                                    source_id=sid))
        t = terms_by_id.get(e.get('term_id')) or {}
        cls = tc.classify_support(q, t.get('zh', ''), t.get('en', ''))
        if e.get('support_type') != cls['support_type']:
            issues.append(issue('V05_support_type_mismatch', 'critical',
                                {'reported': e.get('support_type'),
                                 'recomputed': cls['support_type']},
                                evidence_id=eid))

    # ---- V06/V13/V14 逐条术语重推状态
    for t in all_terms:
        tid = t.get('term_id')
        rows = [e for e in ev if e.get('term_id') == tid]
        st = tc.term_status(rows)
        if t.get('status') != st['status']:
            issues.append(issue('V06_status_mismatch', 'critical',
                                {'reported': t.get('status'),
                                 'recomputed': st['status'],
                                 'reason': st['status_reason']}, term_id=tid))
        if t.get('status') == 'collected' and not (t.get('definition') or '').strip():
            issues.append(issue('V13_collected_without_definition', 'critical',
                                '标 collected 却没有定义正文', term_id=tid))
        if t.get('status') == 'pending' and not (t.get('status_reason') or '').strip():
            issues.append(issue('V14_pending_without_reason', 'critical',
                                '待补证未写明缺口', term_id=tid))
        # V07 关联双向
        for eid in t.get('evidence_ids', []) or []:
            if eid not in ev_by_id:
                issues.append(issue('V07_dangling_evidence_ref', 'critical',
                                    eid, term_id=tid))
            elif ev_by_id[eid].get('term_id') != tid:
                issues.append(issue('V07_evidence_backref_mismatch', 'critical',
                                    {'term': tid,
                                     'evidence_points_to':
                                         ev_by_id[eid].get('term_id')},
                                    evidence_id=eid))
    for e in ev:
        if e.get('term_id') not in terms_by_id:
            issues.append(issue('V07_orphan_evidence', 'critical',
                                e.get('term_id'), evidence_id=e.get('evidence_id')))

    # ---- V08 来源去重：**重新算**，不采信产物自报的 work_count
    # 基准必须与产物**同一次材料解析**：产物是阻塞空表（0 来源）而本次
    # 重建 pkg 因冻结回落变 ready（6 作品）时，拿 6 比 0 是假 critical。
    # 判据看**产物本身**是否为空表，不看本次重建的 pkg 状态。
    dd = tc.dedupe_sources((pkg.get('sources') or {}).get('sources', []) or [])
    seen_works = {}
    for s in srcs_out:
        k = tc.work_key(s)
        if k in seen_works:
            issues.append(issue('V08_source_double_counted', 'critical',
                                {'work_key': k,
                                 'source_ids': [seen_works[k], s.get('source_id')]}))
        seen_works[k] = s.get('source_id')
    reported = (got.get('sources.json') or {}).get('work_count')
    empty_artifact = (not all_terms and not ev and not srcs_out)
    if reported is not None and not empty_artifact and reported != dd['count']:
        issues.append(issue('V08_work_count_mismatch', 'critical',
                            {'reported': reported, 'recomputed': dd['count']}))
    elif reported is not None and empty_artifact and dd['count']:
        issues.append(issue('V08_baseline_not_comparable', 'warning',
                            '产物为阻塞空表，本次重建材料含回落来源，'
                            '数量基准不可比，跳过核对（如实记录）',
                            reported=reported, recomputed=dd['count']))

    # ---- V09 term_id 保留（audit/maintain）
    mode = pkg.get('mode')
    if mode in ('audit', 'maintain'):
        old_ids = {t.get('term_id') for t in
                   (pkg.get('existing_library') or {}).get('terms', []) or []}
        new_ids = set(terms_by_id)
        merged_away = {c.get('merged_from') for c in changes
                       if c.get('kind') == 'merged' and c.get('merged_from')}
        lost = sorted(old_ids - new_ids - merged_away)
        if lost:
            issues.append(issue('V09_term_id_silently_dropped', 'critical', lost))
        # V10 合并留痕
        for c in changes:
            if c.get('kind') == 'merged':
                if not c.get('merged_from') or not c.get('merged_into'):
                    issues.append(issue('V10_merge_without_trace', 'critical',
                                        c.get('change_id')))
        # V11 修订前后值
        for c in changes:
            if c.get('kind') in ('status_revision', 'mapping_revision',
                                 'boundary_revision', 'merged',
                                 'evidence_upgraded', 'source_deduped'):
                if 'before' not in c or 'after' not in c:
                    issues.append(issue('V11_revision_without_before_after',
                                        'critical', c.get('change_id')))
                elif c.get('before') is None:
                    issues.append(issue('V11_revision_before_null', 'critical',
                                        c.get('change_id')))

    # ---- V12 四种读不到状态不混用
    for s in srcs_out:
        st = s.get('access_state')
        if st not in tc.READ_STATES:
            issues.append(issue('V12_unknown_access_state', 'critical',
                                {'source_id': s.get('source_id'), 'state': st}))
        raw = by_id.get(s.get('source_id')) or {}
        if raw.get('access_state') and st != raw['access_state']:
            issues.append(issue('V12_access_state_altered', 'critical',
                                {'source_id': s.get('source_id'),
                                 'material': raw['access_state'], 'output': st}))
        # concept_mismatch 必须有材料依据，不能拿来当"读不到"的替身
        if st == 'concept_mismatch' and not (raw.get('concept_mismatch_note')
                                             or s.get('concept_mismatch_note')):
            issues.append(issue('V12_concept_mismatch_unjustified', 'critical',
                                s.get('source_id')))

    # ---- V16 不同概念未被强行合并
    for c in changes:
        if c.get('kind') != 'merged':
            continue
        b = c.get('before') or {}
        kt, dt = b.get('kept') or {}, b.get('dropped') or {}
        distinct, why = bt.concepts_distinct(kt.get('en'), dt.get('en'))
        if distinct:
            issues.append(issue('V16_distinct_concepts_merged', 'critical',
                                {'kept': kt.get('en'), 'dropped': dt.get('en'),
                                 'why': why}, change_id=c.get('change_id')))

    # ---- V15 raw/
    if not os.path.isfile(os.path.join(out_dir, 'raw', 'auto-result.json')):
        issues.append(issue('V15_raw_output_missing', 'critical', 'raw/auto-result.json'))

    # ---- V17 网络声明
    if log.get('network_used') and pkg.get('network_policy') == 'offline_materials_only':
        issues.append(issue('V17_network_policy_violated', 'critical',
                            log.get('network_used')))
    if not log:
        issues.append(issue('V17_run_log_empty', 'critical', 'run-log.json 无内容'))

    crit = [i for i in issues if i['severity'] == 'critical']
    warn = [i for i in issues if i['severity'] == 'warning']
    # **空输入不得虚假成功**：产物为诚实空表（无任何术语/证据/来源）时，
    # 核验「空表结构合规」可以 pass，但必须显式标 empty_input，
    # 且退出码不得为 0（没有实质核验对象 ≠ 核验通过）。
    # 判据看产物本身，不看本次重建 pkg 的状态（回落可能让它变 ready）。
    empty_input = (not all_terms and not ev and not srcs_out)
    if empty_input:
        issues.append(issue('V00_empty_input_blocked', 'warning',
                            '案例阻塞，产物为诚实空表；无实质核验对象'))
        warn = [i for i in issues if i['severity'] == 'warning']
    return {'pass': not crit, 'issues': issues,
            'checked': len(all_terms), 'evidence_checked': len(ev),
            'critical': len(crit), 'warning': len(warn),
            'status_hint': ('empty_input' if empty_input else
                            'all_pass' if not issues else
                            'critical_found' if crit else 'warning_only')}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = pt.parse_opts(argv)
    out = opts.get('out') or opts.get('outputs')
    case = opts.get('case')
    if not out or not case:
        print('用法: verify_terms.py --case <input.json> --out <产物目录>')
        return 2
    try:
        c = pt.read_json(os.path.abspath(case))
    except Exception as e:
        print('blocked: case_unreadable %s' % type(e).__name__)
        return 2
    pkg, _ = pt.build_package(os.path.abspath(case), c,
                              os.path.abspath(out))
    if pkg['status'] == 'blocked':
        # 材料缺失时也要能核验"是否诚实落了空表"，不能直接放行
        pass
    r = verify(pkg, os.path.abspath(out))
    print(json.dumps(r, ensure_ascii=False, indent=1, sort_keys=True))
    if r['status_hint'] == 'outputs_unusable':
        return 2
    if r['critical']:
        return 1
    if r['status_hint'] == 'empty_input':
        # 诚实空表结构合规，但无实质核验对象 → 不得报 0（虚假成功）
        return 3
    if r['warning']:
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())