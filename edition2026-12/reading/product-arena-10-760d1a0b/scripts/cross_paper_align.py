#!/usr/bin/env python3
"""cross_paper_align.py — 跨篇实体对齐审计（合并依据 / 不得合并冲突 / 假跨篇证据）

本题组织方修订段的核心约束（逐条落成断言）：
  * 「记录跨篇候选同一概念的**合并依据**与**不得合并的冲突/不同对象**」
  * 「**不能强迫每个别名都合并**」
  * 「不能把不同论文的条件、样本和数值结果**合成一个结论**」
  * 「**相同通用方法/材料术语不代表**两篇使用了相同物理样品、模型实例、
     数据集或实验条件」
  * 「**只存在同篇多种文件格式不算跨篇证据**」
  * 「根 DOI/title/authors 属于第一篇，不得套到第二篇」

四类阻断：
  A1 合并无依据 / 依据类型未登记 / 依据引文不可回查
  A2 **跨篇仅靠通用术语重合就合并**（无同一性证据）→ 错并
  A3 同名不同对象未登记冲突（keep_separate 缺失）
  A4 假跨篇：两个 source_id 实为同一 DOI 的不同文件格式

用法:
  python3 cross_paper_align.py --entities entities.json --merges merges.json
        --corpus /input [--conflicts conflicts.json] [--manifest corpus-manifest.json]
        --out . [--min-shared-identity 1]

merges.json:
  [{"canonical":"e1","members":["e1","e2"],
    "basis_kind":"explicit_definition|same_identifier|same_dataset_accession|surface_variant",
    "basis":"论文内明确定义 X 即 Y",
    "evidence":[{"source_id":"...","paragraph_id":"...","quote":"原文短引"}]}]

conflicts.json:
  [{"entity_ids":["e3","e7"],"decision":"keep_separate",
    "reason":"两篇的物理样品不同（Na 层状氧化物 vs Li 金属负极）",
    "evidence":[{"source_id":"...","paragraph_id":"...","quote":"..."}]}]

产物: alignment_audit.csv / conflict_registry.csv / align_stats.json
退出码: 0 通过 / 1 有阻断 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys

SCRIPT_VERSION = '1.0.0'

# 允许的合并依据类型。**surface_variant 只适用于同篇**（大小写/缩写/全称），
# 跨篇必须给同一性证据（明确定义 / 同一标识符 / 同一数据集登录号）。
BASIS_KINDS = {'explicit_definition', 'same_identifier',
               'same_dataset_accession', 'surface_variant'}
CROSS_PAPER_OK = {'explicit_definition', 'same_identifier', 'same_dataset_accession'}

# 通用方法/材料/指标术语：两篇都出现**不代表**同一物理对象。
# 跨篇合并若只靠这些词重合，一律阻断（修订段明确点名）。
GENERIC_TERMS = {
    'xrd', 'sem', 'tem', 'ftir', 'raman', 'xps', 'nmr', 'dsc', 'tga', 'bet',
    'dft', 'md', 'cnn', 'rnn', 'lstm', 'transformer', 'gnn', 'bert', 'gpt',
    'adam', 'sgd', 'dropout', 'batchnorm', 'cross-validation', 'cross validation',
    'cycling', 'capacity', 'capacity retention', 'retention', 'conductivity',
    'impedance', 'eis', 'cv', 'lsv', 'chronoamperometry', 'galvanostatic',
    'electrolyte', 'cathode', 'anode', 'separator', 'binder', 'current collector',
    'baseline', 'control', 'ablation', 'benchmark', 'dataset', 'model',
    'accuracy', 'precision', 'recall', 'f1', 'auc', 'rmse', 'mae', 'loss',
    'annealing', 'sintering', 'ball milling', 'sol-gel', 'hydrothermal',
    '室温', '循环', '容量', '保持率', '电导率', '阻抗', '电解质', '正极', '负极',
    '基线', '对照', '消融', '数据集', '模型', '准确率', '损失', '退火', '烧结',
}
WS = re.compile(r'\s+')


def norm(s):
    return WS.sub(' ', (s or '').strip()).lower()


def load_json(p, default=None):
    if not p or not os.path.isfile(p):
        return default
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def build_index(corpus):
    """{source_id: {paragraph_id: text}}，只读真实段落文本。"""
    index = {}

    def ingest(sid, paras):
        b = index.setdefault(str(sid), {})
        for it in paras or []:
            if isinstance(it, dict):
                pid = str(it.get('paragraph_id') or it.get('para_id')
                          or it.get('id') or it.get('pid') or '')
                txt = it.get('text') or it.get('content') or it.get('body') or ''
                if isinstance(txt, list):
                    txt = ' '.join(str(x) for x in txt)
                if pid and txt:
                    b[pid] = str(txt)

    mat = load_json(os.path.join(corpus, 'material.json'))
    if isinstance(mat, dict):
        papers = mat.get('papers') or mat.get('documents') or mat.get('sources')
        if isinstance(papers, list):
            for p in papers:
                sid = p.get('source_id') or p.get('id') or p.get('doi')
                if sid:
                    ingest(sid, p.get('paragraphs') or p.get('paras'))
        for k, v in mat.items():
            if isinstance(v, dict) and (v.get('paragraphs') or v.get('paras')):
                ingest(k, v.get('paragraphs') or v.get('paras'))
        if isinstance(mat.get('paragraphs'), list):
            by = {}
            for it in mat['paragraphs']:
                if isinstance(it, dict):
                    by.setdefault(str(it.get('source_id', '')), []).append(it)
            for sid, ps in by.items():
                if sid:
                    ingest(sid, ps)
    elif isinstance(mat, list):
        by = {}
        for it in mat:
            if isinstance(it, dict):
                by.setdefault(str(it.get('source_id', '')), []).append(it)
        for sid, ps in by.items():
            if sid:
                ingest(sid, ps)
    for fn, fb in (('primary-material.json', 'primary'),
                   ('secondary-material.json', 'secondary')):
        d = load_json(os.path.join(corpus, fn))
        if isinstance(d, dict):
            ingest(d.get('source_id') or d.get('id') or fb,
                   d.get('paragraphs') or d.get('paras') or d.get('body'))
        elif isinstance(d, list):
            ingest(fb, d)
    return {k: v for k, v in index.items() if v}


def doi_map(manifest):
    """source_id -> DOI。用于识别「同篇多格式」冒充跨篇。"""
    out = {}
    if isinstance(manifest, dict):
        papers = manifest.get('papers') or manifest.get('sources') or []
        if isinstance(papers, list):
            for p in papers:
                if isinstance(p, dict):
                    sid = str(p.get('source_id') or p.get('id') or '')
                    doi = str(p.get('doi') or '')
                    if sid:
                        out[sid] = doi
        for k, v in manifest.items():
            if isinstance(v, dict) and v.get('doi'):
                out.setdefault(str(k), str(v['doi']))
    return out


def quote_ok(ev, index, min_len=12):
    """依据引文必须在声明的 source_id + paragraph_id 内逐字可回查。"""
    sid = str(ev.get('source_id') or '')
    pid = str(ev.get('paragraph_id') or '')
    q = (ev.get('quote') or '').strip()
    if not sid or not pid:
        return False, '依据缺 source_id/paragraph_id'
    if sid not in index:
        return False, f'依据 source_id 不在材料中：{sid}'
    if pid not in index[sid]:
        return False, f'依据 paragraph_id 不存在：{pid}'
    if len(q) < min_len:
        return False, f'依据短引过短（{len(q)} < {min_len}）'
    pt = index[sid][pid]
    if q in pt:
        return True, 'exact'
    if norm(q) in norm(pt):
        return True, 'whitespace'
    return False, '依据短引在声明段落内非逐字命中'


def is_generic(name):
    """通用术语判定。除整词匹配外，还须识别**含通用中心词的词组**：
    'pristine baseline' / 'descriptor baseline' 的中心词都是 baseline，
    两篇各有一个 baseline 不代表同一基线对象（物理量与单位都不同）。
    只匹配整词会漏掉这类最典型的跨篇错并。"""
    n = norm(name)
    if n in GENERIC_TERMS:
        return True
    core = norm(re.sub(r'\s*\(.*?\)\s*', '', name))
    if core in GENERIC_TERMS:
        return True
    # 词组：末位中心词或任一实义词命中通用词表
    words = [w for w in re.split(r'[\s\-/]+', core) if len(w) > 2]
    if words and words[-1] in GENERIC_TERMS:
        return True
    return any(w in GENERIC_TERMS for w in words)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--entities', required=True)
    ap.add_argument('--merges', required=True)
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--conflicts', default=None)
    ap.add_argument('--manifest', default=None)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()

    ents = load_json(a.entities)
    merges = load_json(a.merges)
    if not isinstance(ents, list) or not isinstance(merges, list):
        print('ERROR entities/merges 必须为可解析 JSON 数组', file=sys.stderr)
        return 2
    if not os.path.isdir(a.corpus):
        print(f'ERROR corpus 目录不存在: {a.corpus}', file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)
    index = build_index(a.corpus)
    if not index:
        print('ERROR 未能从真实材料建段落索引', file=sys.stderr)
        return 2
    man = load_json(a.manifest or os.path.join(a.corpus, 'corpus-manifest.json'), {})
    dmap = doi_map(man)
    conflicts = load_json(a.conflicts, []) or []

    ent = {}
    for e in ents:
        eid = e.get('entity_id', '')
        loc = e.get('locator') or {}
        ent[eid] = {
            'name': e.get('name', ''),
            'type': (e.get('type') or '').lower(),
            'sid': str(loc.get('source_id') or e.get('source_id') or ''),
            'pid': str(loc.get('paragraph_id') or e.get('paragraph_id') or ''),
        }

    problems, rows = [], []
    n_cross = n_generic_block = n_no_basis = n_fake_cross = 0
    merged_ids = set()
    for m in merges:
        canon = m.get('canonical', '')
        members = m.get('members') or []
        if isinstance(members, str):
            members = [x.strip() for x in members.split(',') if x.strip()]
        kind = (m.get('basis_kind') or '').strip().lower()
        basis = (m.get('basis') or '').strip()
        evs = m.get('evidence') or []
        issues = []

        missing = [x for x in members if x not in ent]
        if missing:
            issues.append(f'成员实体不存在：{",".join(missing)}')
        if canon not in members:
            issues.append('canonical 不在 members 中')
        if len(members) < 2:
            issues.append('合并组少于 2 个成员，无合并意义')
        if kind not in BASIS_KINDS:
            issues.append(f'合并依据类型未登记：{kind or "空"}')
            n_no_basis += 1
        if not basis:
            issues.append('无合并依据说明')
            n_no_basis += 1

        sids = sorted({ent[x]['sid'] for x in members if x in ent and ent[x]['sid']})
        dois = sorted({dmap.get(s, s) for s in sids})
        # A4 假跨篇：多个 source_id 但 DOI 只有一个 -> 同篇多格式
        declared_cross = (m.get('scope') or '').lower() == 'cross_paper'
        real_cross = len(dois) > 1
        if declared_cross and not real_cross:
            issues.append(f'假跨篇：{len(sids)} 个 source_id 但仅 {len(dois)} 个 DOI；'
                          f'同篇多种文件格式不算跨篇证据')
            n_fake_cross += 1
        if real_cross:
            n_cross += 1

        # 依据引文逐条回查
        ev_ok = 0
        ev_notes = []
        for ev in evs:
            ok, note = quote_ok(ev, index)
            ev_notes.append(note)
            if ok:
                ev_ok += 1
            else:
                issues.append(f'合并依据不可回查：{note}')
        if not evs:
            issues.append('合并无证据引文')

        # A2 跨篇仅靠通用术语重合 -> 错并
        names = [ent[x]['name'] for x in members if x in ent]
        # generic_terms 只在**跨篇**语境下有意义：同篇合法定义合并
        # （如 graph neural network -> GNN）不该被标为通用术语风险。
        generic_hits = [n for n in names if is_generic(n)] if real_cross else []
        if real_cross:
            if kind not in CROSS_PAPER_OK:
                issues.append(f'跨篇合并依据类型不足：{kind}；'
                              f'跨篇必须给同一性证据（明确定义/同一标识符/同一数据集登录号）')
                n_generic_block += 1
            elif generic_hits and kind == 'explicit_definition' and ev_ok == 0:
                issues.append('跨篇通用术语合并但定义证据不可回查')
                n_generic_block += 1
            if generic_hits and kind in ('same_identifier', 'same_dataset_accession'):
                # 同一性证据必须真指向同一标识符，检查依据里是否含可核对标识
                joined = ' '.join((e.get('quote') or '') for e in evs)
                has_id = bool(re.search(
                    r'\b(?:10\.\d{4,}/|GSE\d+|PRJNA\d+|PDB\s*[0-9A-Z]{4}|'
                    r'accession|DOI|登录号|标识符)\b', joined, re.I))
                if not has_id:
                    issues.append(f'声称同一标识符/数据集但依据中无可核对标识：'
                                  f'通用术语 {",".join(generic_hits[:3])} 重合不构成同一性')
                    n_generic_block += 1

        # A3 同名不同对象：跨篇同名但类型/条件不同且无冲突登记
        if real_cross and len(set(norm(n) for n in names)) == 1 and kind == 'surface_variant':
            issues.append('跨篇同名仅按字面变体合并：相同术语不代表同一物理样品/'
                          '模型实例/数据集/实验条件')
            n_generic_block += 1

        merged_ids.update(members)
        is_block = bool(issues)
        if is_block:
            problems.append(f'merge {canon}: ' + '；'.join(issues))
        rows.append([canon, ','.join(members), kind,
                     'cross_paper' if real_cross else 'within_paper',
                     len(sids), len(dois), len(evs), ev_ok,
                     ','.join(generic_hits[:4]),
                     'yes' if is_block else 'no', '；'.join(issues)[:400]])

    # ---------- 冲突登记核验 ----------
    crows = []
    conflict_pairs = set()
    for c in conflicts:
        ids = c.get('entity_ids') or []
        dec = (c.get('decision') or '').strip().lower()
        reason = (c.get('reason') or '').strip()
        evs = c.get('evidence') or []
        issues = []
        if len(ids) < 2:
            issues.append('冲突登记少于 2 个实体')
        miss = [x for x in ids if x not in ent]
        if miss:
            issues.append(f'冲突实体不存在：{",".join(miss)}')
        if dec != 'keep_separate':
            issues.append(f'冲突处置应为 keep_separate，实际 {dec or "空"}')
        if not reason:
            issues.append('未说明不得合并的理由')
        ev_ok = 0
        for ev in evs:
            ok, note = quote_ok(ev, index)
            if ok:
                ev_ok += 1
            else:
                issues.append(f'冲突依据不可回查：{note}')
        if not evs:
            issues.append('冲突登记无证据引文')
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                conflict_pairs.add(tuple(sorted((ids[i], ids[j]))))
        if issues:
            problems.append(f'conflict {",".join(ids)}: ' + '；'.join(issues))
        crows.append([','.join(ids), dec, reason.replace('\n', ' ')[:250],
                      len(evs), ev_ok, 'yes' if issues else 'no',
                      '；'.join(issues)[:300]])

    # ---------- 重复节点检测（同篇同词面未合并也未登记冲突） ----------
    by_surface = {}
    for eid, v in ent.items():
        by_surface.setdefault((v['sid'], norm(v['name'])), []).append(eid)
    dup_unhandled = []
    for (sid, nm), group in sorted(by_surface.items()):
        if len(group) < 2:
            continue
        gid = set(group)
        handled = any(gid <= set(m.get('members') or []) for m in merges)
        conflicted = any(tuple(sorted(p)) in conflict_pairs
                         for p in [(x, y) for x in group for y in group if x < y])
        if not handled and not conflicted:
            dup_unhandled.append(f'{sid}:{nm} -> {",".join(sorted(group))}')
    if dup_unhandled:
        problems.append(f'同篇同词面重复节点未合并且未登记冲突：{"; ".join(dup_unhandled[:5])}')

    # ---------- 跨篇同词面但分属不同 DOI：必须有合并或冲突登记 ----------
    cross_surface = {}
    for eid, v in ent.items():
        cross_surface.setdefault(norm(v['name']), set()).add(dmap.get(v['sid'], v['sid']))
    cross_unhandled = []
    for nm, ds in sorted(cross_surface.items()):
        if len(ds) < 2:
            continue
        ids = [eid for eid, v in ent.items() if norm(v['name']) == nm]
        gid = set(ids)
        handled = any(gid & set(m.get('members') or []) for m in merges)
        conflicted = any(set(p) <= gid for p in conflict_pairs)
        if not handled and not conflicted:
            cross_unhandled.append(nm)
    if cross_unhandled:
        problems.append(f'跨篇同词面概念既未给合并依据也未登记不得合并冲突：'
                        f'{",".join(cross_unhandled[:6])}')

    n = len(merges)
    checks = [
        ('merges_counted', n, len(rows)),
        ('merge_blocking_zero', 0, sum(1 for r in rows if r[9] == 'yes')),
        ('generic_term_cross_merge_zero', 0, n_generic_block),
        ('fake_cross_paper_zero', 0, n_fake_cross),
        ('conflict_blocking_zero', 0, sum(1 for r in crows if r[5] == 'yes')),
        ('duplicate_nodes_unhandled_zero', 0, len(dup_unhandled)),
        ('cross_surface_unhandled_zero', 0, len(cross_unhandled)),
        ('conflicts_registered_present', 1, 1 if crows else 0),
    ]
    fails = [c for c in checks if c[1] != c[2]]
    empty = (n == 0 and not ents)
    stats = {
        'script_version': SCRIPT_VERSION,
        'status_hint': 'empty_input' if empty else (
            'partial' if fails or problems else 'success'),
        'counts': {'entities': len(ents), 'merges': n, 'cross_paper_merges': n_cross,
                   'generic_term_blocks': n_generic_block, 'fake_cross_paper': n_fake_cross,
                   'conflicts_registered': len(crows),
                   'duplicate_nodes_unhandled': len(dup_unhandled),
                   'cross_surface_unhandled': len(cross_unhandled),
                   'distinct_dois': len(set(dmap.values()) or set()),
                   'source_ids': len(index)},
        'doi_map': dmap,
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems and not empty,
        'problems': problems + (['输入为空：未产出实质对齐审计'] if empty else []),
        'policy': [
            '跨篇合并必须给同一性证据（明确定义/同一标识符/同一数据集登录号）+ 可回查原文短引',
            '通用方法/材料/指标术语重合不构成同一性，不得据此跨篇合并',
            '不强迫每个别名都合并；同名不同对象必须登记 keep_separate 与理由',
            '同篇多种文件格式不算跨篇证据（按 DOI 而非 source_id 判跨篇）',
        ],
        'limits': [
            '通用术语表为可扩充词表，未覆盖的领域术语需按领域补充',
            '同一性判定依赖依据引文中的可核对标识，不做语义推断',
            '不推断线性化公式中的数值，不合成跨篇数值结论',
        ],
    }

    def dump(name, header, data):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(data)

    dump('alignment_audit.csv',
         ['canonical', 'members', 'basis_kind', 'scope', 'source_id_count',
          'doi_count', 'evidence_count', 'evidence_verified', 'generic_terms',
          'blocking', 'issues'], rows)
    dump('conflict_registry.csv',
         ['entity_ids', 'decision', 'reason', 'evidence_count', 'evidence_verified',
          'blocking', 'issues'], crows)
    with open(os.path.join(a.out, 'align_stats.json'), 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print(f'align: merges={n} cross={n_cross} generic_blocks={n_generic_block} '
          f'fake_cross={n_fake_cross} conflicts={len(crows)} '
          f'dup_unhandled={len(dup_unhandled)} cross_unhandled={len(cross_unhandled)}')
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems[:20]:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())