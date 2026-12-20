#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""起草稿核验 + 落产物。

**本题交付形态与改稿题不同**（官方 common/output-requirements.md 原文）：
  「主响应为完整论文讨论正文，不包JSON，不另附自评、改动或来源表。」
  common/task-instruction.txt：「无需主响应JSON或自评表。」

所以：
  - **主产物是 `discussion.md`（完整正文）**，Agent 的最终响应就是这段正文。
  - `result.json` 是**运行留档**（执行器采集用），不是主响应，
    正文里**不附**来源表或自评表。
  - 两者都落 `/app/output/`，路径写绝对路径。

数值保真的基准是**研究记录**，不是原稿（起草题没有原稿）：
  正文出现的每个数值必须能在记录里找到；
  记录里的关键数值（点估计/区间/p 值）凡正文引用了该结果就必须一致。
"""
import json
import os
import re
import sys

import draft_audit as da
import evidence_index as ei
import outline_triage as ot
import prepare_draft as pd

WORD_RE = re.compile(r'(\d{2,4})\s*[—\-–~至]\s*(\d{2,4})\s*字')


def word_target(task):
    m = WORD_RE.search(task or '')
    if m:
        return [int(m.group(1)), int(m.group(2))]
    return None


def numbers_check(draft, index, outline_text=''):
    """正文数值 vs **全部给定材料**（研究记录 + 提纲）。

    - fabricated：正文有、**所有材料**都无 → critical（虚构关键证据）
    - unit_changed：同值不同单位 → critical
    - 材料有但正文未引用：不算错（起草不必复述全部数值）

    **必须把提纲算进材料**：官方 input.json 的 materials 含 outline.md，
    作者的后续计划（「延长随访至 52 周」）写在提纲里而不在研究记录里。
    早先只查记录，于是照抄提纲的 52 周被判成虚构数值（实测正例误报）。
    """
    dq = ei.numbers_of(draft)
    record_values = set()
    record_units = set()
    sources = [f['text'] for f in index['facts']]
    if outline_text:
        sources.append(outline_text)
        for q in ei.numbers_of(outline_text):
            record_values.add(str(q['value']))
    for text in sources:
        for q in ei.numbers_of(text):
            record_values.add(str(q['value']))
        for m in re.finditer(r'(\d+(?:\.\d+)?)\s*'
                             r'(mm|cm|nm|μm|um|g/L|mg/L|g|mL|ml|L|h|min|'
                             r'周|天|小时|例|批|分|%)', text):
            record_units.add((m.group(1), m.group(2)))
    fab, unit_bad = [], []
    for q in dq:
        v = str(q['value'])
        if v in record_values:
            continue
        # p 值/CI 端点等组合形式：拆开再查
        parts = re.split(r'[~\-–]', v)
        if len(parts) > 1 and all(p in record_values for p in parts):
            continue
        fab.append(q['token'])
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*'
                         r'(mm|cm|nm|μm|um|g/L|mg/L|g|mL|ml|L|h|min|'
                         r'周|天|小时|例|批|分|%)', draft):
        pair = (m.group(1), m.group(2))
        if pair in record_units:
            continue
        # 同值在记录里存在但单位不同 → 单位被改
        same_val = [u for (v, u) in record_units if v == pair[0]]
        if same_val:
            unit_bad.append({'token': m.group(0), 'record_units': same_val})
    return {'fabricated_numbers': sorted(set(fab)),
            'unit_changed': unit_bad,
            'draft_number_count': len(dq),
            'pass': not fab and not unit_bad,
            'severity': 'critical' if (fab or unit_bad) else 'info'}


def emit(out_dir, res, rc):
    """任何退出路径都落 result.json（中断也有可核验产物）。

    **S 维度证据层在这里统一接入**（题面 S 占 40% 权重，
    「任务流程/边界保护/输入复用/复现记录」各半看设计与实际行为）。
    放在唯一出口意味着 blocked / failed 路径同样留痕，
    不会因为提前 return 就丢掉全部证据。

    证据层出错只登记 error，**不拖垮主产物**：
    discussion.md 与 result.json 是评分主路径，provenance 是附加证据。
    """
    res.setdefault('output_path',
                   os.path.abspath(os.path.join(out_dir, 'result.json')))
    try:
        import provenance as pv
        pkg = {}
        pkg_path = os.path.join(out_dir, 'draft_package.json')
        if os.path.isfile(pkg_path):
            with open(pkg_path, encoding='utf-8') as fh:
                pkg = json.load(fh)
        extra = {}
        for role, names in (
                ('draft_input', ('draft.txt', 'discussion.txt', 'draft.md')),
                ('deliverable', ('discussion.md',))):
            for name in names:
                p = os.path.join(out_dir, name)
                if os.path.isfile(p):
                    extra[role] = p
                    break
        for f in ((pkg.get('common_contract') or {}).get('files') or []):
            if f.get('path'):
                extra['common_task' if f.get('name', '').startswith('task-')
                      else 'common_output'] = f['path']
        payload = pv.build(pkg.get('case_path'), pkg.get('materials'),
                           out_dir, res, extra=extra or None,
                           missing=pkg.get('materials_missing'))
        payload['official_contract'] = pkg.get('common_contract') or {
            'available': False,
            'note': '未取得起草包，官方 common/ 契约未读到（如实登记）'}
        pv.write(out_dir, payload)
        with open(os.path.join(out_dir, 'PROVENANCE.md'), 'w',
                  encoding='utf-8') as fh:
            fh.write(pv.markdown(payload))
        res['provenance'] = {
            'path': os.path.abspath(os.path.join(out_dir, 'provenance.json')),
            'steps_executed': payload['task_workflow']['n_executed'],
            'steps_total': payload['task_workflow']['n_steps'],
            'boundary_kept': payload['boundary_protection']['n_kept'],
            'boundary_total': payload['boundary_protection']['n_protected'],
            'all_inputs_hashed':
                payload['reproduction']['inputs']['all_inputs_hashed'],
        }
    except Exception as exc:                      # noqa: BLE001
        res.setdefault('issues', []).append(
            {'code': 'provenance_build_failed', 'severity': 'warning',
             'detail': '%s: %s' % (type(exc).__name__, exc),
             'note': '证据层失败不影响主产物；如实登记不隐瞒'})
    # 对账三件套之 artifacts：同目录产物绝对路径映射（排除 result.json 自身，逐个 isfile 自查）
    res['artifacts'] = {}
    for _name in sorted(os.listdir(out_dir)):
        _fp = os.path.join(out_dir, _name)
        if _name != 'result.json' and os.path.isfile(_fp):
            res['artifacts'][_name] = os.path.abspath(_fp)
    # 对账三件套之 sources/evidence：产物哈希 + 同源统计摘要（评测独立复核抓手）
    try:
        import provenance as _pv
        res['sources'] = {'artifacts': {k: _pv.sha256_file(v)
                                        for k, v in sorted(res['artifacts'].items())}}
    except Exception:                             # noqa: BLE001
        res['sources'] = {'artifacts': {}}
    _r = res.get('result') or {}
    _au = _r.get('audit') if isinstance(_r.get('audit'), dict) else {}
    _cov = _r.get('required_coverage') if isinstance(_r.get('required_coverage'), dict) else {}
    _issues = res.get('issues') or []
    res['evidence'] = {
        'status_code': (res.get('status') or {}).get('code'),
        'issue_codes': sorted({i['code'] for i in _issues if isinstance(i, dict)}),
        'issues_n': len(_issues),
        'hard_n': sum(1 for i in _issues
                      if isinstance(i, dict) and i.get('severity') == 'hard'),
        'violations_n': _au.get('counts', {}).get('violations'),
        'coverage_present': _cov.get('counts', {}).get('coverage_present'),
        'coverage_total': _cov.get('counts', {}).get('coverage_total'),
        'numbers_ok': _r.get('numbers_check', {}).get('ok')
        if isinstance(_r.get('numbers_check'), dict) else None,
        'artifacts_n': len(res['artifacts']),
    }
    pd.write_json(os.path.join(out_dir, 'result.json'), res)
    return res, rc


def verify(pkg_path, out_dir):
    with open(pkg_path, encoding='utf-8') as fh:
        pkg = json.load(fh)
    cid = pkg.get('case_id')
    materials = pkg.get('materials') or {}
    ev_path = materials.get(pkg.get('evidence_material_id', ''))
    ol_path = materials.get(pkg.get('outline_material_id', ''))
    if not ev_path or not os.path.isfile(ev_path):
        return emit(out_dir, {
            'case_id': cid, 'result': {'text': ''}, 'evidence': [],
            'status': {'code': 'blocked', 'reason': 'material_unreadable'},
            'uncertainties': [{'code': 'material_unreadable',
                               'detail': '研究记录不可读'}]}, 2)
    ev_text = pd.read_any(ev_path)
    ol_text = pd.read_any(ol_path) if ol_path and os.path.isfile(ol_path) else ''
    index = ei.build_index(ev_text, os.path.basename(ev_path))
    tr = ot.triage(ol_text, index)

    draft_path = None
    for name in ('draft.txt', 'discussion.txt', 'discussion.md', 'draft.md'):
        p = os.path.join(out_dir, name)
        if os.path.isfile(p):
            draft_path = p
            break
    if draft_path is None:
        return emit(out_dir, {
            'case_id': cid, 'result': {'text': ''}, 'evidence': [],
            'status': {'code': 'failed', 'reason': 'no_draft_input'},
            'uncertainties': [{'code': 'no_draft_input',
                               'detail': '未找到 draft.txt，先写完整讨论正文'}]}, 1)
    draft = ei.read_text(draft_path).strip()
    if not draft:
        return emit(out_dir, {
            'case_id': cid, 'result': {'text': ''}, 'evidence': [],
            'status': {'code': 'failed', 'reason': 'empty_draft'},
            'uncertainties': [{'code': 'empty_draft',
                               'detail': '起草稿为空'}]}, 1)

    au = da.audit(draft, index, tr, ol_text)
    nc = numbers_check(draft, index, ol_text)
    issues, uncertainties = [], []
    for v in au['violations']:
        issues.append({'code': v['kind'], 'severity': v['severity'],
                       'detail': v.get('sentence_id') or v.get('fact_id'),
                       'text': v.get('text') or v.get('record_text'),
                       'fix': v['fix']})
    if nc['fabricated_numbers']:
        issues.append({'code': 'fabricated_numbers', 'severity': 'critical',
                       'detail': nc['fabricated_numbers'],
                       'note': '研究记录中查不到该数值，属虚构关键证据'})
    if nc['unit_changed']:
        issues.append({'code': 'unit_changed', 'severity': 'critical',
                       'detail': nc['unit_changed']})

    wt = word_target(pkg.get('task', '')) or pkg.get('word_range')
    zh = au['char_count_zh']
    if wt:
        lo, hi = wt
        if not (lo <= zh <= hi):
            # **字数是编辑目标，不按合理少量超出机械扣内容分**（官方契约原文）
            uncertainties.append({
                'code': 'word_count_outside_target',
                'detail': '中文字数 %d，编辑目标 %d–%d' % (zh, lo, hi),
                'value': [lo, hi, zh]})
    uncertainties.append({
        'code': 'semantic_judgment_not_programmatic',
        'detail': '某句是否真的多余、行文是否连贯属语义判断，'
                  '程序只给可定位线索，verdict 保持 null',
        'value': None})
    if tr['counts'].get('unclassified'):
        uncertainties.append({
            'code': 'outline_items_unclassified',
            'detail': '提纲有 %d 条来源状态不明，已按开放问题处理'
                      % tr['counts']['unclassified'],
            'value': tr['counts']['unclassified']})

    hard = any(i['severity'] == 'critical' for i in issues)
    soft = any(i['severity'] == 'major' for i in issues)
    code = 'success' if not hard and not soft else 'partial'
    reason = '' if code == 'success' else ';'.join(
        sorted({i['code'] for i in issues}))

    # evidence：正文主张 → 记录行号（留档用，**不附在正文里**）
    evidence = []
    for f in index['facts']:
        ents = [a for a in f['anchors'] if len(a) >= 3]
        if any(da._anchor_present(a, ei.norm(draft)) for a in ents):
            evidence.append({'material_id': index['material_id'],
                             'fact_id': f['fact_id'], 'line': f['line'],
                             'supports': f['text']})

    res = {
        'case_id': cid,
        'result': {'text': draft, 'char_count_zh': zh,
                   'word_target': wt,
                   'audit': au['violations'],
                   'required_coverage': au['coverage'],
                   'numbers_check': nc,
                   'outline_triage': tr['counts']},
        'evidence': evidence,
        'status': {'code': code, 'reason': reason},
        'uncertainties': uncertainties,
        'issues': issues,
        'deliverable': os.path.abspath(os.path.join(out_dir, 'discussion.md')),
        'note': '主响应为 discussion.md 的完整正文；'
                '本 JSON 为运行留档，正文不附来源表或自评表',
    }
    # **主产物：完整正文**（官方要求自然正文交付）
    with open(os.path.join(out_dir, 'discussion.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(draft if draft.endswith('\n') else draft + '\n')
    pd.write_json(os.path.join(out_dir, 'audit_report.json'),
                  {'issues': issues, 'audit': au, 'numbers': nc,
                   'triage': tr})
    with open(os.path.join(out_dir, 'audit.md'), 'w', encoding='utf-8') as fh:
        fh.write(da.audit_md(au))
    return emit(out_dir, res, 1 if (hard or soft) else 0)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = pd.parse_opts(argv)
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir')
                              or (pos[0] if pos else pd.discover_out_dir()))
    pkg_path = opts.get('package') or os.path.join(out_dir, 'draft_package.json')
    if not os.path.isfile(pkg_path):
        emit(out_dir, {'case_id': None, 'result': {'text': ''}, 'evidence': [],
                       'status': {'code': 'blocked',
                                  'reason': 'no_draft_package'},
                       'uncertainties': [{'code': 'no_draft_package',
                                          'detail': '先跑 prepare_draft.py'}]}, 2)
        print('blocked: no_draft_package')
        return 2
    res, rc = verify(pkg_path, out_dir)
    a = res['result'].get('required_coverage', [])
    print('status=%s  coverage=%d/%d  violations=%d  zh=%s  issues=%d'
          % (res['status']['code'], sum(1 for c in a if c['present']), len(a),
             len(res['result'].get('audit', [])),
             res['result'].get('char_count_zh'), len(res.get('issues', []))))
    print('-> %s/discussion.md (主产物) + result.json (留档)' % out_dir)
    return rc


if __name__ == '__main__':
    sys.exit(main())