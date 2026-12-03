#!/usr/bin/env python3
"""version_merge_repro.py — 跨版本批注归并 + 运行可复现性 diff

题面点名的最后两类失败：
  * 版本串味：同一文献的多个版本、重复下载的同一份文件把批注拆散
  * 过程不可复现：缺文件哈希与脚本版本，换机器结果不同，人工改动无 diff

两段能力：
  A 跨版本归并：把挂在 canonical 别名/旧版本上的批注，按**逐字锚点在新版中的实际命中**
    迁移或对齐到目标版本。三种裁定：
      carried   新版逐字仍在 -> 可迁移，记新旧页码映射
      moved     新版仍在但页码变了 -> 迁移并记页移
      lost      新版找不到该片段 -> **不迁移**，标 lost_in_target 待人工确认
    绝不因"同一文献"就把批注无条件搬到新版（那正是版本串味）。
  B 可复现性：对两次运行的产物做逐文件 sha256 + 逐行 diff，
    区分「内容变更」与「仅时间戳/顺序差异」，并核对脚本版本与输入哈希是否一致。

用法:
  python3 version_merge_repro.py merge --annotations annotations.json
        --sources /input --target-file papers/review_v2.pdf --out .
  python3 version_merge_repro.py repro --run-a runA --run-b runB --out .
        [--ignore-fields mtime,timestamp]

产物:
  merge: version_merge.csv / merge_stats.json
  repro: reproducibility.csv / repro_diff.csv / repro_stats.json
退出码: 0 通过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用（诚实降级）
"""
import argparse
import csv
import difflib
import hashlib
import json
import os
import re
import sys

SCRIPT_VERSION = '1.0.0'
WS = re.compile(r'\s+')


def norm_ws(s):
    return WS.sub(' ', s or '').strip()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def load_pages(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        try:
            from pypdf import PdfReader
            r = PdfReader(path)
            if r.is_encrypted:
                return [], 'encrypted'
            return [(p.extract_text() or '') for p in r.pages], 'pypdf'
        except ImportError:
            return [], 'no_pdf_lib'
        except Exception as e:
            return [], f'pdf_error:{type(e).__name__}'
    try:
        return [open(path, encoding='utf-8', errors='replace').read()], 'text_read'
    except OSError:
        return [], 'unreadable'


def find_in_pages(q, pages):
    """返回 (page, offset, mode)；mode: exact / whitespace / none。"""
    if not q:
        return None, None, 'none'
    for i, pt in enumerate(pages, 1):
        j = pt.find(q)
        if j >= 0:
            return i, j, 'exact'
    nq = norm_ws(q)
    for i, pt in enumerate(pages, 1):
        j = norm_ws(pt).find(nq)
        if j >= 0:
            return i, j, 'whitespace'
    return None, None, 'none'


def cmd_merge(a):
    try:
        annos = json.load(open(a.annotations, encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as e:
        print(f'ERROR annotations unreadable: {e}', file=sys.stderr)
        return 2
    target = os.path.join(a.sources, a.target_file)
    if not os.path.isfile(target):
        print(f'ERROR target file missing: {target}', file=sys.stderr)
        return 2
    tpages, tprov = load_pages(target)
    os.makedirs(a.out, exist_ok=True)

    if not tpages:
        # 目标版本无文本层：诚实降级，绝不猜迁移
        stats = {'script_version': SCRIPT_VERSION, 'mode': 'merge',
                 'status': 'cannot_verify', 'target_provenance': tprov,
                 'counts': {'annotations': len(annos), 'carried': 0, 'moved': 0,
                            'lost': 0, 'unverifiable': len(annos)},
                 'all_pass': False,
                 'problems': [f'目标版本 {a.target_file} 无可用文本层（{tprov}），'
                              f'跨版本迁移无法核验，全部标 unverifiable'],
                 'must_disclose': '交付时须标注 merge.status=cannot_verify，不得声称已归并'}
        with open(os.path.join(a.out, 'merge_stats.json'), 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
        print(f'merge: CANNOT VERIFY target={a.target_file} prov={tprov} '
              f'n={len(annos)} -> all unverifiable')
        return 3

    rows, problems = [], []
    n_carried = n_moved = n_lost = n_skip = 0
    for an in annos:
        aid = an.get('anno_id', '')
        src_file = an.get('file', '')
        q = an.get('quote', '')
        old_page = an.get('page')
        # 只处理需要迁移的批注：源文件不是目标文件
        if src_file == a.target_file:
            rows.append([aid, src_file, a.target_file, old_page, old_page,
                         'already_target', 'n/a', 'skip',
                         '批注已挂在目标版本，无需迁移'])
            n_skip += 1
            continue
        spath = os.path.join(a.sources, src_file)
        spages, sprov = load_pages(spath) if os.path.isfile(spath) else ([], 'file_missing')
        if not spages:
            rows.append([aid, src_file, a.target_file, old_page, '',
                         'source_unverifiable', sprov, 'flag',
                         '源版本无文本层，无法确认批注原始锚点，不做迁移'])
            problems.append(f'{aid}: 源版本不可核验（{sprov}）')
            continue
        # 先确认锚点在**源版本**成立，再谈迁移
        sp, so, smode = find_in_pages(q, spages)
        if smode == 'none':
            rows.append([aid, src_file, a.target_file, old_page, '',
                         'invalid_source_anchor', sprov, 'flag',
                         '锚点在源版本即不成立，先修锚点再谈跨版本迁移'])
            problems.append(f'{aid}: 源版本锚点不成立，不得迁移')
            continue
        tp, to, tmode = find_in_pages(q, tpages)
        if tmode == 'none':
            verdict, action = 'lost', 'do_not_merge'
            detail = '目标版本未找到该逐字片段：内容已改动或删除，不迁移，待人工确认'
            n_lost += 1
            problems.append(f'{aid}: 片段在目标版本缺失（lost_in_target），需人工确认')
            new_page = ''
        elif tp == sp:
            verdict, action = 'carried', 'merge'
            detail = f'目标版本第 {tp} 页逐字仍在（{tmode}），可迁移'
            n_carried += 1
            new_page = tp
        else:
            verdict, action = 'moved', 'merge_with_page_remap'
            detail = f'目标版本仍在但页码 {sp} -> {tp}，迁移并重映射页码'
            n_moved += 1
            new_page = tp
        rows.append([aid, src_file, a.target_file, sp, new_page,
                     verdict, tmode, action, detail])

    n = len(annos)
    checks = [
        ('annotations_counted', n, len(rows)),
        ('verdict_sum_eq_total', n, n_carried + n_moved + n_lost + n_skip
         + sum(1 for r in rows if r[5] in ('source_unverifiable', 'invalid_source_anchor'))),
        ('lost_not_merged', 0, sum(1 for r in rows if r[5] == 'lost' and r[7] == 'merge')),
    ]
    fails = [c for c in checks if c[1] != c[2]]
    stats = {
        'script_version': SCRIPT_VERSION, 'mode': 'merge',
        'target_file': a.target_file, 'target_provenance': tprov,
        'target_pages': len(tpages),
        'counts': {'annotations': n, 'carried': n_carried, 'moved': n_moved,
                   'lost_in_target': n_lost, 'already_target': n_skip},
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems,
        'problems': problems,
        'policy': '仅当逐字片段在目标版本真实命中才迁移；缺失一律不迁移并标 lost_in_target。'
                  '绝不因同一文献就无条件搬运批注（防版本串味）。',
        'limits': ['whitespace 命中表示排布差异，字面非完全一致，需人工确认边界',
                   '目标版本无文本层时全部标 unverifiable，退出码 3'],
    }
    with open(os.path.join(a.out, 'version_merge.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['anno_id', 'source_file', 'target_file', 'source_page',
                    'target_page', 'verdict', 'match_mode', 'action', 'detail'])
        w.writerows(rows)
    with open(os.path.join(a.out, 'merge_stats.json'), 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(f'merge: n={n} carried={n_carried} moved={n_moved} lost={n_lost} skip={n_skip}')
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems[:15]:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


VOLATILE = re.compile(r'"?(?:mtime|timestamp|ts|generated_at|run_at|elapsed)"?\s*[:=]', re.I)


def cmd_repro(a):
    if not os.path.isdir(a.run_a) or not os.path.isdir(a.run_b):
        print('ERROR run-a / run-b 必须是目录', file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)
    ignore = {x.strip() for x in (a.ignore_fields or '').split(',') if x.strip()}

    def listing(root):
        out = {}
        for d, dirs, fs in os.walk(root):
            dirs[:] = [x for x in dirs if x != '__pycache__']
            for fn in fs:
                if fn.endswith('.pyc') or fn == '.DS_Store':
                    continue
                p = os.path.join(d, fn)
                out[os.path.relpath(p, root)] = p
        return out

    A, B = listing(a.run_a), listing(a.run_b)
    names = sorted(set(A) | set(B))
    rows, diffs, problems = [], [], []
    n_same = n_diff = n_volatile = n_missing = 0
    for nm in names:
        if nm not in A or nm not in B:
            side = 'run_a' if nm in A else 'run_b'
            rows.append([nm, 'missing', '', '', f'仅存在于 {side}', 'added_or_removed'])
            diffs.append([nm, 'file_presence', f'only_in_{side}', '', ''])
            n_missing += 1
            problems.append(f'{nm}: 仅存在于 {side}，两次运行产物集合不一致')
            continue
        ha, hb = sha256_file(A[nm]), sha256_file(B[nm])
        if ha == hb:
            rows.append([nm, 'identical', ha[:16], hb[:16], '字节完全一致', 'same'])
            n_same += 1
            continue
        # 文本逐行 diff，区分实质变更与易变字段
        try:
            ta = open(A[nm], encoding='utf-8').read().splitlines()
            tb = open(B[nm], encoding='utf-8').read().splitlines()
        except (UnicodeDecodeError, OSError):
            rows.append([nm, 'binary_diff', ha[:16], hb[:16],
                         '二进制文件内容不同', 'changed'])
            n_diff += 1
            problems.append(f'{nm}: 二进制内容不同，需确认是否预期')
            continue
        changed = [ln for ln in difflib.unified_diff(ta, tb, lineterm='', n=0)
                   if ln.startswith(('+', '-')) and not ln.startswith(('+++', '---'))]
        # 易变判定：变更行要么含易变字段，要么只是 JSON/CSV 结构标点与空白
        # （新增一个键会让相邻行多一个逗号，那不是实质内容变更）。
        PUNCT_ONLY = re.compile(r'^[+\-]\s*[\[\]{},:\s"]*$')
        def is_nonsubstantive(ln):
            return bool(VOLATILE.search(ln)) or bool(PUNCT_ONLY.match(ln))
        has_volatile = any(VOLATILE.search(ln) for ln in changed)
        volatile_only = (bool(changed) and has_volatile
                         and all(is_nonsubstantive(ln) for ln in changed))
        if volatile_only:
            state, note = 'volatile_only', '仅时间戳/运行时刻字段差异，实质内容一致'
            n_volatile += 1
        else:
            state, note = 'changed', f'{len(changed)} 行实质差异'
            n_diff += 1
            problems.append(f'{nm}: {len(changed)} 行实质差异，换机器结果不一致')
        rows.append([nm, state, ha[:16], hb[:16], note, state])
        for ln in changed[:20]:
            diffs.append([nm, 'line', ln[:1].strip(), '', ln[1:][:200]])

    # 脚本版本与输入哈希一致性核对
    def meta_of(root):
        out = {}
        for d, _, fs in os.walk(root):
            for fn in fs:
                if fn.endswith('_stats.json') or fn == 'inventory_stats.json':
                    try:
                        j = json.load(open(os.path.join(d, fn), encoding='utf-8'))
                        if 'script_version' in j:
                            out[fn] = j['script_version']
                    except (OSError, json.JSONDecodeError):
                        pass
        return out

    ma, mb = meta_of(a.run_a), meta_of(a.run_b)
    ver_mismatch = [k for k in sorted(set(ma) | set(mb)) if ma.get(k) != mb.get(k)]
    for k in ver_mismatch:
        problems.append(f'脚本版本不一致：{k} run_a={ma.get(k)} run_b={mb.get(k)}')

    # 两侧都空 -> 什么都没比对，不得报 ALL PASS
    empty_compare = (len(names) == 0)
    if empty_compare:
        problems.append('两次运行目录均无可比产物：本次未做实质复现核对，'
                        '不得据此声称可复现')

    checks = [
        ('file_sets_equal', len(names), len(set(A) & set(B))),
        ('substantive_diff_zero', 0, n_diff),
        ('script_versions_equal', 0, len(ver_mismatch)),
        ('classified_sum_eq_total', len(names), n_same + n_diff + n_volatile + n_missing),
    ]
    fails = [c for c in checks if c[1] != c[2]]
    stats = {
        'script_version': SCRIPT_VERSION, 'mode': 'repro',
        'counts': {'files_compared': len(names), 'identical': n_same,
                   'volatile_only': n_volatile, 'substantive_changed': n_diff,
                   'presence_mismatch': n_missing},
        'script_versions': {'run_a': ma, 'run_b': mb},
        'ignore_fields': sorted(ignore),
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems and not empty_compare,
        'status_hint': 'empty_input' if empty_compare else (
            'reproducible' if not fails and not problems else 'not_reproducible'),
        'problems': problems,
        'policy': '可复现 = 产物集合一致 + 实质内容一致 + 脚本版本一致；'
                  '时间戳类字段差异单列 volatile_only，不算不可复现但如实登记。',
        'limits': ['二进制产物只比哈希，不做语义 diff',
                   'PDF 含生成时间戳，同源码两次构建哈希天然不同，应以页数+非空判可复现'],
    }
    with open(os.path.join(a.out, 'reproducibility.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['file', 'state', 'sha256_a_16', 'sha256_b_16', 'note', 'verdict'])
        w.writerows(rows)
    with open(os.path.join(a.out, 'repro_diff.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['file', 'diff_kind', 'sign', 'reserved', 'content'])
        w.writerows(diffs)
    with open(os.path.join(a.out, 'repro_stats.json'), 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(f'repro: files={len(names)} identical={n_same} volatile={n_volatile} '
          f'changed={n_diff} presence_mismatch={n_missing}')
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems[:15]:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('merge')
    m.add_argument('--annotations', required=True)
    m.add_argument('--sources', required=True)
    m.add_argument('--target-file', required=True)
    m.add_argument('--out', default='.')
    r = sub.add_parser('repro')
    r.add_argument('--run-a', required=True)
    r.add_argument('--run-b', required=True)
    r.add_argument('--out', default='.')
    r.add_argument('--ignore-fields', default='mtime,timestamp')
    a = ap.parse_args()
    return cmd_merge(a) if a.cmd == 'merge' else cmd_repro(a)


if __name__ == '__main__':
    sys.exit(main())