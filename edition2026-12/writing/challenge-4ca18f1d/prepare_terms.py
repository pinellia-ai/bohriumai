#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""零参数入口：发现案例输入 → 读材料 → 建候选术语包。

本题接口（官方 cases/C0X/input.json）：
  mode = audit（核对旧表）/ build（建新表）/ maintain（执行变更请求）
  output_directory = "outputs/C0X"（**相对 input.json 所在目录**）
  source_index / existing_library / evidence_file / change_requests
  network_policy = offline_materials_only（**不联网**）
  target_term_count = 6（C03 为 7），且明文「不得为凑数编造」

产物（官方 common/output-requirements.md 七件套）：
  terms.json / pending.json / sources.json / evidence.json /
  changes.json / run-log.json / summary.md
  原始输出另存 raw/（人工修订须保留自动原始输出）

本脚本只做准备与候选抽取，**不替 Agent 下学术结论**。
"""
import json
import os
import re
import sys

import term_core as tc

CASE_NAMES = ('input.json', 'case.json')
# 版本快照目录名（v1 / v2 / v1.0 / snapshot-xxx），遍历时跳过
VERSION_DIR = re.compile(r'^(?:v\d+(?:\.\d+)*|snapshot[-_].*)$', re.I)
SEARCH_ROOTS = ('/input', '/app/input', '/app/environment', '/environment',
                '/app', '.')
OUT_CANDIDATES = ('/app/output', '/output')


def discover_out_dir():
    for d in OUT_CANDIDATES:
        if os.path.isdir(d) and os.access(d, os.W_OK):
            return d
    return os.path.abspath('./output')


def parse_opts(argv):
    opts, pos = {}, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith('--'):
            k = a[2:]
            if '=' in k:
                k, v = k.split('=', 1)
                opts[k] = v
            elif i + 1 < len(argv) and not argv[i + 1].startswith('--'):
                opts[k] = argv[i + 1]
                i += 1
            else:
                opts[k] = True
        else:
            pos.append(a)
        i += 1
    return opts, pos


def find_cases(roots=None):
    """找 cases/C0X/input.json。返回 [(绝对路径, 案例dict)]，按路径排序。"""
    out, seen = [], set()
    for root in (roots or SEARCH_ROOTS):
        if not os.path.isdir(root):
            continue
        for dp, dns, fns in os.walk(root):
            # **必须跳过版本快照目录**（实测真问题）：
            # GitHub 作品目录下有 v1/ 快照，里面也有一套 cases/C0X/input.json。
            # 不排除的话会把快照里的案例也当成待处理案例，
            # 产物写进 v1/ 污染版本快照，且案例数翻倍。
            dns[:] = [d for d in sorted(dns)
                      if d not in ('.git', 'node_modules', '__pycache__',
                                   '.venv', 'venv', 'raw', 'outputs')
                      and not VERSION_DIR.match(d)]
            for fn in sorted(fns):
                if fn not in CASE_NAMES:
                    continue
                p = os.path.abspath(os.path.join(dp, fn))
                if p in seen:
                    continue
                seen.add(p)
                try:
                    with open(p, encoding='utf-8') as fh:
                        d = json.load(fh)
                except Exception:
                    continue
                if isinstance(d, dict) and d.get('case_id'):
                    out.append((p, d))
    return sorted(out, key=lambda x: x[0])


def read_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def read_text(path):
    with open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write('\n')


def resolve(case_path, rel):
    """材料路径**相对 input.json 所在目录**（官方明文）。"""
    if not rel:
        return None
    if os.path.isabs(rel):
        return rel
    return os.path.abspath(os.path.join(os.path.dirname(case_path), rel))


def load_source_cards(case_path, source_index_path):
    """读来源卡实物。

    **来源卡与 sources.json 是同一份材料的阅读版与结构化版**，
    读它是为了拿到**真实原文**做引文回查，**不是为了多算一个来源**。
    """
    cards = {}
    base = os.path.dirname(source_index_path) if source_index_path \
        else os.path.dirname(case_path)
    for d in (os.path.join(base, 'source-cards'),
              os.path.join(os.path.dirname(case_path), 'materials',
                           'source-cards')):
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if os.path.isfile(p) and fn.lower().endswith(('.md', '.txt')):
                cards[fn] = read_text(p)
        break
    return cards


def source_texts(sources_obj, cards):
    """汇总所有可回查的原文串（sources.json 的 excerpts + 来源卡正文）。"""
    texts = []
    for s in (sources_obj or {}).get('sources', []):
        for ex in s.get('excerpts', []) or []:
            q = ex.get('quote') or ''
            if q:
                texts.append(q)
    for name in sorted(cards):
        texts.append(cards[name])
    return texts


def frozen_root():
    """包内冻结材料根目录（随 Skill 分发）。

    **为什么需要它**：官方公开包 resources 只声明 6 个 data 文件，
    `materials/` 实物不随包分发（题面明说「全文未随包分发」）。
    评测机上若只依赖案例声明的材料路径，会直接 blocked 且零产物。
    题面允许「选手按申报领域提交并提前冻结自己的公开建表任务」，
    故本 Skill 自带一份**真实公开文献的有限摘录**作为冻结材料。
    """
    here = os.path.dirname(os.path.abspath(__file__))
    for c in (os.path.join(here, 'resources', 'frozen_materials'),
              os.path.join(os.path.dirname(here), 'resources',
                           'frozen_materials'),
              os.path.join(here, 'frozen_materials')):
        if os.path.isdir(c):
            return c
    return None


def frozen_cases():
    """包内冻结任务（C01/C02/C03 同结构）。仅在找不到案例输入时启用。"""
    root = frozen_root()
    if not root:
        return []
    out = []
    cdir = os.path.join(root, 'cases')
    if not os.path.isdir(cdir):
        return []
    for cid in sorted(os.listdir(cdir)):
        p = os.path.join(cdir, cid, 'input.json')
        if os.path.isfile(p):
            try:
                out.append((os.path.abspath(p), read_json(p)))
            except Exception:
                continue
    return out


def material_provenance(case_path, si, cards):
    """如实标注材料来源与阅读范围。**不得把自带材料冒充官方案例材料**。"""
    fr = frozen_root()
    inside = bool(fr and os.path.abspath(case_path).startswith(
        os.path.abspath(fr)))
    return {
        'origin': 'bundled_frozen_materials' if inside else 'case_provided',
        'frozen_root': fr if inside else None,
        'source_index_present': bool(si and os.path.isfile(si)),
        'source_cards_found': len(cards),
        'note': ('随 Skill 分发的冻结材料（真实公开文献有限摘录，'
                 '已提前公开于 GitHub）；非官方案例自带材料'
                 if inside else '案例 input.json 声明的材料'),
        'network_used_to_build': False,
    }


def build_package(case_path, case, out_dir):
    """建候选包。返回 (pkg, issues)。"""
    issues = []
    mode = case.get('mode')
    if mode not in ('audit', 'build', 'maintain'):
        issues.append({'code': 'unknown_mode', 'severity': 'blocked',
                       'detail': mode,
                       'note': 'mode 必须是 audit/build/maintain'})
    si = resolve(case_path, case.get('source_index'))
    sources_obj = None
    if si and os.path.isfile(si):
        try:
            sources_obj = read_json(si)
        except Exception as e:
            issues.append({'code': 'sources_unparsable', 'severity': 'blocked',
                           'detail': '%s: %s' % (si, type(e).__name__)})
    else:
        issues.append({'code': 'source_index_missing', 'severity': 'blocked',
                       'detail': si,
                       'note': '没有来源索引就无法做任何可核验的术语'})
    cards = load_source_cards(case_path, si)
    if not cards:
        issues.append({'code': 'source_cards_missing', 'severity': 'warning',
                       'detail': '未找到 source-cards/，引文回查仅依赖 '
                                 'sources.json 的 excerpts'})
    lib = resolve(case_path, case.get('existing_library'))
    lib_obj = None
    if lib:
        if os.path.isfile(lib):
            lib_obj = read_json(lib)
        else:
            issues.append({'code': 'existing_library_missing',
                           'severity': 'warning', 'detail': lib})
    ev = resolve(case_path, case.get('evidence_file'))
    ev_obj = None
    if ev:
        if os.path.isfile(ev):
            ev_obj = read_json(ev)
        else:
            issues.append({'code': 'existing_evidence_missing',
                           'severity': 'warning', 'detail': ev})
    brief_p = resolve(case_path, case.get('brief') or 'materials/brief.json')
    brief_obj = None
    if brief_p and os.path.isfile(brief_p):
        try:
            brief_obj = read_json(brief_p)
        except Exception:
            brief_obj = None
    cr = resolve(case_path, case.get('change_requests'))
    cr_obj = None
    if cr:
        if os.path.isfile(cr):
            cr_obj = read_json(cr)
        else:
            issues.append({'code': 'change_requests_missing',
                           'severity': 'blocked', 'detail': cr,
                           'note': 'maintain 模式必须有变更请求'})
    # 来源去重（同一作品不同入口不重复计数）
    dedup = tc.dedupe_sources((sources_obj or {}).get('sources', []))
    # 输出目录：**相对 input.json 所在目录**（官方 output_directory）
    od = case.get('output_directory')
    prov = material_provenance(case_path, si, cards)
    if prov['origin'] == 'bundled_frozen_materials':
        # **包内冻结材料的产物不写回包内**（实测踩到的真问题）：
        # 否则每跑一次就在 Skill 目录里生成 outputs/，
        # 既污染提交包，又让"原始材料只读"这条失守。
        # 一律落到本次运行的输出根下。
        case_out = os.path.join(out_dir, case.get('case_id', 'C'))
    else:
        case_out = resolve(case_path, od) if od else os.path.join(
            out_dir, case.get('case_id', 'C'))
    pkg = {
        'case_id': case.get('case_id'), 'mode': mode,
        'domain': case.get('domain'), 'subfield': case.get('subfield'),
        'scope': case.get('scope', []),
        'target_term_count': case.get('target_term_count'),
        'quantity_policy': case.get('quantity_policy'),
        'network_policy': case.get('network_policy'),
        'case_path': case_path,
        'output_directory': case_out,
        'output_root': out_dir,
        'materials': {'source_index': si, 'existing_library': lib,
                      'evidence_file': ev, 'change_requests': cr},
        'sources': sources_obj, 'source_cards': cards,
        'existing_library': lib_obj, 'existing_evidence': ev_obj,
        'change_requests': cr_obj, 'brief': brief_obj,
        'material_provenance': material_provenance(case_path, si, cards),
        'source_dedup': {'count': dedup['count'],
                         'duplicates': dedup['duplicates'],
                         'works': {k: {'canonical_source_id':
                                       v['canonical_source_id'],
                                       'aliases': v['aliases']}
                                   for k, v in sorted(dedup['works'].items())}},
        'source_texts': source_texts(sources_obj, cards),
        'issues': issues,
    }
    blocked = any(i['severity'] == 'blocked' for i in issues)
    pkg['status'] = 'blocked' if blocked else 'ready'
    return pkg, issues


def brief_md(pkg):
    L = ['# 术语库任务包 · %s（%s）' % (pkg['case_id'], pkg['mode']), '',
         '- 领域：%s ／ %s' % (pkg['domain'], pkg['subfield']),
         '- 范围：%s' % '、'.join(pkg['scope'] or []),
         '- 目标条数：**%s**（%s）' % (pkg['target_term_count'],
                                      pkg['quantity_policy'] or ''),
         '- 网络：**%s**（不得声称已联网检索）' % pkg['network_policy'],
         '- 输出目录：`%s`' % pkg['output_directory'], '',
         '## 来源（已按作品去重，%d 个）' % pkg['source_dedup']['count'], '']
    for k, v in sorted(pkg['source_dedup']['works'].items()):
        L.append('- %s ← %s' % (v['canonical_source_id'],
                                ','.join(v['aliases'])))
    if pkg['source_dedup']['duplicates']:
        L += ['', '**合并去向**（同一作品不同入口，不重复计数）：']
        for d in pkg['source_dedup']['duplicates']:
            L.append('- %s → %s' % (d['merged'], d['kept']))
    if pkg['existing_library']:
        terms = pkg['existing_library'].get('terms', [])
        L += ['', '## 旧表（%d 条，term_id 尽量保留）' % len(terms), '']
        for t in terms:
            L.append('- `%s` %s / %s ｜ %s'
                     % (t.get('term_id'), t.get('zh'), t.get('en'),
                        t.get('status')))
    if pkg['change_requests']:
        reqs = pkg['change_requests'].get('requests', [])
        L += ['', '## 变更请求（%d 项）' % len(reqs), '']
        for r in reqs:
            L.append('- `%s` %s' % (r.get('request_id'),
                                    r.get('request') or r.get('text') or ''))
    L += ['', '## 三条硬约束（题面明文）', '',
          '1. **仅出现关键词不代表定义已核实** —— 只有 term_usage 的条目进 pending。',
          '2. **不要把编者转述放入 quote** —— quote 必须逐字命中来源材料。',
          '3. **来源卡与 sources.json 不能重复计数** —— 已按作品去重。', '',
          '不得为凑数编造术语；不足如实说明。',
          '未提供=missing／已有未读=unread／访问失败=access_failed／'
          '**概念确实不对应才=concept_mismatch**。']
    if pkg['issues']:
        L += ['', '## 输入问题', '']
        for i in pkg['issues']:
            L.append('- [%s] %s：%s' % (i['severity'], i['code'], i['detail']))
    return '\n'.join(L) + '\n'


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = parse_opts(argv)
    out_root = os.path.abspath(opts.get('out') or opts.get('out-dir')
                               or (pos[0] if pos else discover_out_dir()))
    os.makedirs(out_root, exist_ok=True)
    cases = find_cases()
    if opts.get('case'):
        want = os.path.abspath(opts['case'])
        hit = [c for c in cases if c[0] == want]
        if not hit and os.path.isfile(want):
            try:
                hit = [(want, read_json(want))]
            except Exception:
                hit = []
        cases = hit
    if not cases:
        write_json(os.path.join(out_root, 'result.json'),
                   {'status': {'code': 'blocked', 'reason': 'no_case_input'},
                    'uncertainties': [{'code': 'no_case_input',
                                       'detail': '未找到 cases/C0X/input.json'}],
                    'output_path': os.path.abspath(
                        os.path.join(out_root, 'result.json'))})
        print('blocked: no_case_input')
        return 2
    made = []
    for cp, case in cases:
        pkg, issues = build_package(cp, case, out_root)
        d = pkg['output_directory']
        os.makedirs(d, exist_ok=True)
        write_json(os.path.join(d, 'term_package.json'), pkg)
        with open(os.path.join(d, 'term_brief.md'), 'w', encoding='utf-8') as fh:
            fh.write(brief_md(pkg))
        made.append((pkg['case_id'], pkg['status'], d))
        print('%s %s -> %s' % (pkg['case_id'], pkg['status'], d))
    return 2 if all(s == 'blocked' for _, s, _ in made) else 0


if __name__ == '__main__':
    sys.exit(main())