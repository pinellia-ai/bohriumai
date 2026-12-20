#!/usr/bin/env python3
r"""provenance_export_audit.py — 来源链与导出审计（追得回 + 读得懂）

对 nanopubs.json 三层结构做链路闭合、元数据有据、去重合并、机器可读性四类核验。
纯标准库，无网络。

输入 nanopubs.json:
{
  "source_text": "<材料全文，逐字>",
  "nanopubs": [
    {"np_id": "a01",
     "assertion": {"text": "...", "subject": "...", "relation": "...",
                   "object": "...", "qualifiers": [...]},
     "provenance": {"evidence_id": "e01", "quote": "...",
                    "locator": {"paragraph": 3}},
     "publication_info": {"paper_id": "p1", "title": "...",
                          "authors": ["..."], "year": 2023, "version": "v1",
                          "doi": "10.xxxx/yyy",
                          "metadata_source": "content | filename | missing",
                          "missing_reason": "<字段缺失时必填>"}}
  ]
}

判据：
  P1 三层齐全：assertion/provenance/publication_info 缺一 ⇒ layer_missing；
     assertion 五要素（text/subject/relation/object/qualifiers 键）缺一 ⇒ assertion_field_missing。
  P2 链路闭合：np_id 唯一；provenance.evidence_id 与 publication_info.paper_id 非空；
     同一 paper_id 的元数据（title/authors/year）必须一致 ⇒ metadata_inconsistent。
  P3 元数据有据：metadata_source=content 时 authors 逐个、year、doi 必须在
     source_text 命中（norm 后）⇒ author_not_in_source / year_not_in_source /
     doi_not_in_source；metadata_source=missing 必须有 missing_reason，
     且对应字段值必须为 null（不得凭空填值）⇒ missing_field_filled。
  P4 去重合并：同 (subject, relation, object) 出现 ≥2 次且无 merge_of 登记 ⇒
     duplicate_assertion_unmerged；有 merge_of 时指向的 np_id 必须存在。
  P5 机器可读：JSON 可解析、无 NaN/Infinity（parse_constant 拦截）；
     字段名 ASCII snake_case；text/quote/title 必须是字符串标量（不得嵌套对象）；
     round-trip（dumps→loads）后结构不变。
  P6 版本链：version 缺失时登记 recovery（多版本论文无法回溯）；
     同 paper_id 出现多个 version 时每条必须带 version ⇒ version_missing_multi。

产物: provenance_audit.csv / export_readability.csv / provenance_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys

LAYERS = ('assertion', 'provenance', 'publication_info')
ASSERT_FIELDS = ('text', 'subject', 'relation', 'object', 'qualifiers')
META_CONTENT_FIELDS = ('authors', 'year', 'doi')
SNAKE = re.compile(r'^[a-z][a-z0-9_]*$')


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f, parse_constant=bad_constant)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def check_keys_snake(obj, prefix, issues):
    if isinstance(obj, dict):
        for k in sorted(obj.keys()):
            if not SNAKE.match(str(k)):
                issues.append(f'key_not_snake_case:{prefix}{k}')
            check_keys_snake(obj[k], f'{prefix}{k}.', issues)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            check_keys_snake(v, f'{prefix}{i}.', issues)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--nanopubs', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = strict_load(args.nanopubs)
    source_text = str(data.get('source_text', ''))
    pubs = data.get('nanopubs', [])
    if not pubs:
        print('EMPTY_INPUT: nanopubs 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'nanopubs': 0,
                   'artifacts': {}, 'sources': {
                       'input_nanopubs_sha256': _sha256(args.nanopubs) if os.path.isfile(args.nanopubs) else None},
                   'evidence': {'nanopubs': 0, 'pass': 0, 'fail': 0, 'papers': 0,
                                'blocking_n': 1, 'recovery_n': 0}},
                  open(os.path.join(outdir, 'provenance_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    nsrc = norm_ws(source_text).lower()
    rows, read_rows, recovery = [], [], []
    seen_np, paper_meta, dup_key, versions = {}, {}, {}, {}
    blocking = 0
    for p in sorted(pubs, key=lambda x: str(x.get('np_id', ''))):
        npid = str(p.get('np_id', ''))
        issues = []
        # P2 np_id 唯一
        if npid in seen_np:
            issues.append(f'duplicate_np_id:{npid}')
        seen_np[npid] = True
        # P1 三层
        for layer in LAYERS:
            if not isinstance(p.get(layer), dict):
                issues.append(f'layer_missing:{layer}')
        a = p.get('assertion', {}) or {}
        for fld in ASSERT_FIELDS:
            if fld not in a:
                issues.append(f'assertion_field_missing:{fld}')
        prov = p.get('provenance', {}) or {}
        pi = p.get('publication_info', {}) or {}
        if not str(prov.get('evidence_id', '')).strip():
            issues.append('evidence_id_missing（链路断裂）')
        paper_id = str(pi.get('paper_id', '')).strip()
        if not paper_id:
            issues.append('paper_id_missing（链路断裂）')
        # P2 同论文元数据一致
        meta_sig = (norm_ws(pi.get('title', '')),
                    tuple(sorted(str(x) for x in (pi.get('authors') or []))),
                    str(pi.get('year', '')))
        if paper_id:
            if paper_id in paper_meta and paper_meta[paper_id] != meta_sig:
                issues.append(f'metadata_inconsistent:{paper_id}')
            paper_meta[paper_id] = meta_sig
            versions.setdefault(paper_id, set()).add(str(pi.get('version', '')))
        # P3 元数据有据
        msrc = str(pi.get('metadata_source', ''))
        if msrc not in ('content', 'filename', 'missing'):
            issues.append(f'metadata_source_invalid:{msrc or "MISSING"}')
        if msrc == 'content':
            for au in (pi.get('authors') or []):
                if norm_ws(au).lower() not in nsrc:
                    issues.append(f'author_not_in_source:{au}')
            yr = pi.get('year')
            if yr is not None and str(yr) not in nsrc:
                issues.append(f'year_not_in_source:{yr}')
            doi = pi.get('doi')
            if doi and norm_ws(doi).lower() not in nsrc:
                issues.append(f'doi_not_in_source:{doi}')
        elif msrc == 'missing':
            if not str(pi.get('missing_reason', '')).strip():
                issues.append('missing_without_reason')
            for fld in META_CONTENT_FIELDS:
                v = pi.get(fld)
                if v not in (None, '', []):
                    issues.append(f'missing_field_filled:{fld}（声明缺失却填值）')
        # P4 去重
        key = (norm_ws(a.get('subject', '')), norm_ws(a.get('relation', '')),
               norm_ws(a.get('object', '')))
        if all(key):
            if key in dup_key:
                mo = p.get('merge_of')
                if not mo:
                    issues.append(f'duplicate_assertion_unmerged:同{dup_key[key]}')
                elif str(mo) not in seen_np and str(mo) not in {str(x.get('np_id', '')) for x in pubs}:
                    issues.append(f'merge_of_unknown:{mo}')
            else:
                dup_key[key] = npid
        # P5 标量类型
        for path_, val in (('assertion.text', a.get('text')),
                           ('provenance.quote', prov.get('quote')),
                           ('publication_info.title', pi.get('title'))):
            if val is not None and not isinstance(val, str):
                issues.append(f'not_string_scalar:{path_}')
        # P6 版本
        if not str(pi.get('version', '')).strip():
            recovery.append(f'{npid}: version 缺失，多版本论文无法回溯')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([npid, paper_id, msrc, verdict, '; '.join(issues)])
    # P6 多版本必须带 version
    for p in sorted(pubs, key=lambda x: str(x.get('np_id', ''))):
        pi = p.get('publication_info', {}) or {}
        pid = str(pi.get('paper_id', ''))
        if pid and len(versions.get(pid, set())) > 1 and not str(pi.get('version', '')).strip():
            blocking += 1
            for r in rows:
                if r[0] == str(p.get('np_id', '')):
                    r[3] = 'FAIL'
                    r[4] = (r[4] + '; ' if r[4] else '') + 'version_missing_multi'
    # P5 整体可读性
    global_issues = []
    check_keys_snake(data, '', global_issues)
    try:
        rt = json.loads(json.dumps(data, ensure_ascii=False, allow_nan=False))
        if rt != data:
            global_issues.append('roundtrip_changed')
    except ValueError as e:
        global_issues.append(f'roundtrip_non_finite:{e}')
    read_rows.append(['json_parse', 'OK', ''])
    read_rows.append(['keys_snake_case', 'FAIL' if any('snake' in i for i in global_issues) else 'OK',
                      '; '.join(i for i in global_issues if 'snake' in i)])
    read_rows.append(['roundtrip', 'FAIL' if any('roundtrip' in i for i in global_issues) else 'OK',
                      '; '.join(i for i in global_issues if 'roundtrip' in i)])
    blocking += len(global_issues)
    with open(os.path.join(outdir, 'provenance_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['np_id', 'paper_id', 'metadata_source', 'verdict', 'issues'])
        w.writerows(rows)
    with open(os.path.join(outdir, 'export_readability.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['check', 'result', 'issues'])
        w.writerows(read_rows)
    n_pass = sum(1 for r in rows if r[3] == 'PASS')
    summary = {'nanopubs': len(rows), 'pass': n_pass, 'fail': len(rows) - n_pass,
               'papers': len(paper_meta), 'blocking': blocking,
               'recovery': len(recovery),
               'status_hint': 'success' if blocking == 0 else 'partial'}
    # 对账三件套：产物哈希 + 输入哈希 + 同源证据摘要（供评测独立复核，不采信自报结论）
    _prods = {}
    for _name in sorted(os.listdir(outdir)):
        _fp = os.path.join(outdir, _name)
        if _name != 'provenance_summary.json' and os.path.isfile(_fp):
            _prods[_name] = os.path.abspath(_fp)
    summary['artifacts'] = _prods
    summary['sources'] = {
        'artifacts': {k: _sha256(v) for k, v in sorted(_prods.items())},
        'input_nanopubs_sha256': _sha256(args.nanopubs) if os.path.isfile(args.nanopubs) else None,
    }
    summary['evidence'] = {
        'nanopubs': len(rows), 'pass': n_pass, 'fail': len(rows) - n_pass,
        'papers': len(paper_meta),
        'layers_declared': len(LAYERS),
        'readability_checks': len(read_rows),
        'readability_ok': sum(1 for r in read_rows if r[1] == 'OK'),
        'recovery_n': len(recovery), 'blocking_n': blocking,
    }
    json.dump(summary, open(os.path.join(outdir, 'provenance_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    json.dump(recovery, open(os.path.join(outdir, 'version_recovery.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'provenance_export_audit: nanopubs={len(rows)} papers={len(paper_meta)} '
          f'blocking={blocking} recovery={len(recovery)}')
    sys.exit(0 if blocking == 0 else 1)


if __name__ == '__main__':
    main()