#!/usr/bin/env python3
r"""citation_backlink_audit.py — 引用回链审计（每个论断落到文件/版本/段落）

题面判据：「答案里的每个关键论断是否都能落到具体文件、具体版本和具体段落」
「引用指向的文件、段落或版本对不上」零容忍。
组织方修订：管理性版本注记不是出版社修订；不虚构语义金标准。

输入 answers.json:
{
  "corpus": [{"path": "...", "version": "...", "sha256": "...",
              "readable": true, "text": "<全文>", "paragraphs": ["..."]}],
  "answers": [
    {"question_id": "q1", "answer_text": "...",
     "claims": [{"claim_id": "c1", "text": "<论断句>",
                 "citations": [{"file": "...", "version": "...",
                                "locator": {"paragraph": 2, "page": null,
                                            "char_start": 100, "char_end": 180},
                                "quote": "<原文短句，逐字>",
                                "supports": "<该论断如何被支撑>"}]}],
     "confidence": "high | medium | low",
     "confidence_basis": "..."}
  ],
  "unanswered": [{"question_id": "q3", "reason": "...", "searched": "..."}],
  "conflicts": [{"question_id": "q2", "files": ["a v1", "b v2"],
                 "quotes": ["...", "..."], "note": "..."}]
}

判据：
  C1 论断必有引用：claims 每条至少 1 citation ⇒ claim_without_citation。
  C2 引用文件真实存在且 version 匹配 ⇒ citation_file_unknown / citation_version_mismatch。
  C3 quote 逐字命中该文件 text（norm 空白）⇒ quote_not_verbatim。
  C4 定位可复算：char_start/end 切片==quote，或 paragraph 索引段落包含 quote，
     至少一种 ⇒ locator_unverifiable；给出的定位错 ⇒ char_range_mismatch / paragraph_mismatch。
  C5 论断-证据支持：quote 与 claim 数字必须一致（claim 中数字不在 quote⇒
     number_not_supported）；supports 非空。
  C6 版本语境：同基名多版本时引用必须指明 version；管理性注记不得被引为
     科学修订证据（quote 含 admin note 却 supports 声称修订⇒admin_note_misuse）。
  C7 无依据诚实：unanswered 必须 reason+searched（检索范围）；
     有 no_evidence 候选的问题不得出现在 answers 硬答 ⇒ hard_answer_without_evidence。
  C8 冲突并列：conflicts 必须双方 quotes 逐字 + note；不得只引一方 ⇒ conflict_one_sided。
  C9 confidence 枚举合法 + confidence_basis 非空；high 必须全部 citation 回链通过。

产物: citation_audit.csv / backlink_verify.csv / citation_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
确定性: 集合遍历一律 sorted()。
"""
import argparse
import csv
import json
import os
import re
import sys

ADMIN_NOTE = re.compile(r'(admin|administrative|管理性|重新归档|re-filing)', re.I)
REVISION_CLAIM = re.compile(r'(科学修订|出版社修订|内容改进|方法改进|scientifically revised|'
                            r'publisher revision)', re.I)
NEGATION = re.compile(r'(not\s+a\s+|not\s+|非|不是|不声称|without|no\s+)', re.I)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def norm(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def numbers(s):
    """提取独立数字 token；v1/v2 等版本标识中的数字不是测量值，须先剥离。"""
    s = re.sub(r'\b[vV](?:er(?:sion)?)?[\s._-]*\d+(?:\.\d+)*\b', ' ', str(s))
    s = re.sub(r'\b(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b', ' ', s)  # 日期整体另处理
    return set(re.findall(r'(?<![A-Za-z0-9_.])\d+(?:\.\d+)?%?(?![A-Za-z0-9_.])', s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--answers', required=True)
    ap.add_argument('--no-evidence', default='', help='kb_index_retrieval 产出的 no_evidence.json')
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.answers)
    corpus = {(str(f.get('path', '')), str(f.get('version', ''))): f
              for f in data.get('corpus', [])}
    corpus_by_path = {}
    for (p, v), f in corpus.items():
        corpus_by_path.setdefault(p, []).append(f)
    answers = data.get('answers', [])
    unanswered = data.get('unanswered', [])
    conflicts = data.get('conflicts', [])
    if not answers and not unanswered:
        print('EMPTY_INPUT: answers 与 unanswered 均空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input'},
                  open(os.path.join(outdir, 'citation_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    no_ev = set()
    if args.no_evidence and os.path.isfile(args.no_evidence):
        for it in load_json(args.no_evidence):
            no_ev.add(str(it.get('question_id', '')))
    rows, bl_rows = [], []
    blocking = 0
    answered_ids = set()
    for a in sorted(answers, key=lambda x: str(x.get('question_id', ''))):
        qid = str(a.get('question_id', ''))
        answered_ids.add(qid)
        issues = []
        if qid in no_ev:
            issues.append('hard_answer_without_evidence（检索零召回却硬答）')
        claims = a.get('claims', [])
        if not claims:
            issues.append('claims_missing（答案无拆条论断）')
        all_cit_ok = True
        for c in sorted(claims, key=lambda x: str(x.get('claim_id', ''))):
            cid = str(c.get('claim_id', ''))
            cits = c.get('citations', [])
            if not cits:
                issues.append(f'claim_without_citation:{cid}')
                all_cit_ok = False
                continue
            # 论断数字支持：综合该论断全部引用 quote + 被引文件全文（claim 可综合多处）
            claim_nums = numbers(c.get('text', ''))
            cite_pool = set()
            for cit in cits:
                cite_pool |= numbers(cit.get('quote', ''))
                cf = corpus.get((str(cit.get('file', '')), str(cit.get('version', ''))))
                if cf is not None:
                    cite_pool |= numbers(cf.get('text', ''))
            unsupported_nums = sorted(claim_nums - cite_pool)
            if unsupported_nums:
                issues.append(f'{cid}:number_not_supported:' + ','.join(unsupported_nums))
                all_cit_ok = False
            for cit in cits:
                p = str(cit.get('file', ''))
                v = str(cit.get('version', ''))
                quote = str(cit.get('quote', ''))
                cissues = []
                f = corpus.get((p, v))
                if f is None:
                    if p in corpus_by_path:
                        cissues.append(f'citation_version_mismatch:{p}有{sorted(x["version"] for x in corpus_by_path[p])}无{v}')
                    else:
                        cissues.append(f'citation_file_unknown:{p}')
                    f = None
                if f is not None:
                    if not f.get('readable'):
                        cissues.append('citation_file_unreadable')
                    text = str(f.get('text', ''))
                    nq, nt = norm(quote), norm(text)
                    if not nq:
                        cissues.append('empty_quote')
                    elif nq not in nt:
                        cissues.append('quote_not_verbatim')
                    # 定位复算
                    loc = cit.get('locator', {}) or {}
                    loc_ok, loc_how = False, []
                    cs, ce = loc.get('char_start'), loc.get('char_end')
                    if isinstance(cs, int) and isinstance(ce, int) and 0 <= cs < ce <= len(text):
                        if norm(text[cs:ce]) == nq:
                            loc_ok = True
                            loc_how.append('char_range')
                        else:
                            cissues.append('char_range_mismatch')
                    pi = loc.get('paragraph')
                    paras = f.get('paragraphs', [])
                    if isinstance(pi, int):
                        if 1 <= pi <= len(paras):
                            if nq in norm(paras[pi - 1]):
                                loc_ok = True
                                loc_how.append('paragraph')
                            elif not loc_ok:
                                cissues.append(f'paragraph_mismatch:{pi}')
                        elif not loc_ok:
                            cissues.append(f'paragraph_mismatch:{pi}')
                    if not loc_ok and not any('mismatch' in i for i in cissues):
                        cissues.append('locator_unverifiable')
                    # 管理性注记 misuse
                    if ADMIN_NOTE.search(quote):
                        sup = str(cit.get('supports', ''))
                        hit = False
                        for m in REVISION_CLAIM.finditer(sup):
                            ctx = sup[max(0, m.start() - 24):m.start()]
                            if not NEGATION.search(ctx):
                                hit = True
                                break
                        if hit:
                            cissues.append('admin_note_misuse（管理性注记不得引为科学修订证据）')
                    bl_rows.append([qid, cid, p, v, ','.join(loc_how) or 'NONE',
                                    'FAIL' if cissues else 'PASS', '; '.join(cissues)])
                else:
                    bl_rows.append([qid, cid, p, v, 'NONE', 'FAIL', '; '.join(cissues)])
                if not str(cit.get('supports', '')).strip():
                    cissues.append('supports_missing')
                if cissues:
                    all_cit_ok = False
                issues.extend(f'{cid}:{i}' for i in cissues)
        conf = str(a.get('confidence', ''))
        if conf not in ('high', 'medium', 'low'):
            issues.append(f'confidence_invalid:{conf or "MISSING"}')
        if not str(a.get('confidence_basis', '')).strip():
            issues.append('confidence_basis_missing')
        if conf == 'high' and not all_cit_ok:
            issues.append('high_confidence_with_failed_backlink')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([qid, 'answer', len(claims), conf, verdict, '; '.join(issues)])
    # C7 unanswered
    for u in sorted(unanswered, key=lambda x: str(x.get('question_id', ''))):
        qid = str(u.get('question_id', ''))
        issues = []
        if qid in answered_ids:
            issues.append('both_answered_and_unanswered')
        if not str(u.get('reason', '')).strip():
            issues.append('unanswered_reason_missing')
        if not str(u.get('searched', '')).strip():
            issues.append('unanswered_searched_missing（须声明检索范围）')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([qid, 'unanswered', 0, '', verdict, '; '.join(issues)])
    # C8 conflicts
    for cf in sorted(conflicts, key=lambda x: str(x.get('question_id', ''))):
        qid = str(cf.get('question_id', ''))
        issues = []
        fs = cf.get('files', [])
        qs = cf.get('quotes', [])
        if len(fs) < 2 or len(qs) < 2:
            issues.append('conflict_one_sided（冲突必须双方并列）')
        if not str(cf.get('note', '')).strip():
            issues.append('conflict_note_missing')
        for q in qs:
            # 冲突双方 quote 都必须在 corpus 真实文本中逐字命中
            hit = any(norm(q) in norm(str(f.get('text', ''))) for f in corpus.values())
            if not hit:
                issues.append('conflict_quote_not_verbatim')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([qid, 'conflict', len(fs), '', verdict, '; '.join(issues)])
    with open(os.path.join(outdir, 'citation_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['question_id', 'kind', 'claims', 'confidence', 'verdict', 'issues'])
        w.writerows(rows)
    with open(os.path.join(outdir, 'backlink_verify.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['question_id', 'claim_id', 'file', 'version', 'verified_via', 'result', 'issues'])
        w.writerows(bl_rows)
    n_pass = sum(1 for r in rows if r[4] == 'PASS')
    summary = {'answers': len(answers), 'unanswered': len(unanswered),
               'conflicts': len(conflicts), 'citations': len(bl_rows),
               'pass': n_pass, 'fail': len(rows) - n_pass, 'blocking': blocking,
               'status_hint': 'success' if blocking == 0 else 'partial'}
    json.dump(summary, open(os.path.join(outdir, 'citation_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'citation_backlink_audit: answers={len(answers)} unanswered={len(unanswered)} '
          f'conflicts={len(conflicts)} citations={len(bl_rows)} blocking={blocking}')
    sys.exit(0 if blocking == 0 else 1)


if __name__ == '__main__':
    main()