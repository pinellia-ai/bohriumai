#!/usr/bin/env python3
"""构造 product-arena-10-760d1a0b（阅读15 文献知识图谱）演示语料。

**示意数据，非任何真实案例答案。** 严格按组织方修订段的输入形态构造：
  * 两篇**独立**论文（不同 DOI/作者/许可证），不是同篇 JSON+Markdown
  * corpus-manifest.json 列 DOI/作者/来源哈希/许可证
  * material.json 汇总索引；primary-material.json / secondary-material.json 分篇原文
  * 位置用**组织方 JATS 段落 ID**（如 p1-sec2-p3），**无任何 PDF 页码**
  * 正文行内公式/上下标线性化；secondary-publisher.xml 留供核对
  * 不提供图像像素/补充附件/底层实验数据

主题设计（故意制造跨篇对齐难点）：
  第一篇：钠离子层状氧化物正极的空气稳定性（材料领域）
  第二篇：图神经网络在分子性质预测上的基准（机器学习领域）
  两篇**共享通用术语** XRD? 不——共享 "baseline / dataset / model / capacity" 等
  通用词，以及都用了 "Adam" 优化器？第一篇无。故意让两篇都出现 "DFT" 与
  "baseline"，用于验证「通用术语重合不构成同一性」。
  同时第一篇内部有真实别名（GSDMD 式：sodium layered oxide / Na-layered oxide / NLO），
  第二篇内部有真实别名（graph neural network / GNN）。
"""
import hashlib
import json
import os
import shutil
import tempfile

HERE = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_a10_demo_')
os.makedirs(HERE, exist_ok=True)
CORPUS = os.path.join(HERE, 'corpus')

P1_DOI = '10.0000/demo.primary.2026.001'
P2_DOI = '10.0000/demo.secondary.2026.002'

# ---------- 第一篇：钠电层状氧化物空气稳定性 ----------
P1_PARAS = [
    ('p1-abstract-p1',
     'Sodium layered oxide cathodes degrade rapidly when exposed to humid air. '
     'We refer to the Na0.67MnO2 family as sodium layered oxide (SLO) throughout this work. '
     'The pristine SLO delivers 182 mAh/g at 0.1 C between 2.0 and 4.2 V.'),
    ('p1-sec1-p1',
     'Air instability of layered cathodes limits the practical deployment of sodium-ion cells. '
     'Prior studies attribute the degradation to surface residual alkali formation. '
     'However, those reports are transcribed from earlier reviews rather than measured directly.'),
    ('p1-sec2-p1',
     'Powders were stored at 25 C and 60 percent relative humidity for 72 hours. '
     'Humidity was held constant using a saturated salt solution in a sealed chamber.'),
    ('p1-sec2-p2',
     'In situ humidity cycling XRD was recorded every 30 minutes during exposure. '
     'Surface carbonate formation was tracked by the 1450 cm-1 infrared band. '
     'Density functional theory (DFT) was used to compute water adsorption energies on the (003) surface.'),
    ('p1-sec3-p1',
     'Capacity retention after humidity exposure dropped to 71 percent of the pristine baseline. '
     'Sodium carbonate and sodium hydroxide were identified on the particle surface.'),
    ('p1-sec3-p2',
     'Coating with 2 wt percent Al2O3 raised retention to 89 percent under the same conditions. '
     'The coated sample outperformed the bare sample by 18 percentage points.'),
    ('p1-sec3-p3',
     'Surface residual alkali causes the loss of reversible capacity in this family, '
     'because water adsorption at the interface triggers carbonate nucleation.'),
    ('p1-sec4-p1',
     'Thin oxide coatings mitigate but do not eliminate the degradation pathway. '
     'Long term calendar aging under ambient air remains an open question for scale up.'),
]

# ---------- 第二篇：图神经网络分子性质预测基准 ----------
P2_PARAS = [
    ('p2-abstract-p1',
     'We benchmark graph neural network (GNN) models for molecular property prediction. '
     'Three message passing variants are compared against a descriptor baseline on two public datasets.'),
    ('p2-sec1-p1',
     'Molecular property prediction is commonly approached with graph neural networks. '
     'Reports of large accuracy gains are often transcribed from leaderboard summaries '
     'rather than reproduced under matched splits.'),
    ('p2-sec2-p1',
     'We use the QM9 dataset and the ZINC dataset with scaffold splits. '
     'All models are trained with the Adam optimizer at a learning rate of 0.001 for 200 epochs.'),
    ('p2-sec2-p2',
     'Density functional theory (DFT) reference values in QM9 provide the target labels. '
     'The dataset accession GSE-demo-not-real is cited only as an illustrative placeholder '
     'and no underlying experimental data are redistributed here.'),
    ('p2-sec3-p1',
     'The directed message passing model achieves a test MAE of 0.043 eV on QM9, '
     'which is lower than the descriptor baseline MAE of 0.071 eV.'),
    ('p2-sec3-p2',
     'Attention based pooling improves the ZINC result relative to mean pooling '
     'under identical training conditions and identical scaffold splits.'),
    ('p2-sec3-p3',
     'Deeper message passing beyond six layers leads to over smoothing, '
     'which causes the validation error to increase on both datasets.'),
    ('p2-sec4-p1',
     'Matched splits and reported variance matter more than architecture choice. '
     'Whether these gains transfer to experimental measurement remains unreported.'),
]


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def write_corpus():
    if os.path.isdir(CORPUS):
        shutil.rmtree(CORPUS)   # 仅限本脚本自建的演示目录
    os.makedirs(CORPUS)

    def paper(sid, doi, title, authors, paras, lic):
        return {
            'source_id': sid, 'doi': doi, 'title': title, 'authors': authors,
            'license': lic,
            'paragraphs': [{'paragraph_id': pid, 'text': txt} for pid, txt in paras],
        }

    p1 = paper('primary', P1_DOI,
               'Air stability of sodium layered oxide cathodes',
               ['Demo Author A', 'Demo Author B'], P1_PARAS, 'CC-BY-4.0')
    p2 = paper('secondary', P2_DOI,
               'A matched-split benchmark of graph neural networks for molecular properties',
               ['Demo Author C', 'Demo Author D'], P2_PARAS, 'CC-BY-SA-4.0')

    json.dump(p1, open(os.path.join(CORPUS, 'primary-material.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump(p2, open(os.path.join(CORPUS, 'secondary-material.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump({'papers': [
        {'source_id': 'primary', 'paragraphs': p1['paragraphs']},
        {'source_id': 'secondary', 'paragraphs': p2['paragraphs']},
    ]}, open(os.path.join(CORPUS, 'material.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)

    json.dump({
        'doi': P1_DOI,
        'title': p1['title'],
        'authors': p1['authors'],
        'note': '根 DOI/title/authors 属于第一篇，不得套到第二篇',
        'papers': [
            {'source_id': 'primary', 'doi': P1_DOI, 'title': p1['title'],
             'authors': p1['authors'], 'license': p1['license'],
             'source_sha256': sha(json.dumps(p1['paragraphs'], ensure_ascii=False))},
            {'source_id': 'secondary', 'doi': P2_DOI, 'title': p2['title'],
             'authors': p2['authors'], 'license': p2['license'],
             'source_sha256': sha(json.dumps(p2['paragraphs'], ensure_ascii=False))},
        ],
        'location_scheme': 'organizer_jats_paragraph_id',
        'pdf_page_numbers': 'not_available',
    }, open(os.path.join(CORPUS, 'corpus-manifest.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)

    # 原 JATS 片段留供核对（线性化前形态示意）
    jats = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<article xmlns:xlink="http://www.w3.org/1999/xlink">',
            '<front><article-meta>',
            f'<article-id pub-id-type="doi">{P2_DOI}</article-id>',
            f'<title-group><article-title>{p2["title"]}</article-title></title-group>',
            '</article-meta></front>', '<body>']
    for pid, txt in P2_PARAS:
        # 示意：原文含上下标，正文已线性化
        marked = txt.replace('MAE', '<italic>MAE</italic>')
        jats.append(f'<p id="{pid}">{marked}</p>')
    jats += ['</body></article>']
    open(os.path.join(CORPUS, 'secondary-publisher.xml'), 'w', encoding='utf-8').write(
        '\n'.join(jats) + '\n')


def write_graph():
    E = []

    def ent(eid, name, typ, sid, pid, quote, cert='direct'):
        E.append({'entity_id': eid, 'name': name, 'type': typ,
                  'locator': {'source_id': sid, 'paragraph_id': pid},
                  'quote': quote, 'certainty': cert})

    # 第一篇实体
    ent('e1', 'sodium layered oxide (SLO)', 'material', 'primary', 'p1-abstract-p1',
        'We refer to the Na0.67MnO2 family as sodium layered oxide (SLO) throughout this work.')
    ent('e2', 'Al2O3', 'material', 'primary', 'p1-sec3-p2',
        'Coating with 2 wt percent Al2O3 raised retention to 89 percent under the same conditions.')
    ent('e3', 'in situ humidity cycling XRD', 'method', 'primary', 'p1-sec2-p2',
        'In situ humidity cycling XRD was recorded every 30 minutes during exposure.')
    ent('e4', 'capacity retention', 'metric', 'primary', 'p1-sec3-p1',
        'Capacity retention after humidity exposure dropped to 71 percent of the pristine baseline.')
    ent('e5', 'surface residual alkali', 'material', 'primary', 'p1-sec3-p1',
        'Sodium carbonate and sodium hydroxide were identified on the particle surface.')
    ent('e6', 'residual alkali causes capacity loss', 'finding', 'primary', 'p1-sec3-p3',
        'Surface residual alkali causes the loss of reversible capacity in this family, '
        'because water adsorption at the interface triggers carbonate nucleation.')
    ent('e7', 'density functional theory (DFT)', 'method', 'primary', 'p1-sec2-p2',
        'Density functional theory (DFT) was used to compute water adsorption energies on the (003) surface.')
    ent('e8', 'saturated salt solution', 'method', 'primary', 'p1-sec2-p1',
        'Humidity was held constant using a saturated salt solution in a sealed chamber.')
    ent('e9', 'pristine baseline', 'metric', 'primary', 'p1-sec3-p1',
        'Capacity retention after humidity exposure dropped to 71 percent of the pristine baseline.',
        cert='direct')

    # 第二篇实体
    ent('e10', 'graph neural network (GNN)', 'method', 'secondary', 'p2-abstract-p1',
        'We benchmark graph neural network (GNN) models for molecular property prediction.')
    ent('e11', 'directed message passing model', 'method', 'secondary', 'p2-sec3-p1',
        'The directed message passing model achieves a test MAE of 0.043 eV on QM9, '
        'which is lower than the descriptor baseline MAE of 0.071 eV.')
    ent('e12', 'QM9 dataset', 'material', 'secondary', 'p2-sec2-p1',
        'We use the QM9 dataset and the ZINC dataset with scaffold splits.')
    ent('e13', 'descriptor baseline', 'metric', 'secondary', 'p2-sec3-p1',
        'which is lower than the descriptor baseline MAE of 0.071 eV.')
    ent('e14', 'test MAE', 'metric', 'secondary', 'p2-sec3-p1',
        'The directed message passing model achieves a test MAE of 0.043 eV on QM9, '
        'which is lower than the descriptor baseline MAE of 0.071 eV.')
    ent('e15', 'over smoothing beyond six layers', 'finding', 'secondary', 'p2-sec3-p3',
        'Deeper message passing beyond six layers leads to over smoothing, '
        'which causes the validation error to increase on both datasets.')
    ent('e16', 'Adam optimizer', 'method', 'secondary', 'p2-sec2-p1',
        'All models are trained with the Adam optimizer at a learning rate of 0.001 for 200 epochs.')
    ent('e17', 'density functional theory (DFT)', 'method', 'secondary', 'p2-sec2-p2',
        'Density functional theory (DFT) reference values in QM9 provide the target labels.')
    ent('e18', 'attention based pooling', 'method', 'secondary', 'p2-sec3-p2',
        'Attention based pooling improves the ZINC result relative to mean pooling '
        'under identical training conditions and identical scaffold splits.')
    ent('e19', 'molecular property prediction', 'task', 'secondary', 'p2-abstract-p1',
        'We benchmark graph neural network (GNN) models for molecular property prediction.')

    json.dump(E, open(os.path.join(HERE, 'entities.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---------- 边（正例：全部有逐字证据 + 条件 + certainty） ----------
    def edge(eid, h, t, rel, sid, pid, quote, cond='', cert='direct', **kw):
        d = {'edge_id': eid, 'head': h, 'tail': t, 'relation': rel,
             'condition': cond, 'certainty': cert,
             'evidence': [{'source_id': sid, 'paragraph_id': pid, 'quote': quote}]}
        d.update(kw)
        return d

    ED = [
        edge('r1', 'e1', 'e4', 'measures', 'primary', 'p1-sec3-p1',
             'Capacity retention after humidity exposure dropped to 71 percent of the pristine baseline.',
             cond='25 C / 60 percent RH / 72 hours exposure'),
        edge('r2', 'e2', 'e4', 'improves', 'primary', 'p1-sec3-p2',
             'The coated sample outperformed the bare sample by 18 percentage points.',
             cond='same 25 C / 60 percent RH / 72 hours conditions as bare sample'),
        edge('r3', 'e5', 'e4', 'causes', 'primary', 'p1-sec3-p3',
             'Surface residual alkali causes the loss of reversible capacity in this family, '
             'because water adsorption at the interface triggers carbonate nucleation.',
             cond='Na0.67MnO2 family, humid air exposure'),
        edge('r4', 'e3', 'e5', 'measures', 'primary', 'p1-sec2-p2',
             'In situ humidity cycling XRD was recorded every 30 minutes during exposure.',
             cond='30 minute time resolution during humidity cycling'),
        edge('r5', 'e8', 'e1', 'uses', 'primary', 'p1-sec2-p1',
             'Powders were stored at 25 C and 60 percent relative humidity for 72 hours.',
             cond='sealed chamber with saturated salt solution'),
        edge('r6', 'e7', 'e5', 'measures', 'primary', 'p1-sec2-p2',
             'Density functional theory (DFT) was used to compute water adsorption energies on the (003) surface.',
             cond='(003) surface slab model, computational not experimental'),
        edge('r7', 'e10', 'e19', 'uses', 'secondary', 'p2-abstract-p1',
             'We benchmark graph neural network (GNN) models for molecular property prediction.',
             cond='scaffold splits on QM9 and ZINC'),
        edge('r8', 'e11', 'e13', 'compared_with', 'secondary', 'p2-sec3-p1',
             'The directed message passing model achieves a test MAE of 0.043 eV on QM9, '
             'which is lower than the descriptor baseline MAE of 0.071 eV.',
             cond='QM9 scaffold split, identical training budget'),
        edge('r9', 'e11', 'e12', 'uses', 'secondary', 'p2-sec2-p1',
             'We use the QM9 dataset and the ZINC dataset with scaffold splits.',
             cond='scaffold split, Adam lr 0.001, 200 epochs'),
        edge('r10', 'e16', 'e11', 'part_of', 'secondary', 'p2-sec2-p1',
             'All models are trained with the Adam optimizer at a learning rate of 0.001 for 200 epochs.',
             cond='learning rate 0.001, 200 epochs'),
        edge('r11', 'e18', 'e14', 'improves', 'secondary', 'p2-sec3-p2',
             'Attention based pooling improves the ZINC result relative to mean pooling '
             'under identical training conditions and identical scaffold splits.',
             cond='ZINC, identical training conditions and identical scaffold splits'),
        edge('r12', 'e17', 'e12', 'part_of', 'secondary', 'p2-sec2-p2',
             'Density functional theory (DFT) reference values in QM9 provide the target labels.',
             cond='QM9 target labels are computed DFT references, not measurements'),
        # 转述边：明确标 transcribed + 来源
        edge('r13', 'e5', 'e6', 'supports', 'primary', 'p1-sec1-p1',
             'Prior studies attribute the degradation to surface residual alkali formation.',
             cond='prior literature claim, not measured in this work',
             cert='transcribed', transcribed_from='earlier reviews cited in p1-sec1-p1'),
    ]
    json.dump(ED, open(os.path.join(HERE, 'edges.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---------- 合并组（正例：同篇真实别名，有定义证据） ----------
    # 注意：e7 与 e17 都是 DFT，但分属两篇 -> **不合并**，登记 keep_separate
    M = [
        {'canonical': 'e1', 'members': ['e1'], 'basis_kind': 'explicit_definition',
         'basis': '论文内明确定义 Na0.67MnO2 家族即 sodium layered oxide (SLO)',
         'scope': 'within_paper',
         'evidence': [{'source_id': 'primary', 'paragraph_id': 'p1-abstract-p1',
                       'quote': 'We refer to the Na0.67MnO2 family as sodium layered oxide (SLO) throughout this work.'}]},
    ]
    # 单成员组会被判"无合并意义"，所以正例改为真实两成员：新增一个别名节点
    E2 = json.loads(json.dumps(E))
    E2.append({'entity_id': 'e20', 'name': 'SLO', 'type': 'material',
               'locator': {'source_id': 'primary', 'paragraph_id': 'p1-sec3-p1'},
               'quote': 'Capacity retention after humidity exposure dropped to 71 percent of the pristine baseline.',
               'certainty': 'direct'})
    # e20 的 quote 里没有 SLO 词面 -> 换一个真实含 SLO 的段落
    E2[-1]['locator']['paragraph_id'] = 'p1-abstract-p1'
    E2[-1]['quote'] = 'The pristine SLO delivers 182 mAh/g at 0.1 C between 2.0 and 4.2 V.'
    E2.append({'entity_id': 'e21', 'name': 'GNN', 'type': 'method',
               'locator': {'source_id': 'secondary', 'paragraph_id': 'p2-abstract-p1'},
               'quote': 'We benchmark graph neural network (GNN) models for molecular property prediction.',
               'certainty': 'direct'})
    json.dump(E2, open(os.path.join(HERE, 'entities.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    M = [
        {'canonical': 'e1', 'members': ['e1', 'e20'], 'basis_kind': 'explicit_definition',
         'basis': '第一篇明确定义：Na0.67MnO2 家族称为 sodium layered oxide (SLO)，SLO 为其缩写',
         'scope': 'within_paper',
         'evidence': [{'source_id': 'primary', 'paragraph_id': 'p1-abstract-p1',
                       'quote': 'We refer to the Na0.67MnO2 family as sodium layered oxide (SLO) throughout this work.'}]},
        {'canonical': 'e10', 'members': ['e10', 'e21'], 'basis_kind': 'explicit_definition',
         'basis': '第二篇明确定义：graph neural network 缩写为 GNN',
         'scope': 'within_paper',
         'evidence': [{'source_id': 'secondary', 'paragraph_id': 'p2-abstract-p1',
                       'quote': 'We benchmark graph neural network (GNN) models for molecular property prediction.'}]},
    ]
    json.dump(M, open(os.path.join(HERE, 'merges.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---------- 冲突登记（正例：跨篇同名 DFT 不得合并） ----------
    C = [
        {'entity_ids': ['e7', 'e17'], 'decision': 'keep_separate',
         'reason': '两篇都出现 density functional theory (DFT) 这一通用方法术语，'
                   '但第一篇用于计算 (003) 表面水吸附能，第二篇是 QM9 目标标签的参考值来源；'
                   '计算体系、泛函设置与用途均不同，通用术语重合不代表同一计算实例，不得合并',
         'evidence': [
             {'source_id': 'primary', 'paragraph_id': 'p1-sec2-p2',
              'quote': 'Density functional theory (DFT) was used to compute water adsorption energies on the (003) surface.'},
             {'source_id': 'secondary', 'paragraph_id': 'p2-sec2-p2',
              'quote': 'Density functional theory (DFT) reference values in QM9 provide the target labels.'},
         ]},
        {'entity_ids': ['e9', 'e13'], 'decision': 'keep_separate',
         'reason': '两篇都有 baseline 概念，但第一篇是 pristine 电化学容量基线（mAh/g），'
                   '第二篇是 descriptor 描述符模型 MAE 基线（eV）；'
                   '物理量、单位与实验条件完全不同，不得合成一个结论',
         'evidence': [
             {'source_id': 'primary', 'paragraph_id': 'p1-sec3-p1',
              'quote': 'Capacity retention after humidity exposure dropped to 71 percent of the pristine baseline.'},
             {'source_id': 'secondary', 'paragraph_id': 'p2-sec3-p1',
              'quote': 'which is lower than the descriptor baseline MAE of 0.071 eV.'},
         ]},
    ]
    json.dump(C, open(os.path.join(HERE, 'conflicts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---------- 查询（≥3 个，真实执行） ----------
    Q = [
        {'qid': 'q1', 'kind': 'neighbors', 'question': 'Al2O3 包覆与哪些指标/实体直接相连？',
         'params': {'entity_id': 'e2'}, 'expect_min': 1},
        {'qid': 'q2', 'kind': 'type_filter', 'question': '图谱中所有 causes 关系有哪些？',
         'params': {'relation': 'causes'}, 'expect_min': 1},
        {'qid': 'q3', 'kind': 'condition_filter',
         'question': '哪些结论限定在 scaffold split 条件下成立？',
         'params': {'condition_contains': 'scaffold'}, 'expect_min': 2},
        {'qid': 'q4', 'kind': 'path',
         'question': '残碱到容量保持率之间是否存在有证据的路径？',
         'params': {'src': 'e5', 'dst': 'e4'}, 'expect_min': 1},
        {'qid': 'q5', 'kind': 'evidence_lookup',
         'question': 'GNN 基准这一节点的原文定位在哪一段？',
         'params': {'entity_id': 'e10'}, 'expect_min': 1},
        {'qid': 'q6', 'kind': 'path',
         'question': '第一篇的 DFT 与第二篇的 QM9 数据集之间有无跨篇有证据路径？',
         'params': {'src': 'e7', 'dst': 'e12'}, 'expect_min': 0},
    ]
    json.dump(Q, open(os.path.join(HERE, 'queries.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---------- 坏例 ----------
    # 实体坏例：PDF 页码 / 常识补全 / 引文转述 / 缺 certainty / 段落错位
    EB = json.loads(json.dumps(E2))
    EB[0]['locator']['page'] = 3                       # 违反 JATS 口径
    EB[1]['name'] = 'graphene oxide'                   # 两篇都没出现 -> 常识补全
    EB[2]['quote'] = 'XRD patterns were collected at half hour intervals during the humidity test.'  # 转述
    EB[3]['certainty'] = ''                            # 缺证据强度
    EB[4]['locator']['paragraph_id'] = 'p1-sec1-p1'    # 段落错位（原文在 sec3-p1）
    EB[5]['locator']['paragraph_id'] = 'p1-sec9-p9'    # 段落不存在
    json.dump(EB, open(os.path.join(HERE, 'entities_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # 合并坏例：跨篇仅通用术语重合就合并 / 无依据 / 假跨篇 / 依据不可回查
    MB = json.loads(json.dumps(M))
    MB.append({'canonical': 'e7', 'members': ['e7', 'e17'],
               'basis_kind': 'surface_variant',
               'basis': '两篇都写了 DFT，词面一样', 'scope': 'cross_paper',
               'evidence': [{'source_id': 'primary', 'paragraph_id': 'p1-sec2-p2',
                             'quote': 'Density functional theory (DFT) was used to compute water adsorption energies on the (003) surface.'}]})
    MB.append({'canonical': 'e9', 'members': ['e9', 'e13'],
               'basis_kind': 'same_identifier', 'basis': '都是 baseline',
               'scope': 'cross_paper',
               'evidence': [{'source_id': 'secondary', 'paragraph_id': 'p2-sec3-p1',
                             'quote': 'which is lower than the descriptor baseline MAE of 0.071 eV.'}]})
    MB.append({'canonical': 'e4', 'members': ['e4', 'e14'], 'basis_kind': '',
               'basis': '', 'scope': 'cross_paper', 'evidence': []})
    json.dump(MB, open(os.path.join(HERE, 'merges_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # 假跨篇：同 DOI 两个 source_id
    json.dump({'papers': [
        {'source_id': 'primary', 'doi': P1_DOI},
        {'source_id': 'secondary', 'doi': P1_DOI},   # 故意同 DOI
    ]}, open(os.path.join(HERE, 'manifest_fake_cross.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)

    # 边坏例：共现当因果 / 跨篇无条件 / 证据 mismatch / inferred 无依据 / PDF 页码
    EDB = json.loads(json.dumps(ED))
    EDB[2]['evidence'][0]['quote'] = (
        'Sodium carbonate and sodium hydroxide were identified on the particle surface.')
    EDB[2]['relation'] = 'causes'   # 证据只有共现，无因果词
    EDB.append({'edge_id': 'rX1', 'head': 'e4', 'tail': 'e14', 'relation': 'improves',
                'condition': '', 'certainty': 'direct',
                'evidence': [{'source_id': 'primary', 'paragraph_id': 'p1-sec3-p1',
                              'quote': 'Capacity retention after humidity exposure dropped to 71 percent of the pristine baseline.'}]})
    EDB.append({'edge_id': 'rX2', 'head': 'e1', 'tail': 'e10', 'relation': 'uses',
                'condition': 'x', 'certainty': 'inferred',
                'evidence': [{'source_id': 'primary', 'paragraph_id': 'p1-sec3-p1',
                              'quote': 'This statement does not appear anywhere in the corpus at all.'}]})
    EDB.append({'edge_id': 'rX3', 'head': 'e3', 'tail': 'e4', 'relation': 'measures',
                'condition': 'y', 'certainty': 'direct',
                'evidence': [{'source_id': 'primary', 'paragraph_id': 'p1-sec2-p2',
                              'page': 5,
                              'quote': 'In situ humidity cycling XRD was recorded every 30 minutes during exposure.'}]})
    json.dump(EDB, open(os.path.join(HERE, 'edges_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # 查询坏例：只 2 个 + 含零结果
    QB = [
        {'qid': 'q1', 'kind': 'neighbors', 'question': '某不存在实体的邻居',
         'params': {'entity_id': 'e999'}, 'expect_min': 1},
        {'qid': 'q2', 'kind': 'type_filter', 'question': '所有 contradicts 关系',
         'params': {'relation': 'contradicts'}, 'expect_min': 1},
    ]
    json.dump(QB, open(os.path.join(HERE, 'queries_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # 增量坏例：既有编号消失
    BASE = json.loads(json.dumps(E2))
    BASE.append({'entity_id': 'e90', 'name': 'sodium layered oxide (SLO)', 'type': 'material',
                 'locator': {'source_id': 'primary', 'paragraph_id': 'p1-abstract-p1'},
                 'quote': 'The pristine SLO delivers 182 mAh/g at 0.1 C between 2.0 and 4.2 V.',
                 'certainty': 'direct'})
    json.dump(BASE, open(os.path.join(HERE, 'entities_baseline.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    print('demo corpus + graph built')
    for f in sorted(os.listdir(CORPUS)):
        print('  corpus/', f)
    print(f'  entities={len(E2)} edges={len(ED)} merges={len(M)} '
          f'conflicts={len(C)} queries={len(Q)}')


if __name__ == '__main__':
    write_corpus()
    write_graph()