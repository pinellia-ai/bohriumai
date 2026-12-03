#!/usr/bin/env python3
r"""kb_index_retrieval.py — 知识库索引与检索范围审计（多文件检索）

题面判据：「处理跨目录、跨格式、含重复副本与历史版本的文件集合，明确检索范围与召回策略」
「换一个人拿着提交的记录，能不能把同样的问答重新走一遍」。
组织方修订：真实 9 文档库 + 别名 + 管理性版本注记；不虚构语义金标准。

纯标准库实现倒排索引 + 确定性检索，产出可复跑的检索记录。

输入 kb_corpus.json:
{
  "files": [{"path": "...", "version": "v1|v2|...", "sha256": "...",
             "readable": true, "text": "<抽取文本，不可读则空>",
             "unreadable_reason": "<不可读原因>"}],
  "questions": [{"question_id": "q1", "text": "...",
                 "version_context": "<问题版本语境，如 最新|v1|2023>",
                 "terms": ["<检索词>"]}]
}

判据：
  R1 索引覆盖：每个 readable 文件必须进索引（chunks>0）；不可读文件必须
     unreadable_reason 且计入检索范围声明 ⇒ index_missing / unreadable_without_reason。
  R2 重复副本：同 sha256 文件归并为一组，检索命中只记 canonical（最早路径排序），
     副本命中不得重复计数 ⇒ duplicate_hit_inflation。
  R3 版本区分：同基名多版本各自独立索引块（version 字段必填）；
     问题有 version_context 时命中必须匹配语境（最新⇒链末端；指定 vN⇒该版本）
     ⇒ version_context_mismatch。
  R4 召回记录：每问题产出 hits[{path, version, chunk_id, score, matched_terms}]，
     score=命中词数/问题词数（确定性，无随机）；hits 按 (-score, path, chunk_id) 排序。
  R5 检索范围声明：searched_files / readable_files / unreadable_files / chunks 计数
     必须与索引真实一致 ⇒ scope_mismatch。
  R6 零召回诚实：hits=[] 的问题必须登记 no_evidence_candidate（不得硬答）。

产物: kb_index.csv / retrieval_hits.csv / retrieval_scope.json / no_evidence.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
确定性: 集合遍历一律 sorted()；分块按固定 200 字符窗口；无随机。
"""
import argparse
import csv
import json
import os
import re
import sys

CHUNK_SIZE = 200
VER_SUFFIX = re.compile(r'[\s._-]*(?:v|ver|version|rev|revision)[\s._-]*\d+(?:\.\d+)*$', re.I)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def base_stem(path):
    return VER_SUFFIX.sub('', os.path.splitext(os.path.basename(path))[0]).strip().lower()


def tokenize(text):
    zh = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
    en = [w.lower() for w in re.findall(r'[A-Za-z][A-Za-z0-9\-]{2,}', text)]
    nums = re.findall(r'\d+(?:\.\d+)?%?', text)
    return zh + en + nums


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.corpus)
    files = data.get('files', [])
    questions = data.get('questions', [])
    if not files or not questions:
        print('EMPTY_INPUT: files 或 questions 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'files': len(files), 'questions': len(questions)},
                  open(os.path.join(outdir, 'retrieval_scope.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    issues = []
    # ---- 索引构建（确定性分块）----
    index_rows, chunks = [], {}
    by_hash, by_stem = {}, {}
    readable, unreadable = [], []
    for f in sorted(files, key=lambda x: str(x.get('path', ''))):
        p = str(f.get('path', ''))
        ver = str(f.get('version', ''))
        h = str(f.get('sha256', ''))
        if not ver:
            issues.append(f'version_missing:{p}')
        if f.get('readable'):
            readable.append(p)
            text = str(f.get('text', ''))
            cids = []
            for i in range(0, max(1, len(text)), CHUNK_SIZE):
                cid = f'{p}#c{i // CHUNK_SIZE:03d}'
                cids.append(cid)
                chunks[cid] = {'path': p, 'version': ver, 'sha256': h,
                               'text': text[i:i + CHUNK_SIZE],
                               'tokens': set(tokenize(text[i:i + CHUNK_SIZE]))}
            if not cids or not text.strip():
                issues.append(f'index_missing:{p}（readable 但无文本块）')
            index_rows.append([p, ver, h[:16], len(cids), 'readable'])
            by_hash.setdefault(h, []).append(p)
            by_stem.setdefault(base_stem(p), []).append((p, ver))
        else:
            unreadable.append(p)
            if not str(f.get('unreadable_reason', '')).strip():
                issues.append(f'unreadable_without_reason:{p}')
            index_rows.append([p, ver, h[:16], 0, 'unreadable'])
    # canonical：同哈希组取排序最早路径
    canonical = {}
    for h in sorted(by_hash):
        ps = sorted(by_hash[h])
        for p in ps:
            canonical[p] = ps[0]
    # 版本链末端（同基名按 version 排序最大）
    latest = {}
    for stem in sorted(by_stem):
        vs = sorted(by_stem[stem], key=lambda x: x[1])
        latest[stem] = vs[-1][0]
    # ---- 检索（确定性评分）----
    hit_rows, no_evidence = [], []
    for q in sorted(questions, key=lambda x: str(x.get('question_id', ''))):
        qid = str(q.get('question_id', ''))
        terms = [t.lower() for t in q.get('terms', [])]
        vctx = str(q.get('version_context', ''))
        if not terms:
            issues.append(f'question_terms_missing:{qid}')
            continue
        scored = []
        for cid in sorted(chunks):
            c = chunks[cid]
            matched = sorted(t for t in terms if any(t in tok or tok in t for tok in c['tokens']))
            if not matched:
                continue
            score = len(matched) / len(terms)
            scored.append((-score, c['path'], cid, matched))
        scored.sort()
        seen_canon, hits = set(), []
        for neg, p, cid, matched in scored:
            canon = canonical.get(p, p)
            # R2 重复副本只记 canonical
            if canon in seen_canon:
                continue
            # R3 版本语境
            if vctx:
                stem = base_stem(p)
                if vctx in ('最新', 'latest'):
                    if latest.get(stem) != p:
                        continue
                elif vctx != chunks[cid]['version']:
                    continue
            seen_canon.add(canon)
            hits.append((p, cid, -neg, matched))
        if not hits:
            no_evidence.append({'question_id': qid, 'reason': 'no_evidence_candidate',
                                'searched': f'{len(readable)} readable / {len(files)} total'})
        for p, cid, score, matched in hits:
            hit_rows.append([qid, p, chunks[cid]['version'], cid, f'{score:.4f}',
                             ','.join(matched)])
    # R5 范围声明
    scope = {'searched_files': len(files), 'readable_files': len(readable),
             'unreadable_files': len(unreadable), 'chunks': len(chunks),
             'questions': len(questions), 'no_evidence_questions': len(no_evidence),
             'duplicate_groups': sum(1 for h in by_hash if len(by_hash[h]) > 1),
             'blocking': len(issues), 'issues': issues,
             'status_hint': 'success' if not issues else 'partial'}
    with open(os.path.join(outdir, 'kb_index.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['path', 'version', 'sha256_16', 'chunks', 'readability'])
        w.writerows(index_rows)
    with open(os.path.join(outdir, 'retrieval_hits.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['question_id', 'path', 'version', 'chunk_id', 'score', 'matched_terms'])
        w.writerows(hit_rows)
    json.dump(scope, open(os.path.join(outdir, 'retrieval_scope.json'), 'w'),
              ensure_ascii=False, indent=2)
    json.dump(no_evidence, open(os.path.join(outdir, 'no_evidence.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'kb_index_retrieval: files={len(files)} readable={len(readable)} chunks={len(chunks)} '
          f'questions={len(questions)} hits={len(hit_rows)} no_evidence={len(no_evidence)} '
          f'blocking={len(issues)}')
    sys.exit(0 if not issues else 1)


if __name__ == '__main__':
    main()