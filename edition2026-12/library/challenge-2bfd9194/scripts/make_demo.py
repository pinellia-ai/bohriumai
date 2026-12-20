#!/usr/bin/env python3
"""make_demo.py — 科研资料库与文件管理（challenge-2bfd9194）演示数据生成器
仅本地实测，非正式案例答案。random.seed(42) 固定；mtime/zip 时间戳全部固定，跨哈希种子可复现。

生成：9 文档真实库（含别名软链、重复下载副本、v1/v2 版本链、管理性版本注记、
中文名/深层路径/无权限文件）、归档包 handoff.zip（固定时间戳）、
version_chain.json / archive_manifest.json / ops.json / ops_rerun.json / sandbox 源文件、
坏例 3 组 + 空输入。
"""
import hashlib
import json
import os
import random
import shutil
import zipfile

random.seed(42)
BASE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(BASE, 'demo')
if os.path.exists(DEMO):
    shutil.rmtree(DEMO)  # 仅重建本脚本自建的演示目录
LIB = os.path.join(DEMO, 'library')
SBX = os.path.join(DEMO, 'sandbox_run')
os.makedirs(LIB)
os.makedirs(SBX)

FIXED_MTIME = 1682906400  # 2023-05-01T02:00:00Z 固定基准


def sha(b):
    return hashlib.sha256(b).hexdigest()


def put(rel, content, mtime_offset=0, mode=0o644):
    p = os.path.join(LIB, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(content, str):
        content = content.encode('utf-8')
    with open(p, 'wb') as f:
        f.write(content)
    os.chmod(p, mode)
    os.utime(p, (FIXED_MTIME + mtime_offset, FIXED_MTIME + mtime_offset))
    return p, sha(content), len(content)


# ---- 9 文档真实库 ----
# d1 期刊论文 v1（文本型 PDF 替代：真实 PDF 头 + 文本层）
PDF_V1 = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
          b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
          b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\n"
          b"trailer<</Root 1 0 R>>\n%%EOF\n"
          b"Title: Sodium layered oxide cathodes for grid storage\n"
          b"Authors: Wang Fang; Liu Qiang\nYear: 2022\nDOI: 10.5555/demo.2022.007\n")
PDF_V2 = PDF_V1.replace(b"Year: 2022", b"Year: 2023").replace(
    b"grid storage", b"grid-scale storage (revised administrative copy)")
files = {}
files['papers/na_layered_oxide_v1.pdf'] = put('papers/na_layered_oxide_v1.pdf', PDF_V1, 0)
files['papers/na_layered_oxide_v2.pdf'] = put('papers/na_layered_oxide_v2.pdf', PDF_V2, 86400)
# d3 预印本（md）
PRE = ("# Preprint: Binder-free electrodes\nAuthors: Chen Yu\nYear: 2023\n"
       "arXiv:2305.00001v1\nWe report binder-free electrodes with 92% retention.\n")
files['preprints/binder_free.md'] = put('preprints/binder_free.md', PRE, 172800)
# d4 会议摘要（txt）
ABS = ("Conference abstract: Solid electrolyte interphase\nAuthors: Zhao Lei\n"
       "Year: 2021\nPresented at DemoConf 2021.\n")
files['meetings/sei_abstract.txt'] = put('meetings/sei_abstract.txt', ABS, 259200)
# d5 学位论文（docx 真实 zip 固定时间戳）
def make_docx(title, author, year):
    import io
    buf = io.BytesIO()
    fixed = (1980, 1, 1, 0, 0, 0)
    doc_xml = (f'<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
               f'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>{title}</w:t></w:r></w:p>'
               f'<w:p><w:r><w:t>Author: {author} Year: {year}</w:t></w:r></w:p></w:body></w:document>')
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, content in (('[Content_Types].xml',
                               '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'),
                              ('word/document.xml', doc_xml)):
            zi = zipfile.ZipInfo(name, date_time=fixed)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            z.writestr(zi, content)
    return buf.getvalue()

THESIS = make_docx('Thesis: Perovskite stability under humidity', 'Sun Mei', 2020)
files['theses/perovskite_thesis.docx'] = put('theses/perovskite_thesis.docx', THESIS, 345600)
# d6 补充材料（docx）
SUPP = make_docx('Supplementary: cycling data tables', 'Wang Fang', 2023)
files['supplements/cycling_tables.docx'] = put('supplements/cycling_tables.docx', SUPP, 432000)
# d7 数据集 CSV（中文名）
CSV = ("cycle,capacity_mAh,retention\n1,120.5,1.00\n2,119.8,0.994\n3,118.2,0.981\n"
       "Title: Cycling dataset\nAuthors: Wang Fang\nYear: 2023\nProject: PRJ-2023-014\n"
       "Instrument: DemoCycler-9000\n")
files['data/循环数据 2023.csv'] = put('data/循环数据 2023.csv', CSV, 518400)
# d8 扫描件无文本层（真实 PDF 头无文本）
SCAN = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
files['scans/instrument_log_scan.pdf'] = put('scans/instrument_log_scan.pdf', SCAN, 604800)
# d9 加密 PDF 替代：无权限文件（mode 000）
ENC = b"%PDF-1.4 encrypted placeholder\n"
files['restricted/salary_notes.pdf'] = put('restricted/salary_notes.pdf', ENC, 691200, 0o000)
# 重复下载副本（与 d3 同哈希）
files['inbox/binder_free (1).md'] = put('inbox/binder_free (1).md', PRE, 777600)
# 别名软链（指向 d1）
os.symlink('../papers/na_layered_oxide_v1.pdf', os.path.join(LIB, 'inbox/na_latest.pdf'))
# 深层路径文件
DEEP = "Deep archive note\nAuthors: Li Si\nYear: 2019\nProject: PRJ-2019-002\n"
files['archive/2019/05/01/notes/仪器原始记录.txt'] = put(
    'archive/2019/05/01/notes/仪器原始记录.txt', DEEP, 864000)

# 管理性版本注记（administrative，非出版社修订）
VERSION_NOTES = [
    {"path": "papers/na_layered_oxide_v2.pdf",
     "note": "2023-05-02 admin: replaced v1 filing copy; administrative re-filing, not a publisher revision",
     "source": "lab filing log row 12", "date": "2023-05-02", "kind": "administrative"},
]
ALIASES = [{"alias": "inbox/na_latest.pdf", "canonical": "papers/na_layered_oxide_v1.pdf",
            "basis": "symlink_resolved"}]
json.dump(VERSION_NOTES, open(os.path.join(DEMO, 'version_notes.json'), 'w'), ensure_ascii=False, indent=2)
json.dump(ALIASES, open(os.path.join(DEMO, 'aliases.json'), 'w'), ensure_ascii=False, indent=2)

# ---- version_chain.json（正例）----
def finfo(rel):
    p, h, n = files[rel]
    return {"path": rel, "sha256": h, "size": n,
            "mtime": "2023-05-01T02:00:00Z" if rel.endswith('v1.pdf') else "2023-05-02T02:00:00Z"}

VC = {"files": [finfo(r) for r in sorted(files)],
      "groups": [
          {"group_id": "g1", "kind": "duplicate",
           "members": ["preprints/binder_free.md", "inbox/binder_free (1).md"],
           "chain": [], "keep": "preprints/binder_free.md",
           "keep_reason": "同哈希重复下载，保留 preprints 正位副本，inbox 副本归档不删除"},
          {"group_id": "g2", "kind": "version_chain",
           "members": ["papers/na_layered_oxide_v1.pdf", "papers/na_layered_oxide_v2.pdf"],
           "chain": [{"from": "papers/na_layered_oxide_v1.pdf",
                      "to": "papers/na_layered_oxide_v2.pdf",
                      "basis": "admin_note",
                      "note_quote": VERSION_NOTES[0]["note"],
                      "note_source": VERSION_NOTES[0]["source"],
                      "diff_summary": "字节数差异 + 管理性重新归档注记；不声称科学修订",
                      "diff_evidence": "byte_size"}],
           "keep": "papers/na_layered_oxide_v2.pdf",
           "keep_reason": "链末端最新版；v1 保留可回溯"}]}
json.dump(VC, open(os.path.join(DEMO, 'version_chain.json'), 'w'), ensure_ascii=False, indent=2)

# 坏例：按文件名分组（同基名不同哈希判 duplicate）+ 链方向反 + admin_note 越权 + hash_only 断言改动
VC_BAD = json.loads(json.dumps(VC))
VC_BAD['groups'][0]['kind'] = 'version_chain'   # 同哈希却判版本
VC_BAD['groups'][1]['kind'] = 'duplicate'       # 不同哈希却判重复
VC_BAD['groups'][1]['chain'][0]['from'], VC_BAD['groups'][1]['chain'][0]['to'] = \
    VC_BAD['groups'][1]['chain'][0]['to'], VC_BAD['groups'][1]['chain'][0]['from']  # 方向反
VC_BAD['groups'][1]['chain'][0]['note_quote'] = 'publisher revision: 科学修订已验证，方法改进'
VC_BAD['groups'][1]['chain'][0]['diff_evidence'] = 'hash_only'
VC_BAD['groups'][1]['chain'][0]['diff_summary'] = '修改了方法章节，新增了图 3'
json.dump(VC_BAD, open(os.path.join(DEMO, 'version_chain_bad.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 归档包 handoff.zip（固定时间戳）----
ARCH = os.path.join(DEMO, 'handoff.zip')
fixed = (1980, 1, 1, 0, 0, 0)
arch_entries = []
ARCH_FILES = ['papers/na_layered_oxide_v1.pdf', 'papers/na_layered_oxide_v2.pdf',
              'preprints/binder_free.md', 'meetings/sei_abstract.txt',
              'theses/perovskite_thesis.docx', 'supplements/cycling_tables.docx',
              'data/循环数据 2023.csv', 'scans/instrument_log_scan.pdf',
              'archive/2019/05/01/notes/仪器原始记录.txt']
with zipfile.ZipFile(ARCH, 'w', zipfile.ZIP_DEFLATED) as z:
    for rel in sorted(ARCH_FILES):
        p, h, n = files[rel]
        with open(p, 'rb') as f:
            content = f.read()
        zi = zipfile.ZipInfo(rel, date_time=fixed)
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, content)

META = {
    'papers/na_layered_oxide_v1.pdf': {"title": "Sodium layered oxide cathodes for grid storage",
        "authors": ["Wang Fang", "Liu Qiang"], "year": 2022, "project_id": "PRJ-2023-014",
        "instrument": None},
    'papers/na_layered_oxide_v2.pdf': {"title": "Sodium layered oxide cathodes for grid-scale storage (revised administrative copy)",
        "authors": ["Wang Fang", "Liu Qiang"], "year": 2023, "project_id": "PRJ-2023-014",
        "instrument": None},
    'preprints/binder_free.md': {"title": "Preprint: Binder-free electrodes",
        "authors": ["Chen Yu"], "year": 2023, "project_id": "PRJ-2023-014", "instrument": None},
    'meetings/sei_abstract.txt': {"title": "Conference abstract: Solid electrolyte interphase",
        "authors": ["Zhao Lei"], "year": 2021, "project_id": None, "instrument": None},
    'theses/perovskite_thesis.docx': {"title": "Thesis: Perovskite stability under humidity",
        "authors": ["Sun Mei"], "year": 2020, "project_id": None, "instrument": None},
    'supplements/cycling_tables.docx': {"title": "Supplementary: cycling data tables",
        "authors": ["Wang Fang"], "year": 2023, "project_id": "PRJ-2023-014", "instrument": None},
    'data/循环数据 2023.csv': {"title": "Cycling dataset", "authors": ["Wang Fang"],
        "year": 2023, "project_id": "PRJ-2023-014", "instrument": "DemoCycler-9000"},
    'scans/instrument_log_scan.pdf': {"title": None, "authors": [], "year": None,
        "project_id": None, "instrument": None},
    'archive/2019/05/01/notes/仪器原始记录.txt': {"title": "Deep archive note",
        "authors": ["Li Si"], "year": 2019, "project_id": "PRJ-2019-002", "instrument": None},
}
for rel in sorted(ARCH_FILES):
    p, h, n = files[rel]
    msrc = 'content'
    reason = ''
    if rel == 'scans/instrument_log_scan.pdf':
        msrc, reason = 'missing', '扫描件无文本层，元数据无法从内容抽取，待人工补录'
    arch_entries.append({
        "path": rel, "source_path": rel, "sha256": h, "size": n,
        "retention": "10y" if rel.startswith('data/') else "permanent",
        "access": "team", "provenance": "lab instrument export" if rel.startswith('data/')
            else "publisher download" if rel.startswith('papers/') else "author manuscript",
        "metadata": META[rel], "metadata_source": msrc, "missing_reason": reason})
AM = {"archive_path": ARCH, "source_root": LIB, "entries": arch_entries,
      "replay": {"steps": [
          {"cmd": "python3 scripts/library_inventory.py --root library --out work",
           "expected_output": "inventory.csv 行数=真实文件数"},
          {"cmd": "python3 scripts/version_chain_audit.py --chain version_chain.json --out work",
           "expected_output": "blocking=0"},
          {"cmd": "python3 scripts/archive_handoff_audit.py --manifest archive_manifest.json --out work",
           "expected_output": "三方哈希一致 blocking=0"}],
          "script_versions": {"library_inventory.py": "1.0.0", "version_chain_audit.py": "1.0.0",
                              "archive_handoff_audit.py": "1.0.0", "batch_ops_audit.py": "1.0.0"},
          "env": "python3 stdlib"}}
json.dump(AM, open(os.path.join(DEMO, 'archive_manifest.json'), 'w'), ensure_ascii=False, indent=2)

# 坏例：幻影条目 + 哈希篡改 + missing 填值 + replay 缺 + 要素缺失
AM_BAD = json.loads(json.dumps(AM))
AM_BAD['entries'][0]['sha256'] = '0' * 64                       # 哈希不符
AM_BAD['entries'][2]['retention'] = 'forever'                   # 枚举外
AM_BAD['entries'][3]['provenance'] = ''                         # 来源缺
# 按 path 定位扫描件（不硬编码索引，防条目漂移）
by_path_bad = {e['path']: e for e in AM_BAD['entries']}
by_path_bad['scans/instrument_log_scan.pdf']['metadata']['title'] = '凭空补的标题'  # missing 却填值
by_path_bad['scans/instrument_log_scan.pdf']['missing_reason'] = ''
AM_BAD['entries'].append({"path": "ghost/phantom.pdf", "source_path": "ghost/phantom.pdf",
                          "sha256": '1' * 64, "size": 999, "retention": "5y", "access": "team",
                          "provenance": "unknown", "metadata": {}, "metadata_source": "missing",
                          "missing_reason": "不存在"})           # 幻影条目
AM_BAD['replay']['steps'] = []
AM_BAD['replay']['script_versions'] = {}
json.dump(AM_BAD, open(os.path.join(DEMO, 'archive_manifest_bad.json'), 'w'), ensure_ascii=False, indent=2)

# ---- ops.json（沙箱真实执行 + 回滚 + 幂等）----
def sbx_put(rel, content):
    p = os.path.join(SBX, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(content, str):
        content = content.encode('utf-8')
    with open(p, 'wb') as f:
        f.write(content)
    os.utime(p, (FIXED_MTIME, FIXED_MTIME))
    return sha(content)

h_pre = sbx_put('inbox/binder_free (1).md', PRE)
h_v1 = sbx_put('papers/na_layered_oxide_v1.pdf', PDF_V1)
h_deep = sbx_put('archive/2019/05/01/notes/仪器原始记录.txt', DEEP)
OPS = {"batch_id": "demo-2bfd9194", "operations": [
    {"op_id": "op1", "kind": "archive", "src": "inbox/binder_free (1).md",
     "dst": "duplicates/binder_free (1).md", "sha256_before": h_pre, "sha256_after": h_pre,
     "reversible": True, "inverse": {"kind": "archive", "src": "duplicates/binder_free (1).md",
                                     "dst": "inbox/binder_free (1).md"},
     "conflict": False, "status": "done", "reason": "", "recovery": ""},
    {"op_id": "op2", "kind": "move", "src": "papers/na_layered_oxide_v1.pdf",
     "dst": "versions/na_layered_oxide_v1.pdf", "sha256_before": h_v1, "sha256_after": h_v1,
     "reversible": True, "inverse": {"kind": "move", "src": "versions/na_layered_oxide_v1.pdf",
                                     "dst": "papers/na_layered_oxide_v1.pdf"},
     "conflict": False, "status": "done", "reason": "", "recovery": ""},
    {"op_id": "op3", "kind": "rename", "src": "archive/2019/05/01/notes/仪器原始记录.txt",
     "dst": "archive/2019/05/01/notes/instrument_raw_2019.txt",
     "sha256_before": h_deep, "sha256_after": h_deep,
     "reversible": True, "inverse": {"kind": "rename",
                                     "src": "archive/2019/05/01/notes/instrument_raw_2019.txt",
                                     "dst": "archive/2019/05/01/notes/仪器原始记录.txt"},
     "conflict": False, "status": "done", "reason": "", "recovery": ""}],
    "failed_items": [{"path": "restricted/salary_notes.pdf", "reason": "permission_denied",
                      "recovery": "需授权后重跑；本次不纳入元数据统计，不猜测内容"}]}
json.dump(OPS, open(os.path.join(DEMO, 'ops.json'), 'w'), ensure_ascii=False, indent=2)
OPS_RERUN = {"batch_id": "demo-2bfd9194-rerun", "operations": [
    dict(o, status="no_op", dst=o['src']) for o in OPS['operations']]}
json.dump(OPS_RERUN, open(os.path.join(DEMO, 'ops_rerun.json'), 'w'), ensure_ascii=False, indent=2)
OPS_BAD = json.loads(json.dumps(OPS))
OPS_BAD['operations'][0]['kind'] = 'delete'                     # 删除禁止
OPS_BAD['operations'][1]['sha256_after'] = '2' * 64             # 移动改内容
OPS_BAD['operations'][2]['reversible'] = False                  # 不可回滚
OPS_BAD['operations'][2]['inverse'] = {}
json.dump(OPS_BAD, open(os.path.join(DEMO, 'ops_bad.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 空输入 ----
json.dump({"files": [], "groups": []}, open(os.path.join(DEMO, 'version_chain_empty.json'), 'w'))
json.dump({"archive_path": ARCH, "source_root": LIB, "entries": [], "replay": {}},
          open(os.path.join(DEMO, 'archive_manifest_empty.json'), 'w'))
with open(os.path.join(DEMO, 'broken.json'), 'w') as f:
    f.write('{not valid json')

print('demo written:', DEMO)
print('library files:', len(files), '+1 symlink; archive entries:', len(arch_entries),
      '; ops:', len(OPS['operations']))