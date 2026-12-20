#!/usr/bin/env python3
r"""assertion_granularity_audit.py — 断言粒度审计（拆得细）

对 assertions.json 逐条做可执行粒度判据，拦截「整段塞一个字段」「复合句未拆」
「条件限定丢失」「主体混淆」「断言过宽」。纯标准库，无网络。

输入 assertions.json:
{
  "source_text": "<材料全文，逐字>",
  "assertions": [
    {"np_id": "a01", "text": "<断言句>", "source_span": "<原文对应片段，逐字>",
     "subject": "<主体>", "relation": "<受控词表关系>", "object": "<客体/值>",
     "qualifiers": ["<条件/范围限定>"], "split_from": "<复合句原句，若由拆分而来>",
     "confidence_basis": "<置信度依据>"}
  ]
}

判据（全部可复算）：
  G1 长度上限：断言 text > 220 字符 ⇒ overlong_assertion（整段塞字段嫌疑）。
  G2 复合句未拆：text 内含 ≥2 个独立谓词小句（分号/「并且/同时/而/且」连接，
     或 ≥2 个「X 提高/降低/增加/减少/优于/导致」类谓词）且无 split_from ⇒ compound_not_split。
  G3 逐字回核：text 的核心内容词必须在 source_span 或 source_text 命中；
     source_span 非空时必须逐字存在于 source_text ⇒ span_not_verbatim。
  G4 条件保留：split_from 含条件词（在…下/当/仅/only/under/at/with）而断言
     text+qualifiers 均不含 ⇒ qualifier_dropped。
  G5 主体一致：subject 必须出现在 text 或 source_span 中 ⇒ subject_not_in_assertion。
  G6 过宽拦截：text 含全称量词（所有/全部/任何/always/all/never/无一）而
     source_span 无对应全称表述 ⇒ overbroad_quantifier。
  G7 np_id 唯一；relation 必须在受控词表（见 RELATION_VOCAB）⇒ relation_out_of_vocab。
  G8 置信度依据必填（confidence_basis 非空）。

产物: granularity_audit.csv / granularity_summary.json / split_suggestions.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys

MAX_LEN = 220
RELATION_VOCAB = (
    'increases', 'decreases', 'improves', 'reduces', 'causes', 'correlates_with',
    'equals', 'measured_as', 'outperforms', 'contains', 'located_in',
    'derived_from', 'compared_with', 'reported_as', 'limited_to',
)
PRED_PATTERN = re.compile(
    r'(提高|提升|降低|增加|减少|优于|导致|抑制|促进|增强|削弱|'
    r'increas\w*|decreas\w*|reduc\w*|improv\w*|caus\w*|outperform\w*|'
    r'enhanc\w*|inhibit\w*)', re.I)
COMPOUND_JOIN = re.compile(r'(；|;|并且|同时|而且|此外|,\s*and\s|;\s*|\s而\s)')
COND_WORDS = re.compile(r'(在.{0,12}(条件|下|时)|当|仅|只有|only|under|when|at\s|with\s)', re.I)
UNIVERSAL = re.compile(r'(所有|全部|任何|总是|一律|always|all\s|every|never|无一|任何情况)', re.I)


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


def content_words(s):
    """提取内容词（中文按 2 字以上连续段，英文按词），用于逐字回核。"""
    zh = re.findall(r'[\u4e00-\u9fff]{2,}', s)
    en = [w.lower() for w in re.findall(r'[A-Za-z][A-Za-z0-9\-]{2,}', s)]
    nums = re.findall(r'\d+(?:\.\d+)?', s)
    return zh, en, nums


def audit_one(a, source_text):
    issues, recovery = [], []
    text = str(a.get('text', ''))
    span = str(a.get('source_span', ''))
    npid = a.get('np_id', '?')
    # G1 长度
    if len(text) > MAX_LEN:
        issues.append(f'overlong_assertion:len={len(text)}>{MAX_LEN}')
    # G2 复合句
    joins = len(COMPOUND_JOIN.findall(text))
    preds = len(PRED_PATTERN.findall(text))
    if (joins >= 1 and preds >= 2) or preds >= 3:
        if not a.get('split_from'):
            issues.append(f'compound_not_split:joins={joins},preds={preds}')
            recovery.append(f'{npid}: 建议按连接词/谓词拆为 {preds} 条单一断言')
    # G3 逐字回核
    if span and span not in source_text:
        issues.append('span_not_verbatim（证据片段必须逐字存在于原文）')
    zh, en, nums = content_words(text)
    hay = span if span else source_text
    miss_zh = [w for w in zh if w not in hay]
    miss_en = [w for w in en if w not in hay.lower()]
    miss_num = [n for n in nums if n not in hay]
    if span:
        # 断言允许改写，但数字与关键实体不得凭空出现
        if miss_num:
            issues.append('numbers_not_in_span:' + ','.join(miss_num))
        total = len(zh) + len(en)
        if total and len(miss_zh) + len(miss_en) >= max(2, 0.8 * total):
            issues.append('content_not_in_span（断言内容与证据片段无交集）')
    else:
        if not (zh or en):
            issues.append('empty_assertion_text')
        elif miss_num:
            issues.append('numbers_not_in_source:' + ','.join(miss_num))
    # G4 条件保留
    sf = str(a.get('split_from', ''))
    if sf and COND_WORDS.search(sf):
        quals = ' '.join(str(q) for q in a.get('qualifiers', []))
        if not COND_WORDS.search(text) and not COND_WORDS.search(quals):
            issues.append('qualifier_dropped（拆分丢失条件限定）')
    # G5 主体一致
    subj = str(a.get('subject', ''))
    if not subj:
        issues.append('subject_missing')
    elif subj not in text and subj not in span:
        issues.append('subject_not_in_assertion（主体混淆嫌疑）')
    # G6 过宽：全称量词必须连同其限定对象在证据中有对应，不能「原文别处有全称词」就放行
    for m in UNIVERSAL.finditer(text):
        tail = text[m.end():m.end() + 40]
        scope_en = re.findall(r'[A-Za-z][A-Za-z0-9\-]*', tail)[:3]
        scope_zh = re.findall(r'[\u4e00-\u9fff]{2,6}', tail)[:1]
        hay = norm_span = (span or source_text).lower()
        scope_hit = False
        if scope_en:
            phrase = ' '.join(scope_en).lower()
            scope_hit = phrase in hay or all(w.lower() in hay for w in scope_en[:2])
        elif scope_zh:
            scope_hit = scope_zh[0] in (span or source_text)
        else:
            scope_hit = bool(UNIVERSAL.search(span or source_text))
        if not scope_hit:
            issues.append('overbroad_quantifier:scope=' + (
                ' '.join(scope_en) or (scope_zh[0] if scope_zh else m.group(0))))
            break
    # G7 词表
    rel = str(a.get('relation', ''))
    if rel not in RELATION_VOCAB:
        issues.append(f'relation_out_of_vocab:{rel or "MISSING"}')
    # G8 置信度依据
    if not str(a.get('confidence_basis', '')).strip():
        issues.append('confidence_basis_missing')
    return issues, recovery


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--assertions', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.assertions)
    source_text = str(data.get('source_text', ''))
    assertions = data.get('assertions', [])
    if not assertions or not source_text.strip():
        print('EMPTY_INPUT: assertions 或 source_text 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'assertions': len(assertions),
                   'artifacts': {}, 'sources': {
                       'input_assertions_sha256': _sha256(args.assertions) if os.path.isfile(args.assertions) else None},
                   'evidence': {'assertions': 0, 'pass': 0, 'fail': 0,
                                'blocking_n': 1, 'recovery_n': 0}},
                  open(os.path.join(outdir, 'granularity_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    rows, all_recovery, seen = [], [], {}
    blocking = 0
    for a in sorted(assertions, key=lambda x: str(x.get('np_id', ''))):
        npid = str(a.get('np_id', ''))
        issues, recovery = audit_one(a, source_text)
        if npid in seen:
            issues.append(f'duplicate_np_id:{npid}')
        seen[npid] = True
        all_recovery.extend(recovery)
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([npid, str(a.get('relation', '')), len(str(a.get('text', ''))),
                     verdict, '; '.join(issues)])
    with open(os.path.join(outdir, 'granularity_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['np_id', 'relation', 'text_len', 'verdict', 'issues'])
        w.writerows(rows)
    json.dump(all_recovery, open(os.path.join(outdir, 'split_suggestions.json'), 'w'),
              ensure_ascii=False, indent=2)
    n_pass = sum(1 for r in rows if r[3] == 'PASS')
    summary = {'assertions': len(rows), 'pass': n_pass, 'fail': len(rows) - n_pass,
               'blocking': blocking, 'recovery': len(all_recovery),
               'status_hint': 'success' if blocking == 0 else 'partial'}
    # 对账三件套：产物哈希 + 输入哈希 + 同源证据摘要（供评测独立复核，不采信自报结论）
    _prods = {}
    for _name in sorted(os.listdir(outdir)):
        _fp = os.path.join(outdir, _name)
        if _name != 'granularity_summary.json' and os.path.isfile(_fp):
            _prods[_name] = os.path.abspath(_fp)
    summary['artifacts'] = _prods
    summary['sources'] = {
        'artifacts': {k: _sha256(v) for k, v in sorted(_prods.items())},
        'input_assertions_sha256': _sha256(args.assertions) if os.path.isfile(args.assertions) else None,
    }
    summary['evidence'] = {
        'assertions': len(rows), 'pass': n_pass, 'fail': len(rows) - n_pass,
        'relation_distribution': {r: sum(1 for a in assertions if str(a.get('relation', '')) == r)
                                  for r in sorted({str(a.get('relation', '')) for a in assertions})},
        'recovery_n': len(all_recovery), 'blocking_n': blocking,
    }
    json.dump(summary, open(os.path.join(outdir, 'granularity_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'assertion_granularity_audit: assertions={len(rows)} pass={n_pass} '
          f'blocking={blocking} recovery={len(all_recovery)}')
    sys.exit(0 if blocking == 0 else 1)


if __name__ == '__main__':
    main()