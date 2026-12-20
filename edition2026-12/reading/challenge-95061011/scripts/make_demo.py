#!/usr/bin/env python3
"""make_demo.py — challenge-95061011 多文档比较与整合 本地演示数据生成器。

场景：同一研究问题（光催化降解染料废水）下 4 篇模拟论文的比较（明示合成，
非正式案例材料；修订 v2：public example remains synthetic，真实论文与目标值
仅评测期提供）。修订 v2 口径：读 comparison-workorder.json + 全部语料文档；
common-field 矩阵带 exact source_document_id + paragraph_id；量化综合前先过
task/metric/units/material/pollutant/budget 六维可比性检验；单篇摘要不满足
多文档比较；不可比/未报告条件全部保留；不同数据集/染料不得合并。

正例：4 篇文档（dA/dB 同条件可比；dC 染料不同不可比；dD 预算未报告），
六维条件格+指标格全部由脚本从段落文本真实截取（quote 逐字、value 真实在段），
可比性判定由脚本六维重抽生成，pooled_mean 从准入子集真实复算，冲突归因引
两边真实定位+差异点值。坏例按 document_id/field_id/pair 字典定位埋点。
"""
import hashlib
import json
import math
import os
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# SELFTEST_OUT 纪律：演示产物一律写临时/外部目录，不落包内
OUT_ROOT = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_950_demo_')
GOOD = os.path.join(OUT_ROOT, 'good')
BAD = os.path.join(OUT_ROOT, 'bad')
for d in (GOOD, BAD):
    if os.path.isdir(d):
        shutil.rmtree(d)  # 仅限本脚本自建的演示目录
    os.makedirs(d)

# ---------- 模拟语料（4 篇，段落文本为唯一事实源） ----------
DOCUMENTS = [
    {'document_id': 'dA', 'title': '模拟论文A：TiO2 光催化降解亚甲基蓝（合成演示）',
     'paragraphs': [
         {'paragraph_id': 'p1', 'text': '任务：光催化降解染料废水。材料：TiO2 P25。污染物：亚甲基蓝。预算：光照 120 min。指标：降解率，单位 %。'},
         {'paragraph_id': 'p2', 'text': '结果：120 min 降解率达到 92.5 %，数据集为合成染料废水批次 MB-2024。'},
         {'paragraph_id': 'p3', 'text': '结论：TiO2 P25 在 120 min 内对亚甲基蓝实现高效降解。'},
     ]},
    {'document_id': 'dB', 'title': '模拟论文B：TiO2 P25 降解亚甲基蓝对照研究（合成演示）',
     'paragraphs': [
         {'paragraph_id': 'p1', 'text': '任务：光催化降解染料废水。材料：TiO2 P25。污染物：亚甲基蓝。预算：光照 120 min。指标：降解率，单位 %。'},
         {'paragraph_id': 'p2', 'text': '结果：120 min 降解率为 88.1 %，数据集为合成染料废水批次 MB-2024。'},
         {'paragraph_id': 'p3', 'text': '结论：TiO2 P25 对亚甲基蓝降解有效，但效率低于文献最优值。'},
     ]},
    {'document_id': 'dC', 'title': '模拟论文C：ZnO 降解罗丹明B（合成演示，染料不同）',
     'paragraphs': [
         {'paragraph_id': 'p1', 'text': '任务：光催化降解染料废水。材料：ZnO。污染物：罗丹明B。预算：光照 120 min。指标：降解率，单位 %。'},
         {'paragraph_id': 'p2', 'text': '结果：120 min 降解率为 95.3 %，数据集为合成染料废水批次 RB-2023。'},
         {'paragraph_id': 'p3', 'text': '结论：ZnO 对罗丹明B降解效率高于多数 TiO2 体系。'},
     ]},
    {'document_id': 'dD', 'title': '模拟论文D：TiO2 降解亚甲基蓝（合成演示，预算未报告）',
     'paragraphs': [
         {'paragraph_id': 'p1', 'text': '任务：光催化降解染料废水。材料：TiO2 P25。污染物：亚甲基蓝。预算：未报告。指标：降解率，单位 %。'},
         {'paragraph_id': 'p2', 'text': '结果：降解率为 90.0 %，数据集为合成染料废水批次 MB-2024，光照时长未报告。'},
         {'paragraph_id': 'p3', 'text': '结论：TiO2 P25 对亚甲基蓝有降解效果，实验时长细节缺失。'},
     ]},
]

DIMS = ('task', 'metric', 'units', 'material', 'pollutant', 'budget')
COND_VALUES = {
    'dA': {'task': '光催化降解', 'metric': '降解率', 'units': '%', 'material': 'TiO2 P25', 'pollutant': '亚甲基蓝', 'budget': '120 min'},
    'dB': {'task': '光催化降解', 'metric': '降解率', 'units': '%', 'material': 'TiO2 P25', 'pollutant': '亚甲基蓝', 'budget': '120 min'},
    'dC': {'task': '光催化降解', 'metric': '降解率', 'units': '%', 'material': 'ZnO', 'pollutant': '罗丹明B', 'budget': '120 min'},
    'dD': {'task': '光催化降解', 'metric': '降解率', 'units': '%', 'material': 'TiO2 P25', 'pollutant': '亚甲基蓝', 'budget': '未报告'},
}
METRIC_VALUES = {'dA': '92.5', 'dB': '88.1', 'dC': '95.3', 'dD': '90.0'}


def para_text(did, pid):
    for d in DOCUMENTS:
        if d['document_id'] == did:
            for p in d['paragraphs']:
                if p['paragraph_id'] == pid:
                    return p['text']
    raise KeyError(f'{did}/{pid}')


def jdump(obj, path):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=True)


def build_case(root):
    corpus = {'documents': DOCUMENTS}
    jdump(corpus, os.path.join(root, 'corpus.json'))

    workorder = {
        'workorder_id': 'WO-95061011-demo',
        'research_question': '光催化降解染料废水的效率比较（演示合成问题）',
        'document_ids': ['dA', 'dB', 'dC', 'dD'],
        'required_field_ids': ['cond_task', 'cond_metric', 'cond_units', 'cond_material',
                               'cond_pollutant', 'cond_budget', 'f_degradation'],
        'condition_field_map': {dim: f'cond_{dim}' for dim in DIMS},
        'required_pairs': [['dA', 'dB'], ['dA', 'dC'], ['dA', 'dD'], ['dB', 'dC'], ['dB', 'dD'], ['dC', 'dD']],
        'hard_bounds': ['量化综合前先过六维可比性检验', '单篇摘要不满足多文档比较',
                        '不可比/未报告条件全部保留', '不同数据集/染料不得合并'],
    }
    jdump(workorder, os.path.join(root, 'comparison-workorder.json'))

    schema = {'fields': [
        {'field_id': f'cond_{dim}', 'name': f'条件:{dim}', 'rule': '从方法段逐字抽取',
         'requires_unit': False, 'requires_dataset': False, 'requires_metric': False}
        for dim in DIMS
    ] + [
        {'field_id': 'f_degradation', 'name': '降解率', 'rule': '结果段报告的主指标值',
         'requires_unit': True, 'requires_dataset': True, 'requires_metric': True,
         'allowed_units': ['%']},
    ]}
    jdump(schema, os.path.join(root, 'field_schema.json'))

    # 矩阵格：quote 由脚本从段落真实截取，value 真实在段（assert 自检）
    cells = []
    for did in sorted(COND_VALUES):
        t1 = para_text(did, 'p1')
        for dim in DIMS:
            v = COND_VALUES[did][dim]
            assert v in t1, f'条件值不在段内 {did}/{dim}/{v}'
            # quote 截取含该值的最小片段（脚本真实截取）
            i = t1.index(v)
            quote = t1[max(0, i - 6):i + len(v) + 2]
            cells.append({'source_document_id': did, 'field_id': f'cond_{dim}',
                          'paragraph_id': 'p1', 'value': v, 'quote': quote})
        t2 = para_text(did, 'p2')
        mv = METRIC_VALUES[did]
        assert mv in t2, f'指标值不在段内 {did}/{mv}'
        i = t2.index(mv)
        quote = t2[max(0, i - 8):i + len(mv) + 3]
        cells.append({'source_document_id': did, 'field_id': 'f_degradation',
                      'paragraph_id': 'p2', 'value': mv, 'quote': quote,
                      'unit': '%', 'dataset': 'MB-2024' if did != 'dC' else 'RB-2023',
                      'metric': '降解率'})
    # dD 预算未报告格显式登记
    for c in cells:
        if c['source_document_id'] == 'dD' and c['field_id'] == 'cond_budget':
            c['unreported'] = True
            c['unreported_reason'] = '原文 p1 明示「预算：未报告」，p2 光照时长未报告'
    matrix = {'cells': cells}
    jdump(matrix, os.path.join(root, 'matrix.json'))

    # 可比性判定：脚本六维重抽生成（与审计器同口径）
    def pair_verdict(a, b):
        mismatch, unreported = [], []
        for dim in DIMS:
            va, vb = COND_VALUES[a][dim], COND_VALUES[b][dim]
            if va == '未报告' or vb == '未报告':
                unreported.append(dim)
            elif va != vb:
                mismatch.append(dim)
        if unreported:
            return 'unreported', mismatch, unreported
        if mismatch:
            return 'noncomparable', mismatch, unreported
        return 'comparable', mismatch, unreported

    pairs = []
    docs = sorted(COND_VALUES)
    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            a, b = docs[i], docs[j]
            v, mm, ur = pair_verdict(a, b)
            p = {'doc_a': a, 'doc_b': b, 'verdict': v}
            if v != 'comparable':
                p['reason_dims'] = sorted(set(mm + ur))
                p['note'] = f'差异维度 {sorted(set(mm + ur))}：' + \
                    '；'.join(f'{d}: {COND_VALUES[a][d]} vs {COND_VALUES[b][d]}' for d in sorted(set(mm + ur)))
            pairs.append(p)
    retained = [{'doc_a': p['doc_a'], 'doc_b': p['doc_b']} for p in pairs if p['verdict'] != 'comparable']
    comp = {'pairs': pairs, 'retained_noncomparable': retained}
    jdump(comp, os.path.join(root, 'comparability.json'))

    # 量化综合：仅 dA/dB 准入（六维全同），pooled_mean 脚本真实复算
    vals = [float(METRIC_VALUES['dA']), float(METRIC_VALUES['dB'])]
    pooled = math.fsum(vals) / len(vals)
    syn = {'items': [
        {'synthesis_id': 'SYN1', 'kind': 'pooled_mean', 'members': ['dA', 'dB'],
         'metric_field_id': 'f_degradation', 'value': round(pooled, 6),
         'gate_basis': 'comparability.json dA/dB verdict=comparable（六维全同）'},
        {'synthesis_id': 'SYN2', 'kind': 'qualitative_only', 'members': ['dA', 'dC'],
         'note': '染料不同（亚甲基蓝 vs 罗丹明B），仅定性比较，不合并数值'},
    ]}
    jdump(syn, os.path.join(root, 'synthesis.json'))

    # 一致性判定：dA/dB 可比对→partial（方向一致强度不同，归因 condition 光照批次差异？
    # 六维全同则差异归因 sample：数据集批次同为 MB-2024 但样本不同——演示用 sample 归因，
    # 差异点值引两边 p2 真实数值）
    def ev(did, pid, quote_len=20):
        t = para_text(did, pid)
        return {'document_id': did, 'paragraph_id': pid, 'quote': t[:quote_len]}

    cons_pairs = [
        {'doc_a': 'dA', 'doc_b': 'dB', 'verdict': 'partial', 'scope': 'within_condition',
         'attributions': [
             {'class': 'sample',
              'evidence_a': ev('dA', 'p2'), 'evidence_b': ev('dB', 'p2'),
              'diff_value_a': '92.5', 'diff_value_b': '88.1',
              'note': '同条件同样本批次口径下两研究样本制备差异导致 4.4 个百分点差距（演示归因）'}],
         },
        {'doc_a': 'dA', 'doc_b': 'dC', 'verdict': 'conflict', 'scope': 'qualitative_only',
         'attributions': [
             {'class': 'condition',
              'evidence_a': ev('dA', 'p1'), 'evidence_b': ev('dC', 'p1'),
              'diff_value_a': '亚甲基蓝', 'diff_value_b': '罗丹明B',
              'note': '染料不同（条件差异），dC 声称优于 TiO2 体系不可与 dA 直比'}],
         },
        {'doc_a': 'dA', 'doc_b': 'dD', 'verdict': 'partial', 'scope': 'within_condition',
         'attributions': [
             {'class': 'condition',
              'evidence_a': ev('dA', 'p1'), 'evidence_b': ev('dD', 'p1'),
              'diff_value_a': '120 min', 'diff_value_b': '未报告',
              'note': 'dD 光照预算未报告，仅条件内定性比较'}],
         },
    ]
    # 其余对（dB/dC, dB/dD, dC/dD）不可比→定性登记
    for a, b, cls, dva, dvb in [
        ('dB', 'dC', 'condition', '亚甲基蓝', '罗丹明B'),
        ('dB', 'dD', 'condition', '120 min', '未报告'),
        ('dC', 'dD', 'condition', '罗丹明B', '亚甲基蓝'),
    ]:
        cons_pairs.append({'doc_a': a, 'doc_b': b, 'verdict': 'conflict' if b == 'dC' or a == 'dC' else 'partial',
                           'scope': 'qualitative_only' if 'dC' in (a, b) else 'within_condition',
                           'attributions': [{'class': cls, 'evidence_a': ev(a, 'p1'), 'evidence_b': ev(b, 'p1'),
                                             'diff_value_a': dva, 'diff_value_b': dvb,
                                             'note': f'条件差异 {dva} vs {dvb}（演示归因）'}]})
    cons = {'pairs': cons_pairs}
    jdump(cons, os.path.join(root, 'consistency.json'))

    # 整合报告：结论回链矩阵格/一致性判定；不可比/未报告计数脚本重抽
    nc_count = sum(1 for p in pairs if p['verdict'] != 'comparable')
    ur_count = sum(1 for c in cells if c.get('unreported'))
    report = {
        'findings': [
            {'finding_id': 'F1', 'text': '同条件下 dA 降解率高于 dB（92.5% vs 88.1%），归因样本差异',
             'refs': [{'type': 'cell', 'document_id': 'dA', 'field_id': 'f_degradation'},
                      {'type': 'cell', 'document_id': 'dB', 'field_id': 'f_degradation'},
                      {'type': 'consistency', 'doc_a': 'dA', 'doc_b': 'dB'}]},
            {'finding_id': 'F2', 'text': 'dC 染料不同不可与 dA/dB 合并数值，仅定性比较',
             'refs': [{'type': 'consistency', 'doc_a': 'dA', 'doc_b': 'dC'}]},
            {'finding_id': 'F3', 'text': 'dD 预算未报告，保留未报告条件不剔除',
             'refs': [{'type': 'cell', 'document_id': 'dD', 'field_id': 'cond_budget'}]},
        ],
        'noncomparable_retained_count': nc_count,
        'unreported_cells_count': ur_count,
        'pooled_mean_dA_dB': round(pooled, 6),
    }
    jdump(report, os.path.join(root, 'integration_report.json'))
    return root


def make_bad(root):
    build_case(root)
    # 各器坏例输入隔离：M 坏例只写 matrix_bad.json（保留完整 matrix.json 供 C/A），
    # 避免删格埋点让 C 器条件格整体缺失掩盖可比性/准入/合并判据。
    # M 坏例：幻影段落+引文非逐字+值不在段+单篇化+口径缺失+未报告填假值
    mx = json.load(open(os.path.join(root, 'matrix.json'), encoding='utf-8'))
    for c in mx['cells']:
        if c['source_document_id'] == 'dA' and c['field_id'] == 'f_degradation':
            c['paragraph_id'] = 'p99'  # 幻影段落
        if c['source_document_id'] == 'dB' and c['field_id'] == 'cond_material':
            c['quote'] = '这段引文原文没有（改写）'
        if c['source_document_id'] == 'dC' and c['field_id'] == 'f_degradation':
            c['value'] = '99.9'  # 值不在段
            c['unit'] = ''  # 口径缺失
        if c['source_document_id'] == 'dD' and c['field_id'] == 'cond_budget':
            c['value'] = '120 min'  # 未报告填假值
            c['unreported'] = False
    mx['cells'] = [c for c in mx['cells'] if c['source_document_id'] in ('dA', 'dB')]  # 单篇化（删 required docs）
    jdump(mx, os.path.join(root, 'matrix_bad.json'))

    # C 坏例：可比性自报不符+不可比未保留+量化综合准入违规+合并不同染料+综合值虚报
    comp = json.load(open(os.path.join(root, 'comparability.json'), encoding='utf-8'))
    for p in comp['pairs']:
        if p['doc_a'] == 'dA' and p['doc_b'] == 'dC':
            p['verdict'] = 'comparable'  # 染料不同自报可比
            p.pop('reason_dims', None)
            p.pop('note', None)
    comp['retained_noncomparable'] = []  # 不可比未保留
    jdump(comp, os.path.join(root, 'comparability.json'))
    syn = json.load(open(os.path.join(root, 'synthesis.json'), encoding='utf-8'))
    syn['items'][0]['members'] = ['dA', 'dC']  # 准入违规+合并不同染料
    syn['items'][0]['value'] = 99.9  # 综合值虚报
    syn['items'][0]['gate_basis'] = ''
    jdump(syn, os.path.join(root, 'synthesis.json'))

    # A 坏例：冲突无归因+归因幻影定位+差异值不在源+报告结论无回链+不可比计数虚报
    cons = json.load(open(os.path.join(root, 'consistency.json'), encoding='utf-8'))
    for e in cons['pairs']:
        if e['doc_a'] == 'dA' and e['doc_b'] == 'dC':
            e['attributions'] = []  # 冲突无归因
        if e['doc_a'] == 'dA' and e['doc_b'] == 'dB':
            e['attributions'][0]['evidence_b'] = {'document_id': 'dB', 'paragraph_id': 'p99', 'quote': 'x'}
            e['attributions'][0]['diff_value_b'] = '77.7'  # 不在源
    jdump(cons, os.path.join(root, 'consistency.json'))
    rp = json.load(open(os.path.join(root, 'integration_report.json'), encoding='utf-8'))
    rp['findings'][0]['refs'] = []  # 结论无回链
    rp['noncomparable_retained_count'] = 0  # 计数虚报
    jdump(rp, os.path.join(root, 'integration_report.json'))


if __name__ == '__main__':
    build_case(GOOD)
    make_bad(BAD)
    print(f'demo built: good={GOOD} bad={BAD}')
    print(f'docs=4 cells={len(json.load(open(os.path.join(GOOD, "matrix.json"), encoding="utf-8"))["cells"])} '
          f'(synthetic demo, NOT formal case; real papers supplied only during evaluation)')
