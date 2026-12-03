#!/usr/bin/env python3
r"""archive_handoff_audit.py — 长期归档与交接审计（可交接、可迁移、可复跑）

题面判据：「生成归档包与清单，校验完整性，标注保存期限、权限范围与来源」
「整个整理过程能否被他人按记录复跑并核对」「落库后的文件与源文件是否一一对应」。

输入 archive_manifest.json:
{
  "archive_path": "handoff.zip",          # 真实归档包（脚本会打开核验）
  "source_root": "<源目录>",               # 真实源目录（脚本会重哈希对照）
  "entries": [{"path": "rel/in/archive", "source_path": "rel/in/source",
               "sha256": "...", "size": 123,
               "retention": "permanent | 10y | 5y | project_end",
               "access": "public | team | restricted | confidential",
               "provenance": "<来源：仪器/项目/下载URL/合作者>",
               "metadata": {"title": "...", "authors": [...], "year": 2023,
                            "project_id": "...", "instrument": "..."},
               "metadata_source": "content | filename | manual | missing",
               "missing_reason": "<元数据缺失时必填>"}],
  "replay": {"steps": [{"cmd": "...", "expected_output": "..."}],
             "script_versions": {"...": "1.0.0"}, "env": "python3 stdlib"}
}

判据：
  A1 归档包真实存在且可打开（zipfile）；entries 与包内 namelist 一一对应
     （漏登记/幻影条目）⇒ archive_entry_mismatch。
  A2 完整性：包内每个文件重哈希 == entries.sha256 == 源文件重哈希（三方对照）
     ⇒ hash_mismatch_archive / hash_mismatch_source（损坏/篡改不得静默）。
  A3 六类要素覆盖：retention/access/provenance 必填且枚举合法；
     metadata_source=missing 必须 missing_reason 且不得凭空填值。
  A4 元数据有据：metadata_source=content 时 title/authors/year 须在源文件
     可读文本命中（文本类直接读；二进制类降级 filename 并注明）⇒ metadata_not_in_source。
  A5 复跑要素：replay.steps 非空、每步 cmd+expected_output、script_versions 非空
     ⇒ replay_incomplete（他人无法按记录复跑）。
  A6 特殊字符/深层路径：entries 路径含中文/空格/特殊字符时登记 recovery 提示
     跨平台兼容（不阻断）；路径深度>6 登记 recovery。
  A7 权限范围与保存期限冲突：access=confidential 但 retention=permanent 且
     无 declassify_plan ⇒ retention_access_conflict（recovery 登记待人工确认）。

产物: archive_audit.csv / integrity_verify.csv / handoff_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用 / 3 能力不可用（zip 不可读）
确定性: 集合遍历一律 sorted()；entries 按 path 排序。
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import zipfile

RETENTION = ('permanent', '10y', '5y', '3y', 'project_end')
ACCESS = ('public', 'team', 'restricted', 'confidential')
META_SRC = ('content', 'filename', 'manual', 'missing')
TEXT_EXT = {'.txt', '.md', '.csv', '.tsv', '.json', '.xml', '.html', '.tex', '.bib', '.log'}
BUF = 1 << 20


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(BUF), b''):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def norm(s):
    return re.sub(r'\s+', ' ', str(s)).strip().lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.manifest)
    entries = data.get('entries', [])
    apath = str(data.get('archive_path', ''))
    sroot = str(data.get('source_root', ''))
    if not entries:
        print('EMPTY_INPUT: entries 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'entries': 0},
                  open(os.path.join(outdir, 'handoff_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    if not apath or not os.path.isfile(apath):
        print(f'INPUT_UNUSABLE archive_path: {apath} 不存在')
        sys.exit(2)
    try:
        zf = zipfile.ZipFile(apath)
        names = set(zf.namelist())
    except (zipfile.BadZipFile, OSError) as e:
        print(f'CAPABILITY_UNAVAILABLE zip 不可读: {e}')
        sys.exit(3)
    rows, integ_rows, recovery = [], [], []
    blocking = 0
    declared = {e['path'] for e in entries}
    for extra in sorted(names - declared):
        rows.append([extra, '', 'FAIL', 'archive_entry_mismatch:包内未登记'])
        blocking += 1
    for e in sorted(entries, key=lambda x: str(x.get('path', ''))):
        p = str(e.get('path', ''))
        sp = str(e.get('source_path', ''))
        issues = []
        # A1 对应
        if p not in names:
            issues.append('archive_entry_mismatch:幻影条目（包内无此文件）')
            integ_rows.append([p, 'MISSING', '', '', 'FAIL'])
        else:
            # A2 三方哈希
            ab = zf.read(p)
            ah = sha256_bytes(ab)
            rep = str(e.get('sha256', ''))
            sh = ''
            src_full = os.path.join(sroot, sp) if sroot and sp else ''
            if src_full and os.path.isfile(src_full):
                sh = sha256_of(src_full)
            ok_a = (ah == rep)
            ok_s = (sh == rep) if sh else None
            if not ok_a:
                issues.append('hash_mismatch_archive（包内文件与清单哈希不符）')
            if ok_s is False:
                issues.append('hash_mismatch_source（源文件与清单哈希不符）')
            if ok_s is None:
                issues.append('source_unverifiable（源文件缺失，无法三方对照）')
            integ_rows.append([p, ah[:16], rep[:16], (sh or 'NONE')[:16],
                               'PASS' if (ok_a and ok_s is not False) else 'FAIL'])
            # A4 元数据有据（文本类）
            msrc = str(e.get('metadata_source', ''))
            meta = e.get('metadata', {}) or {}
            if msrc == 'content' and os.path.splitext(p)[1].lower() in TEXT_EXT:
                try:
                    txt = norm(ab.decode('utf-8', errors='replace'))
                except Exception:
                    txt = ''
                title = norm(meta.get('title', ''))
                if title and title not in txt:
                    issues.append('metadata_not_in_source:title')
                for au in (meta.get('authors') or []):
                    if norm(au) not in txt:
                        issues.append(f'metadata_not_in_source:author:{au}')
                yr = meta.get('year')
                if yr is not None and str(yr) not in txt:
                    issues.append(f'metadata_not_in_source:year:{yr}')
        # A3 六类要素
        if str(e.get('retention', '')) not in RETENTION:
            issues.append(f'retention_invalid:{e.get("retention") or "MISSING"}')
        if str(e.get('access', '')) not in ACCESS:
            issues.append(f'access_invalid:{e.get("access") or "MISSING"}')
        if not str(e.get('provenance', '')).strip():
            issues.append('provenance_missing')
        msrc = str(e.get('metadata_source', ''))
        if msrc not in META_SRC:
            issues.append(f'metadata_source_invalid:{msrc or "MISSING"}')
        elif msrc == 'missing':
            if not str(e.get('missing_reason', '')).strip():
                issues.append('missing_without_reason')
            meta = e.get('metadata', {}) or {}
            for k in ('title', 'authors', 'year', 'project_id', 'instrument'):
                v = meta.get(k)
                if v not in (None, '', []):
                    issues.append(f'missing_field_filled:{k}')
        # A6 特殊字符/深层
        if re.search(r'[\u4e00-\u9fff\s()（）&%#]', p):
            recovery.append(f'{p}: 含中文/空格/特殊字符，跨平台迁移须验证编码兼容')
        if p.count('/') > 6:
            recovery.append(f'{p}: 路径深度>6，部分工具链可能截断')
        # A7 冲突
        if e.get('access') == 'confidential' and e.get('retention') == 'permanent' \
                and not str(e.get('declassify_plan', '')).strip():
            recovery.append(f'{p}: confidential+permanent 须人工确认解密计划')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([p, msrc, verdict, '; '.join(issues)])
    zf.close()
    # A5 复跑要素
    replay = data.get('replay', {}) or {}
    steps = replay.get('steps', [])
    rissues = []
    if not steps:
        rissues.append('replay_steps_missing')
    for i, s in enumerate(steps, 1):
        if not str(s.get('cmd', '')).strip() or not str(s.get('expected_output', '')).strip():
            rissues.append(f'replay_step{i}_incomplete')
    if not replay.get('script_versions'):
        rissues.append('script_versions_missing')
    if rissues:
        rows.append(['REPLAY', '', 'FAIL', '; '.join(rissues)])
        blocking += len(rissues)
    else:
        rows.append(['REPLAY', '', 'PASS', ''])
    with open(os.path.join(outdir, 'archive_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['path', 'metadata_source', 'verdict', 'issues'])
        w.writerows(rows)
    with open(os.path.join(outdir, 'integrity_verify.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['path', 'archive_sha16', 'declared_sha16', 'source_sha16', 'result'])
        w.writerows(integ_rows)
    n_pass = sum(1 for r in rows if r[2] == 'PASS')
    summary = {'entries': len(entries), 'archive_files': len(names),
               'pass': n_pass, 'fail': len(rows) - n_pass,
               'blocking': blocking, 'recovery': len(recovery),
               'status_hint': 'success' if blocking == 0 else 'partial'}
    json.dump(summary, open(os.path.join(outdir, 'handoff_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    json.dump(recovery, open(os.path.join(outdir, 'handoff_recovery.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'archive_handoff_audit: entries={len(entries)} archive_files={len(names)} '
          f'blocking={blocking} recovery={len(recovery)}')
    sys.exit(0 if blocking == 0 else 1)


if __name__ == '__main__':
    main()