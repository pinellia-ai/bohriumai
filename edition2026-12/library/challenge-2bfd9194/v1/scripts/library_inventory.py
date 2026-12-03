#!/usr/bin/env python3
"""library_inventory.py — 文件库清点 / 别名归并 / 版本血缘 / 恢复可行性

本题主路审计器。针对组织方实际输入（真实文件库 + 别名 + 管理性版本注记 +
元数据 + 恢复/索引操作），拦截题面点名的两类失败：
  - 版本串味：同一文献的多个版本、重复下载的同一份文件把记录拆散
  - 过程不可复现：缺文件哈希与脚本版本，换机器结果不同，人工改动无 diff

关键纪律（本题组织方明确约束）：
  * 版本注记是 **administrative（管理性）** 证据，不是出版社修订证据。
    脚本只登记注记原文与其出处，绝不据此声称内容层面的科学修订。
  * 别名/软链接指向同一实体时归并为一条 canonical 记录，别名保留可追溯；
    但**内容哈希不同**一律不得归并（那是版本差异，不是重复下载）。
  * 权限不足 / 损坏 / 加密文件如实登记为不可读，绝不猜测内容。

用法:
  python3 library_inventory.py --root /input --out . [--aliases aliases.json]
                               [--versions version_notes.json]

输入（可选，缺省则从文件库自身推断）:
  aliases.json        [{"alias": "path/or/name", "canonical": "path", "basis": "..."}]
  version_notes.json  [{"path": "...", "note": "原文注记", "source": "注记出处",
                        "date": "YYYY-MM-DD", "kind": "administrative"}]

产物:
  inventory.csv       每个真实文件一行（哈希/字节/权限/可读性/类型/元数据）
  aliases.csv         别名 -> canonical 映射与归并依据
  version_lineage.csv 版本链（同 canonical 分组、注记原文、时间序）
  recovery_plan.csv   跳过/失败/冲突/无权限的处置与恢复方式
  inventory_stats.json 计数与断言，供 reconcile 与 result.json 引用

退出码: 0 全部通过 / 1 存在阻断问题 / 2 输入不可用
"""
import argparse
import csv
import hashlib
import json
import os
import re
import stat
import sys
import zipfile
from xml.etree import ElementTree as ET

SCRIPT_VERSION = '1.0.0'
BUF = 1 << 20

TEXT_EXT = {'.txt', '.md', '.csv', '.tsv', '.json', '.yaml', '.yml', '.xml',
            '.html', '.htm', '.tex', '.bib', '.ris', '.enw', '.log'}
DOC_EXT = {'.pdf', '.docx', '.doc', '.pptx', '.xlsx', '.epub'}
IMG_EXT = {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.webp'}

# 管理性版本注记里常见的版本标记（只用于**排序线索**，不当科学结论）
VER_PAT = re.compile(r'\b(?:v|ver|version|rev|revision)[\s._-]*(\d+(?:\.\d+)*)\b', re.I)
DATE_PAT = re.compile(r'\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b')
DUP_SUFFIX = re.compile(r'(?:[\s_-]*(?:\(\d+\)|copy|副本|-\s*副本|\[\d+\]))+$', re.I)
# 版本尾缀：用于把同一文献的不同版本归入**候选组**（不是归并结论）
VER_SUFFIX = re.compile(r'[\s._-]*(?:v|ver|version|rev|revision)[\s._-]*\d+(?:\.\d+)*$', re.I)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(BUF)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sniff_kind(path, ext):
    """按真实字节头判类型，不信扩展名（题面：不依据错误标签补造）。"""
    try:
        with open(path, 'rb') as f:
            head = f.read(8)
    except OSError:
        return 'unreadable', ''
    if head.startswith(b'%PDF-'):
        ver = head[5:8].decode('ascii', 'replace')
        return 'pdf', f'PDF-{ver}'
    if head.startswith(b'PK\x03\x04'):
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
            if 'word/document.xml' in names:
                return 'docx', 'OOXML word'
            if 'xl/workbook.xml' in names:
                return 'xlsx', 'OOXML excel'
            if 'ppt/presentation.xml' in names:
                return 'pptx', 'OOXML ppt'
            if 'mimetype' in names:
                return 'epub', 'OOXML epub'
            return 'zip', 'zip container'
        except zipfile.BadZipFile:
            return 'corrupt_zip', 'PK header but bad zip'
    if head.startswith(b'\xd0\xcf\x11\xe0'):
        return 'ole_legacy', 'OLE2 (doc/xls/ppt legacy)'
    if ext in IMG_EXT:
        return 'image', 'image bytes'
    if ext in TEXT_EXT:
        return 'text', ext.lstrip('.')
    try:
        with open(path, 'rb') as f:
            chunk = f.read(4096)
        chunk.decode('utf-8')
        return 'text', 'utf8-sniffed'
    except (OSError, UnicodeDecodeError):
        return 'binary', 'unknown binary'


def pdf_meta(path):
    """纯 pypdf + 正则兜底读 PDF 元数据与页数；不抽正文（正文归 annotation_anchor）。"""
    facts = {'pages': None, 'encrypted': None, 'title': '', 'producer': '',
             'provenance': ''}
    try:
        from pypdf import PdfReader
        r = PdfReader(path)
        facts['encrypted'] = bool(r.is_encrypted)
        if not r.is_encrypted:
            facts['pages'] = len(r.pages)
            md = r.metadata or {}
            facts['title'] = str(md.get('/Title') or '')[:300]
            facts['producer'] = str(md.get('/Producer') or '')[:200]
        facts['provenance'] = 'pypdf'
        return facts
    except ImportError:
        pass
    except Exception as e:
        facts['provenance'] = f'pypdf_error:{type(e).__name__}'
    # 兜底：字节级粗读，明确标注精度受限
    try:
        raw = open(path, 'rb').read()
    except OSError:
        facts['provenance'] = 'unreadable'
        return facts
    facts['encrypted'] = b'/Encrypt' in raw
    cnt = re.findall(rb'/Type\s*/Pages[^>]*?/Count\s+(\d+)', raw, re.S)
    if not cnt:
        cnt = re.findall(rb'/Count\s+(\d+)[^>]*?/Type\s*/Pages', raw, re.S)
    if cnt:
        facts['pages'] = max(int(x) for x in cnt)
        facts['provenance'] = 'byte_scan_approx'
    else:
        facts['provenance'] = 'byte_scan_no_count'
    return facts


def docx_meta(path):
    facts = {'paragraphs': None, 'title': '', 'provenance': ''}
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read('word/document.xml')
            names = z.namelist()
        root = ET.fromstring(xml)
        W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        facts['paragraphs'] = sum(1 for _ in root.iter(f'{W}p'))
        if 'docProps/core.xml' in names:
            with zipfile.ZipFile(path) as z:
                core = ET.fromstring(z.read('docProps/core.xml'))
            for el in core:
                if el.tag.endswith('}title') and el.text:
                    facts['title'] = el.text[:300]
        facts['provenance'] = 'stdlib_ooxml'
    except Exception as e:
        facts['provenance'] = f'ooxml_error:{type(e).__name__}'
    return facts


def text_meta(path):
    facts = {'lines': None, 'chars': None, 'title': '', 'provenance': ''}
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            txt = f.read()
        facts['lines'] = txt.count('\n') + (0 if txt.endswith('\n') or not txt else 1)
        facts['chars'] = len(txt)
        m = re.search(r'^#\s+(.+)$', txt, re.M) or re.search(r'<title>(.*?)</title>', txt, re.S | re.I)
        if m:
            facts['title'] = m.group(1).strip()[:300]
        facts['provenance'] = 'utf8_read'
    except OSError:
        facts['provenance'] = 'unreadable'
    return facts


def walk_files(root):
    out = []
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs
                         if d not in {'__pycache__', '.git', '.ipynb_checkpoints'})
        for fn in sorted(files):
            if fn == '.DS_Store':
                continue
            out.append(os.path.join(dirpath, fn))
    return out


def norm_stem(name):
    """去掉重复下载后缀，得到用于**候选**分组的规范化名（不是归并结论）。"""
    base = os.path.splitext(os.path.basename(name))[0]
    base = DUP_SUFFIX.sub('', base)
    base = re.sub(r'[\s_]+', ' ', base).strip().lower()
    return base


def family_stem(name):
    """再去掉版本尾缀，得到文献族名。仅用于**发现版本差异候选**，
    绝不据此归并——同族不同哈希必须保留为独立版本。"""
    return VER_SUFFIX.sub('', norm_stem(name)).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True)
    ap.add_argument('--out', default='.')
    ap.add_argument('--aliases', default=None)
    ap.add_argument('--versions', default=None)
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    if not os.path.isdir(root):
        print(f'ERROR root not a directory: {root}', file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)

    problems, recovery = [], []
    paths = walk_files(root)

    # ---------- 1. 真实清点 ----------
    rows, by_hash, records = [], {}, {}
    for p in paths:
        rel = os.path.relpath(p, root)
        ext = os.path.splitext(p)[1].lower()
        st = None
        readable = True
        try:
            st = os.stat(p)
            with open(p, 'rb') as f:
                f.read(1)
        except PermissionError:
            readable = False
            recovery.append([rel, 'permission_denied', 'skip',
                             '文件不可读：登记路径与权限位，不猜测内容',
                             '需授权后重跑；本次不纳入元数据统计'])
        except OSError as e:
            readable = False
            recovery.append([rel, f'io_error:{type(e).__name__}', 'skip',
                             '读取失败：如实登记错误类型', '需修复文件后重跑'])

        is_link = os.path.islink(p)
        link_target = os.readlink(p) if is_link else ''
        mode = stat.filemode(st.st_mode) if st else 'n/a'
        size = st.st_size if st else 0
        digest = sha256_of(p) if readable else ''
        kind, kind_note = sniff_kind(p, ext) if readable else ('unreadable', '')

        meta = {}
        if readable:
            if kind == 'pdf':
                meta = pdf_meta(p)
                if meta.get('encrypted'):
                    recovery.append([rel, 'encrypted_pdf', 'partial',
                                     '加密 PDF：登记加密事实，不尝试破解',
                                     '需口令；元数据与页数标 unavailable'])
            elif kind == 'docx':
                meta = docx_meta(p)
            elif kind == 'text':
                meta = text_meta(p)
            elif kind in ('corrupt_zip',):
                recovery.append([rel, 'corrupt_container', 'skip',
                                 '容器损坏：PK 头存在但 zip 结构无效',
                                 '需重新获取文件'])

        rec = {
            'path': rel, 'ext': ext, 'bytes': size, 'sha256': digest,
            'mode': mode, 'readable': readable, 'is_symlink': is_link,
            'link_target': link_target, 'kind': kind, 'kind_note': kind_note,
            'mtime': int(st.st_mtime) if st else 0,
            'meta': meta, 'norm_stem': norm_stem(rel),
            'family_stem': family_stem(rel),
        }
        records[rel] = rec
        if digest:
            by_hash.setdefault(digest, []).append(rel)
        rows.append([rel, ext, size, digest[:16], mode,
                     'yes' if readable else 'no',
                     'yes' if is_link else 'no', link_target,
                     kind, meta.get('pages', meta.get('paragraphs', meta.get('lines', ''))),
                     meta.get('provenance', ''), (meta.get('title') or '')[:120]])

    # ---------- 2. 别名归并（哈希优先，名字只作候选） ----------
    alias_rows = []
    canon_of = {}
    # 2a. 完全同哈希 = 重复下载/硬副本，安全归并
    for digest, group in sorted(by_hash.items()):
        if len(group) < 2:
            for g in group:
                canon_of[g] = g
            continue
        # canonical 选取优先级：真实文件 > 软链接；无重复下载后缀 > 有；
        # 再按路径短、字典序，保证确定性。绝不让主记录指向一个别名链接。
        def canon_key(x):
            r = records[x]
            dup = bool(DUP_SUFFIX.search(os.path.splitext(os.path.basename(x))[0]))
            return (1 if r['is_symlink'] else 0, 1 if dup else 0, len(x), x)
        canon = sorted(group, key=canon_key)[0]
        for g in group:
            canon_of[g] = canon
            if g != canon:
                alias_rows.append([g, canon, 'identical_sha256',
                                   f'sha256={digest[:16]} 完全一致，判为同一实体的重复副本',
                                   'merge'])
    # 2b. 符号链接指向库内文件
    for rel, rec in records.items():
        if rec['is_symlink'] and rec['link_target']:
            tgt = os.path.normpath(os.path.join(os.path.dirname(rel), rec['link_target']))
            if tgt in records:
                newc = canon_of.get(tgt, tgt)
                if newc != rel:
                    canon_of[rel] = newc
                    alias_rows.append([rel, newc, 'symlink_resolved',
                                       f'符号链接解析到库内 {tgt}', 'merge'])
            else:
                # 悬空别名是可预期异常：登记处置即合规，不作阻断
                recovery.append([rel, 'dangling_alias', 'flag',
                                 '别名指向库外/不存在目标，保留登记不强行归并',
                                 '需确认目标位置后重跑；本次不参与归并计数'])
    # 2c. 显式别名表
    if a.aliases and os.path.isfile(a.aliases):
        try:
            for it in json.load(open(a.aliases, encoding='utf-8')):
                al, cn = it.get('alias', ''), it.get('canonical', '')
                basis = it.get('basis', '')
                if al not in records or cn not in records:
                    problems.append(f'别名表引用不存在的文件：{al} / {cn}')
                    continue
                ha, hc = records[al]['sha256'], records[cn]['sha256']
                if ha and hc and ha != hc:
                    # 关键：内容不同不得当重复下载归并
                    alias_rows.append([al, cn, 'declared_but_content_differs',
                                       f'声明别名但 sha256 不同（{ha[:8]} vs {hc[:8]}）',
                                       'keep_separate_version'])
                    problems.append(f'别名声明与内容冲突：{al} 与 {cn} 哈希不同，'
                                    f'不得归并为重复副本，应按版本关系处理')
                else:
                    newc = canon_of.get(cn, cn)
                    if newc != al:
                        canon_of[al] = newc
                        alias_rows.append([al, newc, 'declared_alias',
                                           basis or '外部别名表声明且内容一致', 'merge'])
        except (json.JSONDecodeError, OSError) as e:
            problems.append(f'别名表不可解析：{type(e).__name__}')
    for rel in records:
        canon_of.setdefault(rel, rel)

    # 2d. 同文献族不同哈希 = 版本差异候选，显式登记（绝不静默归并）
    stem_groups = {}
    for rel, rec in records.items():
        stem_groups.setdefault(rec['family_stem'], set()).add(canon_of[rel])
    version_candidates = {k: sorted(v) for k, v in stem_groups.items() if len(v) > 1}
    for fam, members in sorted(version_candidates.items()):
        hashes = {records[m]['sha256'][:8] for m in members if records[m]['sha256']}
        recovery.append([fam, 'version_divergence', 'keep_separate',
                         f'同文献族 {len(members)} 个不同内容版本（哈希 {",".join(sorted(hashes))}）',
                         '保留为独立版本并按管理性注记排先后；批注不得跨版本混挂'])

    # ---------- 3. 版本血缘（管理性注记，不作科学修订结论） ----------
    notes = []
    if a.versions and os.path.isfile(a.versions):
        try:
            notes = json.load(open(a.versions, encoding='utf-8'))
        except (json.JSONDecodeError, OSError) as e:
            problems.append(f'版本注记表不可解析：{type(e).__name__}')
    note_by_path = {}
    for n in notes:
        p = n.get('path', '')
        if p not in records:
            problems.append(f'版本注记引用不存在的文件：{p}')
            continue
        kind = (n.get('kind') or 'administrative').lower()
        if kind != 'administrative':
            problems.append(f'版本注记类型越界：{p} kind={kind}；'
                            f'本题只授权管理性注记，不得当出版社修订证据')
        note_by_path.setdefault(canon_of[p], []).append(n)

    lineage_rows = []
    all_canon = sorted(set(canon_of.values()))
    for c in all_canon:
        members = sorted(r for r in records if canon_of[r] == c)
        ns = note_by_path.get(c, [])
        # 时间序：注记日期优先，其次 mtime；无日期则标 unknown 不猜
        def sort_key(n):
            d = n.get('date') or ''
            m = DATE_PAT.search(d) or DATE_PAT.search(n.get('note', ''))
            return (m.group(0) if m else '9999-99-99', n.get('note', ''))
        ns_sorted = sorted(ns, key=sort_key)
        if not ns_sorted:
            vm = VER_PAT.search(c)
            lineage_rows.append([c, len(members), 0, '', '',
                                 vm.group(1) if vm else '',
                                 'no_note', 'mtime_only',
                                 '无管理性注记：版本先后不可判定，标 unknown'])
        for i, n in enumerate(ns_sorted, 1):
            vm = VER_PAT.search(n.get('note', '')) or VER_PAT.search(c)
            dated = bool(DATE_PAT.search(n.get('date') or '') or
                         DATE_PAT.search(n.get('note', '')))
            lineage_rows.append([
                c, len(members), len(ns_sorted), i,
                (n.get('note') or '').replace('\n', ' ')[:300],
                vm.group(1) if vm else '',
                n.get('source', ''), 'dated' if dated else 'undated',
                '管理性注记原文登记；不构成内容层面科学修订的证据'])

    # ---------- 4. 断言 ----------
    n_files = len(records)
    n_readable = sum(1 for r in records.values() if r['readable'])
    n_canon = len(all_canon)
    # 归并文件数按**文件**去重计（同一文件可能被同哈希/软链/别名表多次命中）
    merged_files = sorted(r for r in records if canon_of[r] != r)
    n_alias_merged = len(merged_files)
    n_alias_rows = len(alias_rows)
    n_dup_groups = sum(1 for g in by_hash.values() if len(g) > 1)
    checks = [
        ('files_walked_eq_records', len(paths), n_files),
        ('canonical_plus_merged_eq_files', n_canon + n_alias_merged, n_files),
        ('merged_files_unique', n_alias_merged, len(set(merged_files))),
        ('canon_is_self_mapped', n_canon,
         sum(1 for c in all_canon if canon_of.get(c) == c)),
        ('canon_not_symlink_when_real_exists', 0,
         sum(1 for c in all_canon if records[c]['is_symlink']
             and any(not records[m]['is_symlink']
                     for m in records if canon_of[m] == c))),
        ('no_self_alias_row', 0, sum(1 for r in alias_rows if r[0] == r[1])),
        ('readable_le_total', 1 if n_readable <= n_files else 0, 1),
        ('every_readable_has_sha256', n_readable,
         sum(1 for r in records.values() if r['readable'] and r['sha256'])),
        ('alias_targets_exist', len(alias_rows),
         sum(1 for r in alias_rows if r[1] in records)),
        ('version_conflicts_zero', 0,
         sum(1 for r in alias_rows if r[4] == 'keep_separate_version')),
    ]
    fails = [c for c in checks if c[1] != c[2]]

    # 空库诚实降级：什么都没清点却报 ALL PASS 是虚假成功
    empty_library = (n_files == 0)
    status_hint = 'empty_input' if empty_library else ('partial' if recovery else 'success')
    if empty_library:
        recovery.append(['(root)', 'empty_library', 'flag',
                         '输入目录无任何文件：本次未产出实质清点结果',
                         '确认材料挂载路径后重跑；不得据此声称任务完成'])

    stats = {
        'script_version': SCRIPT_VERSION,
        'root': root,
        'status_hint': status_hint,
        'counts': {
            'files': n_files, 'readable': n_readable,
            'unreadable': n_files - n_readable,
            'canonical_entities': n_canon,
            'alias_merged_files': n_alias_merged,
            'alias_mapping_rows': n_alias_rows,
            'duplicate_hash_groups': n_dup_groups,
            'version_candidate_groups': len(version_candidates),
            'version_notes': len(notes),
            'symlinks': sum(1 for r in records.values() if r['is_symlink']),
            'recovery_entries': len(recovery),
        },
        'by_kind': {},
        'version_candidates': version_candidates,
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems and not empty_library,
        'problems': problems,
        'reproducibility': {
            'hash_algorithm': 'sha256',
            'script_version': SCRIPT_VERSION,
            'ordering': 'os.walk sorted; canonical=min(len(path),path)',
            'note': '同输入同脚本版本应得同哈希与同归并结果；'
                    'mtime 随复制而变，故版本先后以注记日期为准，不以 mtime 定论',
        },
        'limits': [
            '版本注记为管理性证据，不构成内容层面科学修订的结论',
            '无注记且无日期的文件之间版本先后标 unknown，不猜测',
            'byte_scan_approx 口径的 PDF 页数为粗读，精度受限',
        ],
    }
    for r in records.values():
        stats['by_kind'][r['kind']] = stats['by_kind'].get(r['kind'], 0) + 1

    def dump(name, header, data):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(data)

    dump('inventory.csv',
         ['path', 'ext', 'bytes', 'sha256_16', 'mode', 'readable', 'is_symlink',
          'link_target', 'kind', 'pages_or_paras_or_lines', 'meta_provenance', 'title'],
         rows)
    dump('aliases.csv', ['alias_path', 'canonical_path', 'basis_kind', 'basis_detail', 'action'],
         alias_rows)
    dump('version_lineage.csv',
         ['canonical_path', 'member_count', 'note_count', 'note_order', 'note_verbatim',
          'version_marker', 'note_source', 'date_status', 'evidence_scope'],
         lineage_rows)
    dump('recovery_plan.csv', ['path', 'issue', 'action', 'handling', 'recovery'], recovery)
    with open(os.path.join(a.out, 'inventory_stats.json'), 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print(f"inventory: files={n_files} readable={n_readable} canonical={n_canon} "
          f"alias_merged={n_alias_merged} dup_groups={n_dup_groups} "
          f"version_candidates={len(version_candidates)} notes={len(notes)}")
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())