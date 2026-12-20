#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 challenge-308a6fdc（写作01 学术论文写作）本地演示数据。

主题：钠离子电池层状氧化物正极空气稳定性（与材料一致，非占位）。
正例稿件 + 坏稿（注入材料外数值/单位错配/孤儿引用/装饰性引用/缺章节/图表对账不平）。
另生成真实 .docx（python-docx 可用时）用于可编辑性与 OOXML 兜底实测。
演示数据，非正式案例答案。
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MAT = os.path.join(HERE, 'materials')
os.makedirs(MAT, exist_ok=True)

# ---- 原始材料 ----
with open(os.path.join(MAT, 'experiment_log.md'), 'w', encoding='utf-8') as fh:
    fh.write("""# Experiment log: air stability of P2-type Na0.67MnO2

Sample A (uncoated) capacity retention after 72 h at 50 % RH: 88.0 %.
Sample B (Al2O3 ALD coated) capacity retention after 72 h at 50 % RH: 94.0 %.
Initial specific capacity of Sample A: 142.5 mAh/g.
Initial specific capacity of Sample B: 138.2 mAh/g.
Coating thickness measured by TEM: 4.5 nm.
Number of coin cells per group: 12 samples.
Capacity retention difference between groups: p = 0.003, SD 2.1 %.
Lattice expansion of Sample A after exposure: 1.8 %.
Storage temperature: 25 C.
""")

with open(os.path.join(MAT, 'measurements.csv'), 'w', newline='', encoding='utf-8') as fh:
    w = csv.writer(fh)
    w.writerow(['sample', 'metric', 'value', 'unit', 'n'])
    w.writerows([
        ['A', 'retention_72h', '88.0', '%', '12'],
        ['B', 'retention_72h', '94.0', '%', '12'],
        ['A', 'initial_capacity', '142.5', 'mAh/g', '12'],
        ['B', 'initial_capacity', '138.2', 'mAh/g', '12'],
        ['B', 'coating_thickness', '4.5', 'nm', '5'],
        ['A', 'lattice_expansion', '1.8', '%', '6'],
    ])

with open(os.path.join(MAT, 'correlation_note.txt'), 'w', encoding='utf-8') as fh:
    fh.write('Coating thickness is correlated with capacity retention across five batches. '
             'The association does not establish a causal mechanism.\n')

# ---- 参考文献表 ----
REFS = """
[1] Zhang L, Wang H. Air stability of P2 type sodium layered oxides. Journal of Power Sources, 2021, 495: 229-238. doi:10.1016/j.jpowsour.2021.229812
[2] Chen Y, Liu M. Atomic layer deposition alumina coating for cathode protection. ACS Applied Materials, 2023, 15(8): 1120-1131. doi:10.1021/acsami.2023.01120
[3] Kumar R, Singh P. Humidity induced phase transition in layered oxides. Solid State Ionics, 2022, 378: 115-124. doi:10.1016/j.ssi.2022.115890
[4] Tanaka S. Machine learning screening of sodium cathode compositions. Energy Storage Materials, 2025, 68: 401-412. doi:10.1016/j.ensm.2025.03.018
"""

GOOD_BODY = """# Abstract

We evaluated whether alumina coating improves the air stability of P2 type Na0.67MnO2 cathodes. Coated samples retained 94.0 % capacity after 72 h at 50 % RH, compared with 88.0 % for uncoated samples.

# Introduction

Sodium layered oxides degrade in humid air, which limits practical storage [1]. Surface coating has been proposed as a protection route [2]. Humidity induced phase transitions have been reported for related families [3].

# Methods

We prepared 12 samples per group. The coating thickness was 4.5 nm as measured by TEM. Cells were stored at 25 C and 50 % RH for 72 h. Initial specific capacity was 142.5 mAh/g for the uncoated group and 138.2 mAh/g for the coated group.

# Results

Coated samples showed 94.0 % retention versus 88.0 % for uncoated samples (p = 0.003, SD 2.1 %, n = 12). Lattice expansion of the uncoated group was 1.8 %. Figure 1 shows the retention comparison. Table 1 lists the measured metrics.

Figure 1. Capacity retention after 72 h humidity exposure for both groups.

Table 1. Measured metrics for both sample groups.

# Discussion

The improvement is consistent with reported coating protection effects [2]. Coating thickness is correlated with capacity retention across batches, and this association does not establish a causal mechanism. Phase transition reports support the degradation pathway [3].

# Conclusion

Alumina coating improved measured air stability under the tested conditions. The scope is limited to the tested humidity and duration.

# Data Availability

The measurement table is provided in the supplementary materials.

# Ethics Statement

This study involves no human or animal subjects.

# Conflict of Interest

The authors declare no conflict of interest.

# Funding

This work was supported by a institutional pilot grant.

# Author Contributions

All authors contributed to the design and writing.

# References
""" + REFS

with open(os.path.join(HERE, 'manuscript.md'), 'w', encoding='utf-8') as fh:
    fh.write(GOOD_BODY)

# ---- 坏稿：注入六类缺陷 ----
bad = GOOD_BODY
# ① 材料外数值（99.9 % 材料里没有）
bad = bad.replace('retained 94.0 % capacity', 'retained 99.9 % capacity')
# ② 单位错配（142.5 mAh/g -> 142.5 mAh）
bad = bad.replace('142.5 mAh/g for the uncoated', '142.5 mAh for the uncoated')
# ③ 孤儿引用 [7]（文献表只有 1-4）
bad = bad.replace('protection route [2].', 'protection route [2], and further confirmed [7].')
# ④ 缺章节（删掉 Conclusion 整节）
bad = bad.replace('# Conclusion\n\nAlumina coating improved measured air stability under the tested conditions. The scope is limited to the tested humidity and duration.\n\n', '')
# ⑤ 图表对账不平（正文引用 Figure 5 但无图 5）
bad = bad.replace('Table 1 lists the measured metrics.', 'Table 1 lists the measured metrics. Figure 5 shows additional cycling data.')
# ⑥ 缺声明（删数据可得性）
bad = bad.replace('# Data Availability\n\nThe measurement table is provided in the supplementary materials.\n\n', '')
# ⑦ 显著性无离散度
bad = bad.replace('(p = 0.003, SD 2.1 %, n = 12)', '(p = 0.003)')
# ⑧ 因果越界（同句相关+因果）
bad = bad.replace('this association does not establish a causal mechanism',
                  'this association is correlated and therefore causes the improvement')
with open(os.path.join(HERE, 'manuscript_bad.md'), 'w', encoding='utf-8') as fh:
    fh.write(bad)

# 装饰性引用坏例：文献表加一条正文从未引用的 [5]
refs_extra = REFS + '\n[5] Doe J. Unrelated lithium sulfur review. Battery Reviews, 2017, 3(1): 1-12. doi:10.1016/j.batrev.2017.01.001\n'
with open(os.path.join(HERE, 'manuscript_uncited.md'), 'w', encoding='utf-8') as fh:
    fh.write(GOOD_BODY.replace(REFS, refs_extra))

# ---- 真实 docx ----
try:
    from docx import Document
    doc = Document()
    for line in GOOD_BODY.splitlines():
        if line.startswith('# '):
            doc.add_heading(line[2:].strip(), level=1)
        elif line.strip():
            doc.add_paragraph(line.strip())
    doc.save(os.path.join(HERE, 'manuscript.docx'))

    # 坏 docx：纯文本堆砌（无标题样式）+ 编辑保护
    bad_doc = Document()
    for line in GOOD_BODY.splitlines():
        if line.strip():
            bad_doc.add_paragraph(line.strip().lstrip('# '))
    bad_doc.save(os.path.join(HERE, 'manuscript_flat.docx'))
    # 注入文档保护
    import shutil
    import zipfile
    src = os.path.join(HERE, 'manuscript_flat.docx')
    dst = os.path.join(HERE, 'manuscript_protected.docx')
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.namelist():
            data = zin.read(item)
            if item == 'word/settings.xml':
                s = data.decode('utf-8')
                s = s.replace('<w:settings ', '<w:settings ', 1)
                if '</w:settings>' in s:
                    s = s.replace('</w:settings>',
                                  '<w:documentProtection w:edit="readOnly" w:enforcement="1"/></w:settings>')
                data = s.encode('utf-8')
            zout.writestr(item, data)
    print('docx written: manuscript.docx / manuscript_flat.docx / manuscript_protected.docx')
except ImportError:
    print('python-docx 不可用，跳过 docx 生成（将只测 markdown 路径与 OOXML 兜底）')

print('demo written: materials(3 files) + manuscript.md + 3 bad variants')
