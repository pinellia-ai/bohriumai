#!/usr/bin/env python3
"""citation_support_audit.py — 引用支持四级判定审计（S1-S8）。

本题专属（引用是否支持结论）：引用清单与正文标记数对账、孤儿/未引用检出、
四级判定（fully/partially/not_supported/unverifiable）逐条有逐字证据、
**主题相关≠完整支持**（结论超出引文范围检出）、被引内容不在材料内⇒unverifiable 不猜、
证据定位可复算（页/段/句落到原文）。
纯 Python3 标准库，确定性输出。

用法:
  python3 citation_support_audit.py --case case.json --review review.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

VERDICTS = ('fully_supported', 'partially_supported', 'not_supported', 'unverifiable')
# 过度推断标记：论断中的因果/全称词在被引证据中无对应
CAUSAL_CLAIM = re.compile(r'(导致|引起|使得|causes?|leads?\s+to|results?\s+in|because)', re.I)
UNIVERSAL_CLAIM = re.compile(r'(所有|全部|任何|总是|always|all\s|every|never)', re.I)
NEGATION = re.compile(r'(not\s+a\s+|not\s+|非|不是|不声称|不得|without|no\s+)', re.I)


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip().lower()


def numbers(s):
    s = re.sub(r'\b[vV](?:er(?:sion)?)?[\s._-]*\d+(?:\.\d+)*\b', ' ', str(s))
    s = re.sub(r'\b(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b', ' ', s)
    return set(re.findall(r'(?<![A-Za-z0-9_.])\d+(?:\.\d+)?%?(?![A-Za-z0-9_.])', s))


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

    paragraphs = case.get('paragraphs') or []
    references = case.get('references') or []
    cited_texts = case.get('cited_texts') or {}
    verifications = rv.get('verifications') or []
    inventory = rv.get('citation_inventory') or {}
    if not paragraphs and not verifications:
        print('EMPTY_INPUT: 原文/核验记录全空，无法审计')
        write_csv(os.path.join(args.out, 'support_audit.csv'),
                  ['cite_id', 'check', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    full_text = '\n'.join(str(p.get('src', '')) for p in paragraphs)
    para_by = {p.get('para'): p for p in paragraphs}
    ref_ids = {str(r.get('ref_id', '')) for r in references}

    # S1 引用清单对账：正文标记总数（脚本重抽）== inventory.in_text_total == verifications 覆盖
    marks = re.findall(r'\[\d+(?:[,，\-–]\s*\d+)*\]', full_text)
    n_marks = len(marks)
    reported = inventory.get('in_text_total')
    if reported != n_marks:
        issues.append(f'citation_count_mismatch:reported={reported},recount={n_marks}')
    # S2 孤儿引用/未引用条目
    cited_in_text = set()
    for m in marks:
        for n in re.findall(r'\d+', m):
            cited_in_text.add(n)  # 裸编号口径，与 ref_ids 一致
    orphans = sorted(cited_in_text - ref_ids)          # 正文引了表中无（裸编号）
    orphan_shells = sorted(f'[{n}]' for n in orphans)  # 展示用带壳
    unreferenced = sorted(ref_ids - cited_in_text)     # 表中列了正文未引
    if orphans and inventory.get('orphans') != len(orphans):
        issues.append(f'orphan_count_mismatch:reported={inventory.get("orphans")},recount={len(orphans)}:{orphan_shells}')
    if unreferenced and inventory.get('unreferenced') != len(unreferenced):
        issues.append(f'unreferenced_count_mismatch:reported={inventory.get("unreferenced")},recount={len(unreferenced)}')

    # S3-S8 逐条核验
    n_ok = 0
    seen_cite = set()
    for v in sorted(verifications, key=lambda x: str(x.get('cite_id', ''))):
        cid = str(v.get('cite_id', ''))
        vissues = []
        if cid in seen_cite:
            vissues.append(f'cite_duplicate:{cid}')
        seen_cite.add(cid)
        verdict = str(v.get('verdict', ''))
        if verdict not in VERDICTS:
            vissues.append(f'verdict_unknown:{verdict}')
        claim = str(v.get('claim', ''))
        quote = str(v.get('evidence_quote', ''))
        ref = str(v.get('ref', ''))
        ref_bare = re.sub(r'\[|\]', '', ref).strip()  # "[3]" → "3"（两种写法都接受）
        # S3 定位可复算：loc 指向的段落原文须真实含 claim 关键内容
        loc = v.get('loc') or {}
        pn = loc.get('paragraph')
        sp = para_by.get(pn)
        if sp is None:
            vissues.append(f'loc_paragraph_unknown:{pn}')
        else:
            page = loc.get('page')
            if page is not None and sp.get('page') is not None and page != sp.get('page'):
                vissues.append(f'loc_page_mismatch:{page}!={sp.get("page")}')
            # claim 须能在该段原文找到词面锚点（防凭空论断）
            cw = set(re.findall(r'[A-Za-z][A-Za-z0-9\-]{3,}|[\u4e00-\u9fff]{2,}', claim.lower()))
            sw = set(re.findall(r'[A-Za-z][A-Za-z0-9\-]{3,}|[\u4e00-\u9fff]{2,}',
                                str(sp.get('src', '')).lower()))
            if cw and len(cw - sw) / len(cw) > 0.5:
                vissues.append('claim_not_anchored_in_loc（论断须落到定位段原文）')
        # S4 引用匹配：ref 须在参考文献表（孤儿须显式登记）
        if ref_bare and ref_bare not in ref_ids and ref_bare not in orphans:
            vissues.append(f'ref_unknown:{ref}')
        # S5 逐字证据：非 unverifiable 须有 quote 且逐字命中被引内容
        if verdict != 'unverifiable':
            if not quote.strip():
                vissues.append('evidence_quote_empty')
            else:
                ct = cited_texts.get(ref_bare, '') or cited_texts.get(ref, '')
                if not ct:
                    vissues.append(f'cited_text_missing:{ref}（被引内容不在材料内应判 unverifiable）')
                elif norm_ws(quote) not in norm_ws(ct):
                    vissues.append('evidence_quote_not_verbatim（证据须逐字命中被引内容）')
        else:
            # unverifiable 须说明缺什么，不得挂逐字证据冒充可核验
            if not str(v.get('missing_reason', '')).strip():
                vissues.append('unverifiable_without_missing_reason')
        # S6 主题相关≠完整支持：fully_supported 须数字/因果/全称范围一致
        if verdict == 'fully_supported' and quote:
            cn, qn = numbers(claim), numbers(quote)
            lost = sorted(cn - qn)
            if lost:
                vissues.append(f'number_not_in_evidence:{",".join(lost)}（论断数字须在被引证据中）')
            if CAUSAL_CLAIM.search(claim) and not CAUSAL_CLAIM.search(quote):
                vissues.append('causal_overclaim（论断因果但引文无因果表述）')
            if UNIVERSAL_CLAIM.search(claim) and not UNIVERSAL_CLAIM.search(quote):
                vissues.append('scope_overclaim（论断全称但引文无全称范围）')
        # S7 比对说明与建议非空（可复核）
        if not str(v.get('comparison', '')).strip():
            vissues.append('comparison_empty（须一句比对说明）')
        if verdict in ('partially_supported', 'not_supported') and not str(v.get('suggestion', '')).strip():
            vissues.append('suggestion_missing（部分/不支持须给修改建议）')
        # S8 not_supported 须有明确超范围/不符依据
        if verdict == 'not_supported' and not str(v.get('comparison', '')).strip():
            vissues.append('not_supported_without_basis')
        ok = not vissues
        if ok:
            n_ok += 1
        rows.append([cid, verdict, 'PASS' if ok else 'FAIL', ';'.join(vissues)])
        issues.extend(f'{cid}: {i}' for i in vissues)

    # 覆盖对账：verifications 须覆盖全部正文引用标记对应的论断
    if n_marks and len(verifications) < inventory.get('in_text_total', n_marks):
        recovery.append(f'verifications={len(verifications)} < in_text_total={n_marks}，请确认逐条覆盖')

    write_csv(os.path.join(args.out, 'support_audit.csv'),
              ['cite_id', 'check', 'verdict', 'issues'], rows)
    summary = {
        'in_text_marks': n_marks, 'references': len(references),
        'verifications': len(verifications), 'pass': n_ok,
        'orphans': orphans, 'unreferenced': unreferenced,
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'support_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'citation_support_audit: marks={n_marks} refs={len(references)} '
          f'verifications={len(verifications)} pass={n_ok} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())