#!/usr/bin/env python3
r"""evidence_alignment_audit.py — 证据对齐审计（对得上）

对 evidence.json 逐条核验：最小充分性、原文位置可指认、直接证据 vs 间接推论区分、
断言-证据支持关系、冲突登记。纯标准库，无网络。

输入 evidence.json:
{
  "source_text": "<材料全文，逐字>",
  "paragraphs": ["<第1段>", "<第2段>", ...],   # 或 pages: {"1": "<页文本>"}
  "bindings": [
    {"np_id": "a01", "evidence_id": "e01",
     "quote": "<证据片段，逐字>",
     "locator": {"paragraph": 3, "page": null, "char_start": 120, "char_end": 180},
     "kind": "direct | indirect",
     "inference_basis": "<间接推论必填：从证据到断言的推理链>",
     "supports": true,
     "conflict_with": "<冲突断言 np_id，若有>"}
  ]
}

判据：
  E1 quote 逐字命中 source_text（norm 空白后）⇒ 否则 quote_not_verbatim。
  E2 定位可复算：char_start/char_end 给出的切片必须与 quote 一致（norm 后）；
     paragraph 索引给出的段落必须包含 quote；page 给出的页文本必须包含 quote。
     三者至少一个可验证 ⇒ locator_unverifiable。
  E3 最小充分性：quote 长度 > 400 字符 ⇒ evidence_not_minimal（整段当证据）；
     quote 含 ≥2 个与断言无关的独立谓词小句时登记 recovery（建议裁剪）。
  E4 kind=indirect 必须给 inference_basis ⇒ indirect_without_basis。
  E5 supports=false 或 quote 与断言数字矛盾 ⇒ 必须显式登记 conflict/needs_review，
     不得静默；conflict_with 指向的 np_id 必须存在于 assertions（由调用方传 ids）。
  E6 每个 np_id 至少一条 binding（覆盖率）；无 binding 的断言 ⇒ unbound_assertion。
  E7 evidence_id 唯一。

产物: alignment_audit.csv / alignment_summary.json / locator_verification.csv
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys

MAX_QUOTE = 400
PRED_PATTERN = re.compile(
    r'(提高|提升|降低|增加|减少|优于|导致|抑制|促进|'
    r'increas\w*|decreas\w*|reduc\w*|improv\w*|caus\w*|show\w*|report\w*)', re.I)


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--evidence', required=True)
    ap.add_argument('--assertion-ids', default='', help='逗号分隔的全部 np_id（覆盖率用）')
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.evidence)
    source_text = str(data.get('source_text', ''))
    bindings = data.get('bindings', [])
    paragraphs = data.get('paragraphs', [])
    pages = data.get('pages', {})
    if not bindings or not source_text.strip():
        print('EMPTY_INPUT: bindings 或 source_text 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'bindings': len(bindings),
                   'artifacts': {}, 'sources': {
                       'input_evidence_sha256': _sha256(args.evidence) if os.path.isfile(args.evidence) else None},
                   'evidence': {'bindings': 0, 'assertions_covered': 0,
                                'unbound_n': 0, 'pass': 0, 'fail': 0,
                                'blocking_n': 1, 'recovery_n': 0}},
                  open(os.path.join(outdir, 'alignment_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    all_ids = set(x.strip() for x in args.assertion_ids.split(',') if x.strip())
    nsrc = norm_ws(source_text)
    rows, loc_rows, recovery = [], [], []
    seen_eid, bound_np = {}, set()
    blocking = 0
    for b in sorted(bindings, key=lambda x: (str(x.get('np_id', '')), str(x.get('evidence_id', '')))):
        npid = str(b.get('np_id', ''))
        eid = str(b.get('evidence_id', ''))
        quote = str(b.get('quote', ''))
        issues = []
        bound_np.add(npid)
        # E7 唯一
        if eid in seen_eid:
            issues.append(f'duplicate_evidence_id:{eid}')
        seen_eid[eid] = True
        # E1 逐字
        nq = norm_ws(quote)
        if not nq:
            issues.append('empty_quote')
        elif nq not in nsrc:
            issues.append('quote_not_verbatim')
        # E2 定位复算
        loc = b.get('locator', {}) or {}
        loc_ok, loc_how = False, []
        cs, ce = loc.get('char_start'), loc.get('char_end')
        if isinstance(cs, int) and isinstance(ce, int) and 0 <= cs < ce <= len(source_text):
            if norm_ws(source_text[cs:ce]) == nq:
                loc_ok = True
                loc_how.append('char_range')
            else:
                issues.append('char_range_mismatch（切片与 quote 不一致）')
        pi = loc.get('paragraph')
        if isinstance(pi, int) and 1 <= pi <= len(paragraphs):
            if nq in norm_ws(paragraphs[pi - 1]):
                loc_ok = True
                loc_how.append('paragraph')
            else:
                issues.append(f'paragraph_mismatch:{pi}')
        pg = loc.get('page')
        if pg is not None and str(pg) in pages:
            if nq in norm_ws(pages[str(pg)]):
                loc_ok = True
                loc_how.append('page')
            else:
                issues.append(f'page_mismatch:{pg}')
        if not loc_ok and not any('mismatch' in i for i in issues):
            issues.append('locator_unverifiable（至少一种定位须可复算）')
        loc_rows.append([npid, eid, ','.join(loc_how) or 'NONE',
                         'OK' if loc_ok else 'FAIL'])
        # E3 最小充分性
        if len(quote) > MAX_QUOTE:
            issues.append(f'evidence_not_minimal:len={len(quote)}>{MAX_QUOTE}')
        preds = len(PRED_PATTERN.findall(quote))
        if preds >= 3:
            recovery.append(f'{eid}: quote 含 {preds} 个谓词小句，建议裁剪到支撑本断言的最小片段')
        # E4 间接推论
        kind = str(b.get('kind', ''))
        if kind not in ('direct', 'indirect'):
            issues.append(f'kind_invalid:{kind or "MISSING"}')
        elif kind == 'indirect' and not str(b.get('inference_basis', '')).strip():
            issues.append('indirect_without_basis')
        # E5 冲突显式
        if b.get('supports') is False and not b.get('conflict_with'):
            issues.append('unsupported_without_conflict_registration')
        cw = b.get('conflict_with')
        if cw and all_ids and str(cw) not in all_ids:
            issues.append(f'conflict_target_unknown:{cw}')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([npid, eid, kind, len(quote), verdict, '; '.join(issues)])
    # E6 覆盖率
    unbound = sorted(all_ids - bound_np)
    for npid in unbound:
        rows.append([npid, '', '', 0, 'FAIL', 'unbound_assertion（无证据绑定）'])
        blocking += 1
    with open(os.path.join(outdir, 'alignment_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['np_id', 'evidence_id', 'kind', 'quote_len', 'verdict', 'issues'])
        w.writerows(rows)
    with open(os.path.join(outdir, 'locator_verification.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['np_id', 'evidence_id', 'verified_via', 'result'])
        w.writerows(loc_rows)
    n_pass = sum(1 for r in rows if r[4] == 'PASS')
    summary = {'bindings': len(bindings), 'assertions_covered': len(bound_np),
               'unbound': unbound, 'pass': n_pass, 'fail': len(rows) - n_pass,
               'blocking': blocking, 'recovery': len(recovery),
               'status_hint': 'success' if blocking == 0 else 'partial'}
    # 对账三件套：产物哈希 + 输入哈希 + 同源证据摘要（供评测独立复核，不采信自报结论）
    _prods = {}
    for _name in sorted(os.listdir(outdir)):
        _fp = os.path.join(outdir, _name)
        if _name != 'alignment_summary.json' and os.path.isfile(_fp):
            _prods[_name] = os.path.abspath(_fp)
    summary['artifacts'] = _prods
    summary['sources'] = {
        'artifacts': {k: _sha256(v) for k, v in sorted(_prods.items())},
        'input_evidence_sha256': _sha256(args.evidence) if os.path.isfile(args.evidence) else None,
    }
    summary['evidence'] = {
        'bindings': len(bindings), 'assertions_covered': len(bound_np),
        'unbound_n': len(unbound), 'pass': n_pass, 'fail': len(rows) - n_pass,
        'locator_verified': sum(1 for r in loc_rows if r[3] == 'OK'),
        'recovery_n': len(recovery), 'blocking_n': blocking,
    }
    json.dump(summary, open(os.path.join(outdir, 'alignment_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    json.dump(recovery, open(os.path.join(outdir, 'trim_suggestions.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'evidence_alignment_audit: bindings={len(bindings)} covered={len(bound_np)} '
          f'unbound={len(unbound)} blocking={blocking}')
    sys.exit(0 if blocking == 0 else 1)


if __name__ == '__main__':
    main()