#!/usr/bin/env python3
r"""version_chain_audit.py — 版本链重建审计（按内容判断，不按文件名）

题面判据：「重复与版本关系是否按内容判断而不是按文件名判断」「明确谁替代了谁、
差异在哪里」「同名文件直接覆盖导致版本链断裂」。组织方修订：administrative
version notes 是管理性证据，不是出版社修订证据，不得据此声称科学修订。

输入 version_chain.json:
{
  "files": [{"path": "...", "sha256": "...", "size": 123, "mtime": "2023-05-01T10:00:00"}],
  "groups": [
    {"group_id": "g1", "kind": "duplicate | version_chain",
     "members": ["path1", "path2"],
     "chain": [{"from": "path_old", "to": "path_new",
                "basis": "content_hash_diff | mtime_order | admin_note",
                "note_quote": "<管理性注记原文，若 basis=admin_note>",
                "note_source": "<注记出处>",
                "diff_summary": "<差异在哪里：字节数/内容差异描述>",
                "diff_evidence": "byte_size | hash_only | text_diff"}],
     "keep": "path保留者", "keep_reason": "..."}
  ]
}

判据：
  V1 duplicate 组：成员 sha256 必须全等 ⇒ duplicate_hash_mismatch（内容不同不是重复）。
  V2 version_chain 组：成员 sha256 必须互不相同 ⇒ version_same_hash（内容相同不是版本）。
  V3 按内容不按文件名：成员基名去版本尾缀后相同但哈希不同⇒必须 version_chain 不得 duplicate；
     基名不同但哈希全等⇒必须 duplicate 不得 version_chain ⇒ filename_based_grouping。
  V4 链方向：from→to 的 mtime 必须递增（或 admin_note 明示替代关系）⇒ chain_direction_wrong；
     链必须连通无环（每个 to 至多一个后继，from 不得回到自身祖先）⇒ chain_cycle / chain_disconnected。
  V5 替代依据：basis=admin_note 必须 note_quote 逐字 + note_source 非空，
     且不得声称科学修订（forbidden: publisher revision/科学修订/内容改进已验证）⇒
     admin_note_overclaim；basis=content_hash_diff 必须 diff_summary 非空。
  V6 差异登记：每条链边 diff_evidence 必填；hash_only 时 diff_summary 不得声称具体内容差异
     （只有哈希不同不能断言改了什么）⇒ diff_overclaim。
  V7 keep 必须在 members 中；duplicate 组 keep_reason 必填；
     version_chain 组 keep 必须是链末端（最新）或显式说明保留旧版理由。
  V8 覆盖检测：同目录同基名不同哈希的文件若不在任何 group ⇒ ungrouped_name_collision
     （同名不同版本静默覆盖风险）。

产物: version_audit.csv / chain_edges.csv / version_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
确定性: 集合遍历一律 sorted()；组按 group_id、成员按 path 排序。
"""
import argparse
import csv
import json
import os
import re
import sys

VER_SUFFIX = re.compile(r'[\s._-]*(?:v|ver|version|rev|revision)[\s._-]*\d+(?:\.\d+)*$', re.I)
DUP_SUFFIX = re.compile(r'(?:[\s_-]*(?:\(\d+\)|copy|副本|-\s*副本|\[\d+\]))+$', re.I)
OVERCLAIM = re.compile(r'(publisher revision|出版社修订|科学修订|内容改进已验证|'
                       r'scientifically revised|peer-reviewed revision)', re.I)
# 否定/免责语境：注记明确声明「不是出版社修订/不声称科学修订」是合规诚实标注，不得误报
NEGATION = re.compile(r'(not\s+a\s+|not\s+|非|不是|不声称|不得声称|without\s+|no\s+)', re.I)
DIFF_CLAIM = re.compile(r'(修改了|改进了|新增了|删除了|修正了|changed section|revised text|'
                        r'added figure|方法改进|结论变化)', re.I)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def base_stem(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    stem = VER_SUFFIX.sub('', stem)
    stem = DUP_SUFFIX.sub('', stem)
    return stem.strip().lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--chain', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.chain)
    files = {f['path']: f for f in data.get('files', [])}
    groups = data.get('groups', [])
    if not files or not groups:
        print('EMPTY_INPUT: files 或 groups 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'files': len(files), 'groups': len(groups)},
                  open(os.path.join(outdir, 'version_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    rows, edge_rows, recovery = [], [], []
    blocking = 0
    grouped = set()
    for g in sorted(groups, key=lambda x: str(x.get('group_id', ''))):
        gid = str(g.get('group_id', ''))
        kind = str(g.get('kind', ''))
        members = sorted(g.get('members', []))
        issues = []
        grouped.update(members)
        unknown = [m for m in members if m not in files]
        if unknown:
            issues.append('member_unknown:' + ','.join(unknown))
        hashes = {files[m]['sha256'] for m in members if m in files}
        if kind == 'duplicate':
            if len(hashes) != 1:
                issues.append(f'duplicate_hash_mismatch:{len(hashes)}种哈希（内容不同不是重复）')
        elif kind == 'version_chain':
            if len(hashes) != len(members):
                issues.append('version_same_hash（内容相同不是版本差异）')
        else:
            issues.append(f'kind_invalid:{kind or "MISSING"}')
        # V3 按内容不按文件名
        stems = {base_stem(m) for m in members}
        if kind == 'duplicate' and len(stems) == 1 and len(hashes) > 1:
            issues.append('filename_based_grouping:同基名不同哈希应判版本链')
        if kind == 'version_chain' and len(hashes) == 1:
            issues.append('filename_based_grouping:同哈希应判重复下载')
        # V4/V5/V6 链边
        chain = g.get('chain', [])
        succ, pred = {}, {}
        for e in sorted(chain, key=lambda x: (str(x.get('from', '')), str(x.get('to', '')))):
            fr, to = str(e.get('from', '')), str(e.get('to', ''))
            basis = str(e.get('basis', ''))
            eissues = []
            if fr not in files or to not in files:
                eissues.append('edge_endpoint_unknown')
            else:
                mt_fr, mt_to = files[fr].get('mtime', ''), files[to].get('mtime', '')
                if basis in ('content_hash_diff', 'mtime_order') and mt_fr and mt_to and mt_fr >= mt_to:
                    eissues.append(f'chain_direction_wrong:{mt_fr}>={mt_to}')
                if files[fr]['sha256'] == files[to]['sha256']:
                    eissues.append('edge_same_hash（同内容不构成版本替代）')
            if basis not in ('content_hash_diff', 'mtime_order', 'admin_note'):
                eissues.append(f'basis_invalid:{basis or "MISSING"}')
            if basis == 'admin_note':
                if not str(e.get('note_quote', '')).strip() or not str(e.get('note_source', '')).strip():
                    eissues.append('admin_note_without_quote_or_source')
                claim_text = str(e.get('note_quote', '')) + ' ' + str(e.get('diff_summary', ''))
                overclaim_hit = False
                for m in OVERCLAIM.finditer(claim_text):
                    ctx = claim_text[max(0, m.start() - 24):m.start()]
                    if not NEGATION.search(ctx):
                        overclaim_hit = True
                        break
                if overclaim_hit:
                    eissues.append('admin_note_overclaim（管理性注记不得声称科学修订）')
            if basis == 'content_hash_diff' and not str(e.get('diff_summary', '')).strip():
                eissues.append('diff_summary_missing')
            de = str(e.get('diff_evidence', ''))
            if de not in ('byte_size', 'hash_only', 'text_diff'):
                eissues.append(f'diff_evidence_invalid:{de or "MISSING"}')
            elif de == 'hash_only' and DIFF_CLAIM.search(str(e.get('diff_summary', ''))):
                eissues.append('diff_overclaim（只有哈希不同不得断言具体改动）')
            if fr in succ:
                eissues.append(f'chain_branching:{fr}有多个后继')
            succ[fr] = to
            pred[to] = fr
            edge_rows.append([gid, fr, to, basis, de,
                              'FAIL' if eissues else 'PASS', '; '.join(eissues)])
            issues.extend(eissues)
        # 环检测
        for start in sorted(succ):
            seen, cur = set(), start
            while cur in succ:
                if cur in seen:
                    issues.append(f'chain_cycle:{start}')
                    break
                seen.add(cur)
                cur = succ[cur]
        # 连通性：version_chain 多边时所有成员应在链上
        if kind == 'version_chain' and chain:
            on_chain = set(succ) | set(pred)
            off = sorted(set(members) - on_chain)
            if off and len(members) > 1:
                issues.append('chain_disconnected:' + ','.join(off))
        # V7 keep
        keep = str(g.get('keep', ''))
        if keep and keep not in members:
            issues.append('keep_not_in_members')
        if kind == 'duplicate' and not str(g.get('keep_reason', '')).strip():
            issues.append('keep_reason_missing')
        if kind == 'version_chain' and keep and succ and keep in succ:
            if not str(g.get('keep_reason', '')).strip():
                issues.append('keep_old_version_without_reason（保留旧版须说明）')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([gid, kind, len(members), len(chain), verdict, '; '.join(issues)])
    # V8 同名不同哈希未分组
    by_key = {}
    for p in sorted(files):
        key = (os.path.dirname(p), base_stem(p), os.path.splitext(p)[1].lower())
        by_key.setdefault(key, []).append(p)
    for key in sorted(by_key):
        ps = by_key[key]
        if len(ps) > 1:
            hs = {files[p]['sha256'] for p in ps}
            if len(hs) > 1 and not all(p in grouped for p in ps):
                un = sorted(set(ps) - grouped)
                rows.append(['', 'ungrouped', len(ps), 0, 'FAIL',
                             'ungrouped_name_collision:' + ','.join(un)])
                blocking += 1
    with open(os.path.join(outdir, 'version_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['group_id', 'kind', 'members', 'edges', 'verdict', 'issues'])
        w.writerows(rows)
    with open(os.path.join(outdir, 'chain_edges.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['group_id', 'from', 'to', 'basis', 'diff_evidence', 'verdict', 'issues'])
        w.writerows(edge_rows)
    n_pass = sum(1 for r in rows if r[4] == 'PASS')
    summary = {'files': len(files), 'groups': len(groups), 'edges': len(edge_rows),
               'pass': n_pass, 'fail': len(rows) - n_pass, 'blocking': blocking,
               'status_hint': 'success' if blocking == 0 else 'partial'}
    json.dump(summary, open(os.path.join(outdir, 'version_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'version_chain_audit: files={len(files)} groups={len(groups)} '
          f'edges={len(edge_rows)} blocking={blocking}')
    sys.exit(0 if blocking == 0 else 1)


if __name__ == '__main__':
    main()