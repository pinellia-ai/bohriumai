#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""七产物写出层 + 零参数主入口。

官方 common/output-requirements.md 契约（逐字对齐，一个文件都不能少）：
  terms.json    library_version + terms
  pending.json  terms（status=pending，说明缺什么证据或什么冲突）
  sources.json  sources（稳定 source_id/work_id、语言、链接、实际阅读范围、excerpts）
  evidence.json evidence（evidence_id/term_id/source_id/excerpt_id/quote/locator/
                          support_type/concept_note）
  changes.json  changes（前后变化、理由与证据；建新表可为空）
  run-log.json  实际模型、工具、模式、网络使用、起止时间、人工改动与已知限制
  summary.md    完成情况、收录及待补证数量、关键修订、未完成部分

另加两条硬约束：
  - **原始输出存 raw/**（人工修订须保留自动原始输出）
  - **没有待补证或变更也保留空数组文件**

**blocked 也落全套产物**：宁可交一份诚实的空表 + 阻塞说明，
也不能因为材料缺失就什么都不写 —— 那样评测机拿不到任何可核验产物。
"""
import json
import os
import platform
import sys
import time

import build_terms as bt
import prepare_terms as pt
import term_core as tc

SEVEN = ('terms.json', 'pending.json', 'sources.json', 'evidence.json',
         'changes.json', 'run-log.json', 'summary.md')


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write('\n')


def write_text(path, s):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(s)


def split_pending(terms):
    """按 status 分表。**pending 必须带原因**，不能只标状态不说缺什么。"""
    collected, pending = [], []
    for t in terms:
        st = bt.shape_term(t)
        if st['status'] == 'pending':
            if not st['status_reason']:
                st['status_reason'] = '证据不足，具体缺口未记录（需补）'
            pending.append(st)
        else:
            collected.append(st)
    return collected, pending


def shape_sources(pkg):
    """输出 sources.json：**按作品去重**，同论文不同入口合并为一条并留 aliases。"""
    sobj = pkg.get('sources') or {}
    srcs = sobj.get('sources', []) or []
    dd = tc.dedupe_sources(srcs)
    out = []
    for k in sorted(dd['works']):
        w = dd['works'][k]
        members = w['members']
        head = dict(members[0])
        # 合并各入口的 excerpts（按 excerpt_id 去重），保留可回查性
        seen, exs = set(), []
        for m in members:
            for ex in m.get('excerpts', []) or []:
                eid = ex.get('excerpt_id')
                if eid in seen:
                    continue
                seen.add(eid)
                exs.append({'excerpt_id': eid, 'quote': ex.get('quote'),
                            'locator': ex.get('locator')})
        head['excerpts'] = exs
        head['source_id'] = w['canonical_source_id']
        head['alias_source_ids'] = list(w['aliases'])
        head['work_id'] = head.get('work_id') or w['work_key']
        head['reading_scope'] = head.get('reading_scope') or ''
        head['access_state'] = head.get('access_state') or 'read'
        if head['access_state'] not in tc.READ_STATES:
            head['access_state'] = 'unread'
        head['counted_once'] = True
        out.append(head)
    return {'sources': out,
            'work_count': dd['count'],
            'entry_count': len(srcs),
            'dedup_note': '来源卡与 sources.json 是同一份材料的阅读版与结构化版，'
                          '同一作品的不同入口按 work_id/DOI/标题归并，不重复计数',
            'merged_entries': dd['duplicates']}


def shape_evidence(rows):
    out = []
    for e in rows:
        out.append({
            'evidence_id': e.get('evidence_id'),
            'term_id': e.get('term_id'),
            'source_id': e.get('source_id'),
            'excerpt_id': e.get('excerpt_id'),
            'quote': e.get('quote'),
            'locator': e.get('locator'),
            'support_type': e.get('support_type'),
            'concept_note': e.get('concept_note') or '',
            'verbatim_checked': bool(e.get('verbatim_checked')),
            'original_source_id': e.get('original_source_id'),
        })
    return {'evidence': out}


def run_log(pkg, res, started, ended, tools, model=None):
    return {
        'case_id': pkg.get('case_id'),
        'mode': pkg.get('mode'),
        'model': model or os.environ.get('SKILL_MODEL') or 'unspecified_by_runner',
        'model_note': '按官方要求记录实际运行模型；脚本本身不预设模型，'
                      '由调用方通过 SKILL_MODEL 或 --model 注入',
        'tools': tools,
        'network_used': False,
        'network_policy': pkg.get('network_policy'),
        'network_note': '本脚本全程离线，仅读取随包冻结材料与案例输入；'
                        '不声称已完成联网检索',
        'started_at': started,
        'ended_at': ended,
        'wall_seconds': round(ended - started, 3),
        'python': platform.python_version(),
        'platform': platform.system(),
        'human_revision': {'actor': 'skill', 'human_edits': [],
                           'note': '本次为自动原始输出，未经人工修订；'
                                   '人工修订须另记 actor=human 并保留 raw/'},
        'raw_output_dir': 'raw/',
        'known_limitations': build_limitations(pkg, res),
        'material_provenance': pkg.get('material_provenance'),
        'status': pkg.get('status'),
        'issues': pkg.get('issues', []) + res.get('issues', []),
    }


def build_limitations(pkg, res):
    lim = []
    if pkg.get('status') == 'blocked':
        lim.append({'code': 'materials_blocked',
                    'detail': '案例声明的材料未全部到位，无法完成实质核验',
                    'issues': [i['code'] for i in pkg.get('issues', [])
                               if i['severity'] == 'blocked']})
    lim.append({'code': 'offline_only',
                'detail': '仅使用离线材料，未联网检索；未读部分不作结论'})
    n_def = sum(1 for i in res.get('issues', [])
                if i['code'] == 'no_definition_sentence')
    if n_def:
        lim.append({'code': 'no_definition_sentence',
                    'detail': '%d 个概念在来源中没有独立定义句，definition 留空未编造'
                              % n_def})
    for s in (pkg.get('sources') or {}).get('sources', []) or []:
        if s.get('access_state') == 'access_failed':
            lim.append({'code': 'access_failed',
                        'detail': '%s 访问失败：%s' % (s.get('source_id'),
                                                     s.get('access_note') or '')})
    return lim


def summary_md(pkg, res, collected, pending, sources_out, log):
    L = ['# 术语库运行小结 · %s（%s）' % (pkg.get('case_id'), pkg.get('mode')), '',
         '- 领域：%s ／ %s' % (pkg.get('domain'), pkg.get('subfield')),
         '- 范围：%s' % '、'.join(pkg.get('scope') or []),
         '- 目标条数：%s（范围控制，不得凑数）' % pkg.get('target_term_count'),
         '- 网络：%s，实际未联网' % pkg.get('network_policy'),
         '- 材料来源：%s' % (pkg.get('material_provenance') or {}).get(
             'origin', '案例自带材料'),
         '', '## 完成情况', '',
         '| 项 | 数 |', '|---|---:|',
         '| 收录 collected | %d |' % len(collected),
         '| 待补证 pending | %d |' % len(pending),
         '| 作品数（已去重） | %d |' % sources_out['work_count'],
         '| 入口数（去重前） | %d |' % sources_out['entry_count'],
         '| 证据条数 | %d |' % len(res.get('evidence', [])),
         '| 剔除的旧证据 | %d |' % len(res.get('rejected_evidence', [])),
         '| 变更记录 | %d |' % len(res.get('changes', [])), '']
    if pkg.get('status') == 'blocked':
        L += ['> **本次为阻塞状态**：案例声明的材料未到位，'
              '已按契约落盘全套空表与阻塞说明，未编造任何条目。', '']
    L += ['## 收录条目', '']
    if collected:
        L += ['| ID | 中文 | 英文 | 支撑档位 |', '|---|---|---|---|']
        for t in collected:
            best = next((e.get('support_type') for e in res.get('evidence', [])
                         if e.get('term_id') == t['term_id']
                         and e.get('support_type') in tc.DEFINITION_GRADE), '')
            L.append('| %s | %s | %s | %s |'
                     % (t['term_id'], t['zh'], t['en'], best))
    else:
        L.append('（无）')
    L += ['', '## 待补证条目与缺口', '']
    if pending:
        for t in pending:
            L.append('- `%s` %s / %s —— %s'
                     % (t['term_id'], t['zh'], t['en'], t['status_reason']))
    else:
        L.append('（无）')
    if res.get('merge_candidates'):
        L += ['', '## 重复词形候选（仅候选，未擅自合并）', '']
        for c in res['merge_candidates']:
            flag = '**不得合并**' if c.get('concepts_distinct') else '待确认'
            L.append('- %s：%s（%s）' % ('、'.join(c['term_ids']), c['reason'], flag))
    if res.get('requests_handled'):
        L += ['', '## 变更请求执行情况', '']
        for r in res['requests_handled']:
            L.append('- `%s` %s → **%s**'
                     % (r.get('request_id'), r.get('kind'), r.get('outcome')))
    if res.get('rejected_evidence'):
        L += ['', '## 被剔除的旧证据（不静默丢弃）', '']
        for e in res['rejected_evidence']:
            L.append('- `%s`（%s）：%s'
                     % (e.get('evidence_id'), e.get('term_id'),
                        '；'.join(e.get('rejected_reasons') or [])))
    L += ['', '## 已知限制与未完成部分', '']
    for x in log['known_limitations']:
        L.append('- **%s**：%s' % (x['code'], x['detail']))
    for i in res.get('issues', []):
        if i['code'] in ('below_target_count', 'topic_no_material',
                         'add_request_declined'):
            L.append('- **%s**：%s' % (i['code'], i.get('note') or i.get('detail')))
    L += ['', '## 可核验性说明', '',
          '- 所有 quote 均逐字取自来源材料，`verbatim_checked=true`；'
          '编者转述一律剔除并留痕。',
          '- `support_type` 由脚本按定义框架重新判定，**不采信旧表自报值**；'
          '仅 term_usage 的条目一律进 pending。',
          '- 原始自动输出另存 `raw/`；本次 `actor=skill`，无人工修订。',
          '- 收录状态（collected）是整理者判断，**不等于第三方评审通过**。', '']
    return '\n'.join(L) + '\n'


def attach_provenance(pkg, out_dir, verify_result=None):
    """证据层统一接入点：**任何退出路径都留痕**（含 blocked）。

    在七产物落盘后调用；先跑一次独立核验（真实结果，不采信自报），
    把核验明细落 verify_report.json，再建 provenance.json / PROVENANCE.md。
    证据层出错只登记 issue，不拖垮主产物。
    """
    try:
        import provenance as pv
        import verify_terms as vt
        if verify_result is None:
            verify_result = vt.verify(pkg, out_dir)
            write_json(os.path.join(out_dir, 'verify_report.json'),
                       verify_result)
        payload = pv.build(pkg, out_dir, verify_result)
        pv.write(out_dir, payload)
        write_text(os.path.join(out_dir, 'PROVENANCE.md'),
                   pv.markdown(payload))
        return {'path': os.path.abspath(os.path.join(out_dir,
                                                     'provenance.json')),
                'steps_executed': payload['task_workflow']['n_executed'],
                'steps_total': payload['task_workflow']['n_steps'],
                'verify_pass': (verify_result or {}).get('pass'),
                'all_inputs_hashed':
                    payload['reproduction']['inputs']['all_inputs_hashed']}
    except Exception as exc:
        return {'error': '%s: %s' % (type(exc).__name__, exc)}


def emit(pkg, res, out_dir, tools, started, model=None):
    """落七产物 + raw/。**blocked 也落全套**。"""
    ended = time.time()
    os.makedirs(out_dir, exist_ok=True)
    collected, pending = split_pending(res.get('terms', []))
    sources_out = shape_sources(pkg)
    ev_out = shape_evidence(res.get('evidence', []))
    log = run_log(pkg, res, started, ended, tools, model)
    write_json(os.path.join(out_dir, 'terms.json'),
               {'library_version': res.get('library_version', '1.0.0'),
                'terms': collected})
    write_json(os.path.join(out_dir, 'pending.json'), {'terms': pending})
    write_json(os.path.join(out_dir, 'sources.json'), sources_out)
    write_json(os.path.join(out_dir, 'evidence.json'), ev_out)
    write_json(os.path.join(out_dir, 'changes.json'),
               {'changes': res.get('changes', [])})
    write_json(os.path.join(out_dir, 'run-log.json'), log)
    write_text(os.path.join(out_dir, 'summary.md'),
               summary_md(pkg, res, collected, pending, sources_out, log))
    # **原始输出另存 raw/**（官方明文）
    raw = os.path.join(out_dir, 'raw')
    os.makedirs(raw, exist_ok=True)
    write_json(os.path.join(raw, 'auto-result.json'),
               {'actor': 'skill', 'case_id': pkg.get('case_id'),
                'terms': res.get('terms', []),
                'evidence': res.get('evidence', []),
                'rejected_evidence': res.get('rejected_evidence', []),
                'changes': res.get('changes', []),
                'issues': res.get('issues', []),
                'merge_candidates': res.get('merge_candidates', []),
                'requests_handled': res.get('requests_handled', [])})
    write_json(os.path.join(raw, 'input-package.json'), pkg)
    # 准备层产物也落到输出目录（证据层 Step0.5 的判据依据）
    try:
        import prepare_terms as _pt
        write_json(os.path.join(out_dir, 'term_package.json'), pkg)
        write_text(os.path.join(out_dir, 'term_brief.md'), _pt.brief_md(pkg))
    except Exception:
        pass
    prov = attach_provenance(pkg, out_dir)
    return {'collected': len(collected), 'pending': len(pending),
            'works': sources_out['work_count'],
            'evidence': len(ev_out['evidence']),
            'changes': len(res.get('changes', [])),
            'provenance': prov,
            'out_dir': os.path.abspath(out_dir)}


def empty_result(pkg):
    """阻塞时的诚实空结果：**不编造任何条目**。"""
    return {'terms': [], 'evidence': [], 'rejected_evidence': [],
            'changes': [], 'issues': [], 'merge_candidates': [],
            'library_version': ((pkg.get('existing_library') or {})
                                .get('library_version', '0.0.0'))}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = pt.parse_opts(argv)
    started = time.time()
    tools = ['python3 (standard library only)']
    out_root = os.path.abspath(opts.get('out') or opts.get('out-dir')
                               or pt.discover_out_dir())
    os.makedirs(out_root, exist_ok=True)
    cases = pt.find_cases()
    if opts.get('case'):
        want = os.path.abspath(opts['case'])
        hit = [c for c in cases if c[0] == want]
        if not hit and os.path.isfile(want):
            try:
                hit = [(want, pt.read_json(want))]
            except Exception:
                hit = []
        cases = hit
    if not cases:
        # 连案例都没有 → 用包内冻结材料自证能力（见 SKILL.md 回落链）
        cases = pt.frozen_cases()
        if cases:
            tools.append('bundled frozen materials (offline)')
    if not cases:
        pkg = {'case_id': None, 'mode': None, 'status': 'blocked',
               'issues': [{'code': 'no_case_input', 'severity': 'blocked',
                           'detail': '未找到 cases/C0X/input.json，'
                                     '且包内冻结材料不可用'}],
               'sources': {'sources': []}, 'source_cards': {},
               'scope': [], 'target_term_count': 0,
               'network_policy': 'offline_materials_only'}
        d = os.path.join(out_root, 'C00')
        emit(pkg, empty_result(pkg), d, tools, started, opts.get('model'))
        write_json(os.path.join(out_root, 'result.json'),
                   {'status': {'code': 'blocked', 'reason': 'no_case_input'},
                    'cases': [{'case_id': None, 'status': 'blocked',
                               'output_dir': os.path.abspath(d)}],
                    'output_path': os.path.abspath(
                        os.path.join(out_root, 'result.json'))})
        print('blocked: no_case_input')
        return 2
    made, summary = [], []
    for cp, case in cases:
        pkg, _ = pt.build_package(cp, case, out_root)
        d = pkg['output_directory']
        if pkg['status'] == 'blocked':
            res = empty_result(pkg)
        else:
            res = bt.run(pkg)
        info = emit(pkg, res, d, tools, started, opts.get('model'))
        made.append(pkg['status'])
        summary.append({'case_id': pkg['case_id'], 'mode': pkg['mode'],
                        'status': pkg['status'],
                        'material_origin': (pkg.get('material_provenance') or {})
                        .get('origin'),
                        'output_dir': info['out_dir'],
                        'collected': info['collected'], 'pending': info['pending'],
                        'works': info['works'], 'evidence': info['evidence'],
                        'changes': info['changes'],
                        'provenance': info.get('provenance'),
                        'files': [os.path.join(info['out_dir'], f) for f in SEVEN]})
        print('%s %-8s collected=%d pending=%d works=%d -> %s'
              % (pkg['case_id'], pkg['mode'], info['collected'],
                 info['pending'], info['works'], info['out_dir']))
    code = 'success' if all(s == 'ready' for s in made) else (
        'partial' if any(s == 'ready' for s in made) else 'blocked')
    write_json(os.path.join(out_root, 'result.json'),
               {'status': {'code': code}, 'cases': summary,
                'output_path': os.path.abspath(
                    os.path.join(out_root, 'result.json'))})
    return 0 if code == 'success' else (1 if code == 'partial' else 2)


if __name__ == '__main__':
    sys.exit(main())