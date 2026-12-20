#!/usr/bin/env python3
"""make_demo.py — challenge-666fefb0 演示数据（示意，非正式案例答案）

文献与资料自动分类：9 文档真实文件库（期刊 PDF/预印本/会议/学位论文/补充材料/
数据集/扫描件/加密/损坏），别名 + 管理性版本注记 + 元数据。
产出：lib/ 真实文件、aliases.json、version_notes.json、classified.json、taxonomy.json、
      ops.json、ops_rerun.json、sandbox/ 源文件；坏例 classified_bad / ops_bad。
"""
import hashlib
import json
import os
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'demo')
if os.path.isdir(OUT):
    shutil.rmtree(OUT)  # 仅限本脚本自建演示目录
LIB = os.path.join(OUT, 'lib')
SBX = os.path.join(OUT, 'sandbox_run')  # 与 --sandbox 参数同路径，脚本内直接预置
os.makedirs(LIB)
os.makedirs(SBX)


def minimal_pdf(pages_text, encrypt=False):
    objs = {}
    n = len(pages_text)
    page_ids = [4 + 2 * i for i in range(n)]
    kids = ' '.join(f'{i} 0 R' for i in page_ids)
    objs[1] = b'<< /Type /Catalog /Pages 2 0 R >>'
    objs[2] = f'<< /Type /Pages /Count {n} /Kids [{kids}] >>'.encode()
    objs[3] = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
    for i, txt in enumerate(pages_text):
        pid, cid = page_ids[i], page_ids[i] + 1
        objs[pid] = (f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
                     f'/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>').encode()
        parts = ['BT /F1 10 Tf 12 TL 50 740 Td']
        for ln in txt.split('\n'):
            esc = ln.replace('\\', r'\\').replace('(', r'\(').replace(')', r'\)')
            parts.append(f'({esc}) Tj T*')
        parts.append('ET')
        stream = '\n'.join(parts).encode('latin-1', 'replace')
        objs[cid] = f'<< /Length {len(stream)} >>\nstream\n'.encode() + stream + b'\nendstream'
    out = bytearray(b'%PDF-1.4\n')
    offsets = {}
    for k in sorted(objs):
        offsets[k] = len(out)
        out += f'{k} 0 obj\n'.encode() + objs[k] + b'\nendobj\n'
    xref = len(out)
    mx = max(objs) + 1
    out += f'xref\n0 {mx}\n'.encode() + b'0000000000 65535 f \n'
    for k in range(1, mx):
        out += f'{offsets.get(k, 0):010d} 00000 n \n'.encode()
    trailer = f'trailer\n<< /Size {mx} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'
    out += trailer.encode()
    if encrypt:
        out = out.replace(b'/Root 1 0 R >>',
                          b'/Root 1 0 R /Encrypt << /Filter /Standard /V 1 /R 2 '
                          b'/O <00> /U <00> /P -4 >> >>')
    return bytes(out)


def minimal_docx(paras, title=''):
    W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    body = ''.join(f'<w:p><w:r><w:t>{p}</w:t></w:r></w:p>' for p in paras)
    doc = (f'<?xml version="1.0"?><w:document xmlns:w="{W}">'
           f'<w:body>{body}</w:body></w:document>')
    core = (f'<?xml version="1.0"?><cp:coreProperties '
            f'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            f'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:title>{title}</dc:title></cp:coreProperties>')
    ct = ('<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '</Types>')
    buf = os.path.join(HERE, '_tmp.docx')
    # 固定时间戳：zip 默认用当前时钟，会让同一份 docx 每轮字节不同，
    # 导致跨轮哈希对照失败（本脚本开发中实测修出的确定性缺陷）
    fixed = (1980, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, content in (('[Content_Types].xml', ct),
                              ('word/document.xml', doc),
                              ('docProps/core.xml', core)):
            zi = zipfile.ZipInfo(name, date_time=fixed)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            z.writestr(zi, content)
    data = open(buf, 'rb').read()
    os.remove(buf)
    return data


def sha(b):
    return hashlib.sha256(b).hexdigest()


def put(rel, data):
    p = os.path.join(LIB, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data)
    return sha(data)


# ---------- 9 文档 ----------
docs = {}
docs['papers/na_layered_oxide.pdf'] = put('papers/na_layered_oxide.pdf', minimal_pdf([
    'Air stability of layered oxide cathodes for sodium-ion batteries\n'
    'Zhang Wei, Li Na, Chen Hao\n'
    'Journal of Power Sources, 2023, DOI 10.1016/j.jpowsour.2023.01.005\n'
    'Layered Na0.67MnO2 suffers surface degradation on humid air exposure.\n'
    'Keywords: sodium-ion battery, layered oxide, air stability, cathode']))
docs['papers/na_layered_oxide_v2.pdf'] = put('papers/na_layered_oxide_v2.pdf', minimal_pdf([
    'Air stability of layered oxide cathodes for sodium-ion batteries\n'
    'Zhang Wei, Li Na, Chen Hao\n'
    'Journal of Power Sources, 2023, DOI 10.1016/j.jpowsour.2023.01.005\n'
    'Revised version with additional humidity cycling data at 80 percent RH.\n'
    'Keywords: sodium-ion battery, layered oxide, air stability, cathode']))
docs['preprints/gnn_coating_screen.pdf'] = put('preprints/gnn_coating_screen.pdf', minimal_pdf([
    'Graph neural network screening of protective coatings for lithium metal\n'
    'Wang Fang, Liu Yang\n'
    'Preprint arXiv 2022, DOI 10.48550/arXiv.2201.01234\n'
    'We introduce a GNN pipeline screening 12000 candidate coatings.\n'
    'Keywords: machine learning, coating, lithium metal, graph neural network']))
docs['conference/seed_conf_2021.pdf'] = put('conference/seed_conf_2021.pdf', minimal_pdf([
    'Solid electrolyte interphase mechanics under cycling\n'
    'Chen Hao, Zhang Wei\n'
    'Proceedings of ISEEC 2021, DOI 10.1109/ISEEC.2021.00042\n'
    'Interphase mechanical stability remains an open question.\n'
    'Keywords: SEI, interphase, mechanics, conference']))
docs['thesis/phd_thesis_li.docx'] = put('thesis/phd_thesis_li.docx', minimal_docx([
    'Interphase engineering for lithium metal anodes',
    'Li Na',
    'Doctoral thesis, Tsinghua University, 2020',
    'This thesis studies artificial solid electrolyte interphase by atomic layer deposition.',
    'Keywords: lithium metal, SEI, atomic layer deposition, thesis'],
    title='Interphase engineering for lithium metal anodes'))
docs['supplementary/na_si.docx'] = put('supplementary/na_si.docx', minimal_docx([
    'Supporting Information for Air stability of layered oxide cathodes',
    'Zhang Wei, Li Na, Chen Hao',
    'Supplementary methods and additional XRD patterns, 2023',
    'DOI 10.1016/j.jpowsour.2023.01.005'],
    title='Supporting Information'))
docs['dataset/cycling_data.csv'] = put('dataset/cycling_data.csv',
    b'cycle,capacity_mAh_g,retention\n1,182,1.00\n50,171,0.94\n100,160,0.88\n'
    b'# dataset for na_layered_oxide, DOI 10.1016/j.jpowsour.2023.01.005\n')
docs['scanned/old_scan.pdf'] = put('scanned/old_scan.pdf', minimal_pdf(['']))  # 无文本层
docs['locked/encrypted.pdf'] = put('locked/encrypted.pdf', minimal_pdf(['secret'], encrypt=True))

# 别名（软链接）+ 重复下载副本
os.symlink('papers/na_layered_oxide.pdf', os.path.join(LIB, 'alias_na.pdf'))
dupdata = open(os.path.join(LIB, 'papers/na_layered_oxide.pdf'), 'rb').read()
docs['papers/na_layered_oxide (1).pdf'] = put('papers/na_layered_oxide (1).pdf', dupdata)

aliases = [{'alias': 'alias_na.pdf', 'canonical': 'papers/na_layered_oxide.pdf',
            'basis': '软链接指向同一真实文件'}]
version_notes = [
    {'path': 'papers/na_layered_oxide_v2.pdf',
     'note': 'Revised version with additional humidity cycling data at 80 percent RH.',
     'source': '文件正文第 4 行', 'date': '2023-06-01', 'kind': 'administrative'},
    {'path': 'papers/na_layered_oxide.pdf',
     'note': 'First published version.', 'source': '管理注记', 'date': '2023-01-15',
     'kind': 'administrative'},
]
json.dump(aliases, open(os.path.join(OUT, 'aliases.json'), 'w'), ensure_ascii=False, indent=2)
json.dump(version_notes, open(os.path.join(OUT, 'version_notes.json'), 'w'), ensure_ascii=False, indent=2)

# ---------- 受控标签词表 ----------
taxonomy = {'canonical': [
    {'tag': 'sodium-ion battery', 'definition': '钠离子电池体系', 'broader': 'battery', 'depth': 2,
     'synonyms': ['钠离子电池', 'Na-ion battery']},
    {'tag': 'layered oxide', 'definition': '层状氧化物正极', 'broader': 'cathode', 'depth': 2, 'synonyms': []},
    {'tag': 'air stability', 'definition': '空气/湿度稳定性', 'broader': 'stability', 'depth': 2, 'synonyms': []},
    {'tag': 'machine learning', 'definition': '机器学习方法', 'broader': 'method', 'depth': 1,
     'synonyms': ['ML', '机器学习']},
    {'tag': 'graph neural network', 'definition': '图神经网络', 'broader': 'machine learning', 'depth': 2,
     'synonyms': ['GNN']},
    {'tag': 'SEI', 'definition': '固体电解质界面膜', 'broader': 'interphase', 'depth': 2,
     'synonyms': ['solid electrolyte interphase']},
    {'tag': 'lithium metal', 'definition': '锂金属负极', 'broader': 'anode', 'depth': 2, 'synonyms': []},
    {'tag': 'coating', 'definition': '保护涂层', 'broader': 'modification', 'depth': 2, 'synonyms': []},
]}
json.dump(taxonomy, open(os.path.join(OUT, 'taxonomy.json'), 'w'), ensure_ascii=False, indent=2)


def meta(title, authors, year, journal, doi, prov='content'):
    def one(v):
        return {'value': v, 'provenance': prov if v is not None else 'missing'}
    return {'title': one(title), 'authors': one(authors), 'year': one(year),
            'journal': one(journal), 'doi': one(doi)}


# ---------- 分类结果（正例）----------
classified = {'files': [
    {'path': 'papers/na_layered_oxide.pdf', 'type': 'journal_pdf', 'target_dir': 'papers/2023/',
     'basis': {'quote': 'Journal of Power Sources, 2023', 'locator': '第 3 行'},
     'meta': meta('Air stability of layered oxide cathodes for sodium-ion batteries',
                  'Zhang Wei; Li Na; Chen Hao', 2023, 'Journal of Power Sources',
                  '10.1016/j.jpowsour.2023.01.005'),
     'tags': ['sodium-ion battery', 'layered oxide', 'air stability'],
     'new_name': '2023_Zhang_AirStabilityLayeredOxide_journal.pdf'},
    {'path': 'papers/na_layered_oxide_v2.pdf', 'type': 'journal_pdf', 'target_dir': 'papers/2023/',
     'basis': {'quote': 'Revised version with additional humidity cycling data', 'locator': '第 4 行'},
     'meta': meta('Air stability of layered oxide cathodes for sodium-ion batteries',
                  'Zhang Wei; Li Na; Chen Hao', 2023, 'Journal of Power Sources',
                  '10.1016/j.jpowsour.2023.01.005'),
     'tags': ['sodium-ion battery', 'layered oxide', 'air stability'],
     'new_name': '2023_Zhang_AirStabilityLayeredOxide_journal_v2.pdf'},
    {'path': 'preprints/gnn_coating_screen.pdf', 'type': 'preprint', 'target_dir': 'preprints/2022/',
     'basis': {'quote': 'Preprint arXiv 2022', 'locator': '第 3 行'},
     'meta': meta('Graph neural network screening of protective coatings for lithium metal',
                  'Wang Fang; Liu Yang', 2022, 'arXiv', '10.48550/arXiv.2201.01234'),
     'tags': ['machine learning', 'graph neural network', 'coating', 'lithium metal'],
     'new_name': '2022_Wang_GNNCoatingScreen_preprint.pdf'},
    {'path': 'conference/seed_conf_2021.pdf', 'type': 'conference', 'target_dir': 'conference/2021/',
     'basis': {'quote': 'Proceedings of ISEEC 2021', 'locator': '第 3 行'},
     'meta': meta('Solid electrolyte interphase mechanics under cycling',
                  'Chen Hao; Zhang Wei', 2021, 'ISEEC', '10.1109/ISEEC.2021.00042'),
     'tags': ['SEI'], 'new_name': '2021_Chen_SEIMechanics_conference.pdf'},
    {'path': 'thesis/phd_thesis_li.docx', 'type': 'thesis', 'target_dir': 'thesis/2020/',
     'basis': {'quote': 'Doctoral thesis, Tsinghua University, 2020', 'locator': '第 3 段'},
     'meta': meta('Interphase engineering for lithium metal anodes', 'Li Na', 2020,
                  'Tsinghua University', None),
     'tags': ['lithium metal', 'SEI'], 'new_name': '2020_Li_InterphaseEngineering_thesis.docx'},
    {'path': 'supplementary/na_si.docx', 'type': 'supplementary', 'target_dir': 'supplementary/2023/',
     'basis': {'quote': 'Supporting Information for Air stability of layered oxide cathodes',
               'locator': '第 1 段'},
     'meta': meta('Supporting Information', 'Zhang Wei; Li Na; Chen Hao', 2023,
                  None, '10.1016/j.jpowsour.2023.01.005'),
     'tags': ['sodium-ion battery', 'layered oxide'],
     'new_name': '2023_Zhang_na_si_supplementary.docx',
     'name_degradation_noted': True},
    {'path': 'dataset/cycling_data.csv', 'type': 'dataset', 'target_dir': 'dataset/2023/',
     'basis': {'quote': 'dataset for na_layered_oxide', 'locator': '注释行'},
     'meta': meta(None, None, 2023, None, '10.1016/j.jpowsour.2023.01.005'),
     'tags': ['sodium-ion battery'], 'new_name': '2023_na_CyclingData_dataset.csv',
     'name_degradation_noted': True},
    {'path': 'papers/na_layered_oxide (1).pdf', 'type': 'journal_pdf',
     'target_dir': 'dup_archive/',
     'basis': {'quote': 'Journal of Power Sources, 2023', 'locator': '第 3 行'},
     'meta': meta('Air stability of layered oxide cathodes for sodium-ion batteries',
                  'Zhang Wei; Li Na; Chen Hao', 2023, 'Journal of Power Sources',
                  '10.1016/j.jpowsour.2023.01.005'),
     'tags': ['sodium-ion battery', 'layered oxide', 'air stability'],
     'new_name': '2023_Zhang_AirStabilityLayeredOxide_journal_1.pdf',
     'name_conflict_group': 'na_layered_dup'},
    {'path': 'scanned/old_scan.pdf', 'type': 'uncertain', 'uncertain': True,
     'uncertain_reason': '扫描件无文本层，无法核对归属，needs_human_review'},
    {'path': 'locked/encrypted.pdf', 'type': 'uncertain', 'uncertain': True,
     'uncertain_reason': '加密 PDF 无密码，不解密不猜测内容，needs_human_review'},
]}
json.dump(classified, open(os.path.join(OUT, 'classified.json'), 'w'), ensure_ascii=False, indent=2)

# 坏例：凭空补 DOI + 文件名猜类别 + 标签爆炸 + 同义未归并 + uncertain 硬分
# 按 path 定位（不硬编码索引，防文件增删后错位——开发中实测修出的缺陷）
classified_bad = json.loads(json.dumps(classified))
by_path = {f['path']: f for f in classified_bad['files']}
by_path['papers/na_layered_oxide.pdf']['meta']['doi'] = {
    'value': '10.9999/fake.2023', 'provenance': 'content'}
by_path['preprints/gnn_coating_screen.pdf']['basis'] = {
    'quote': 'gnn_coating_screen', 'locator': '文件名'}
by_path['preprints/gnn_coating_screen.pdf']['tags'] = [
    'ML', 'GNN', 'coating', 'lithium metal', 'machine learning',
    'graph neural network', 'tag6', 'tag7', 'tag8', 'tag9']
sc = by_path['scanned/old_scan.pdf']
sc['uncertain'] = False
sc['type'] = 'journal_pdf'
sc['target_dir'] = 'papers/2020/'
sc['basis'] = {'quote': 'old_scan', 'locator': '文件名'}
json.dump(classified_bad, open(os.path.join(OUT, 'classified_bad.json'), 'w'), ensure_ascii=False, indent=2)

# ---------- 批量操作日志（正例）----------
# 沙箱预置源文件（真实字节），ops 用相对路径
def sbx_put(rel, data):
    p = os.path.join(SBX, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'wb').write(data)
    return sha(data)


h_na = sbx_put('inbox/na.pdf', dupdata)
h_na2 = sbx_put('inbox/na (1).pdf', dupdata)  # 重复下载副本，独立源文件
h_gnn = sbx_put('inbox/gnn.pdf', open(os.path.join(LIB, 'preprints/gnn_coating_screen.pdf'), 'rb').read())
ops = {'batch_id': 'demo-batch-001', 'operations': [
    {'op_id': 'op1', 'kind': 'move', 'src': 'inbox/na.pdf', 'dst': 'papers/2023/na.pdf',
     'sha256_before': h_na, 'sha256_after': h_na, 'reversible': True,
     'inverse': {'kind': 'move', 'src': 'papers/2023/na.pdf', 'dst': 'inbox/na.pdf'},
     'conflict': False, 'status': 'done'},
    {'op_id': 'op2', 'kind': 'rename', 'src': 'inbox/gnn.pdf', 'dst': 'preprints/2022/gnn.pdf',
     'sha256_before': h_gnn, 'sha256_after': h_gnn, 'reversible': True,
     'inverse': {'kind': 'rename', 'src': 'preprints/2022/gnn.pdf', 'dst': 'inbox/gnn.pdf'},
     'conflict': False, 'status': 'done'},
    {'op_id': 'op3', 'kind': 'archive', 'src': 'inbox/na (1).pdf', 'dst': 'dup_archive/na_copy.pdf',
     'sha256_before': h_na2, 'sha256_after': h_na2, 'reversible': True,
     'inverse': {'kind': 'archive', 'src': 'dup_archive/na_copy.pdf', 'dst': 'inbox/na (1).pdf'},
     'conflict': True, 'status': 'done'},
], 'failed_items': [
    {'path': 'locked/encrypted.pdf', 'reason': '加密无密码', 'recovery': '索取密码后重跑该条'},
]}
# op3 归档重复下载副本（独立源文件 inbox/na (1).pdf），与 op1 主份互不干扰
json.dump(ops, open(os.path.join(OUT, 'ops.json'), 'w'), ensure_ascii=False, indent=2)

# 幂等重跑：全部 no_op
ops_rerun = {'batch_id': 'demo-batch-001-rerun', 'operations': [
    {'op_id': 'op1', 'kind': 'no_op', 'src': 'papers/2023/na.pdf', 'dst': 'papers/2023/na.pdf',
     'sha256_before': h_na, 'sha256_after': h_na, 'status': 'no_op'},
    {'op_id': 'op2', 'kind': 'no_op', 'src': 'preprints/2022/gnn.pdf', 'dst': 'preprints/2022/gnn.pdf',
     'sha256_before': h_gnn, 'sha256_after': h_gnn, 'status': 'no_op'},
    {'op_id': 'op3', 'kind': 'no_op', 'src': 'dup_archive/na_copy.pdf', 'dst': 'dup_archive/na_copy.pdf',
     'sha256_before': h_na, 'sha256_after': h_na, 'status': 'no_op'},
]}
json.dump(ops_rerun, open(os.path.join(OUT, 'ops_rerun.json'), 'w'), ensure_ascii=False, indent=2)

# 坏例：delete + 无逆操作 + 覆盖未登记 + 重跑重复 move
ops_bad = json.loads(json.dumps(ops))
ops_bad['operations'][0]['kind'] = 'delete'
ops_bad['operations'][1]['reversible'] = False
ops_bad['operations'][1]['inverse'] = None
ops_bad['operations'].append(
    {'op_id': 'op4', 'kind': 'move', 'src': 'inbox/x.pdf', 'dst': 'papers/2023/na.pdf',
     'sha256_before': 'aaa', 'sha256_after': 'aaa', 'reversible': True,
     'inverse': {'kind': 'move', 'src': 'papers/2023/na.pdf', 'dst': 'inbox/x.pdf'},
     'conflict': False, 'status': 'done'})
json.dump(ops_bad, open(os.path.join(OUT, 'ops_bad.json'), 'w'), ensure_ascii=False, indent=2)
ops_rerun_bad = {'operations': [
    {'op_id': 'op1', 'kind': 'move', 'src': 'inbox/na.pdf', 'dst': 'papers/2023/na.pdf', 'status': 'done'}]}
json.dump(ops_rerun_bad, open(os.path.join(OUT, 'ops_rerun_bad.json'), 'w'), ensure_ascii=False, indent=2)

json.dump({'operations': []}, open(os.path.join(OUT, 'ops_empty.json'), 'w'))
json.dump({'files': []}, open(os.path.join(OUT, 'classified_empty.json'), 'w'))

print('demo written:', OUT)
print('lib docs:', len([r for r in os.listdir(LIB)]), 'files total:',
      sum(len(f) for _, _, f in os.walk(LIB)))
print('classified files:', len(classified['files']), 'ops:', len(ops['operations']))
