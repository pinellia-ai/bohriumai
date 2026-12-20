#!/usr/bin/env python3
"""make_demo.py — product-arena-01-5a9928c1 文献翻译演示数据生成器。

四问口径：术语稳/段落全/关系准/可核验。演示自造科研文本（非正式案例答案）：
钙钛矿太阳能电池湿度稳定性论文，8 段（标题/摘要/正文×3/图注/结论/跨页段），
含术语（perovskite/Pyroptosis 无关，用 passivation/humidity）、缩写（PCE）、
数字单位（85%/25°C/1000 h）、化学式（CH3NH3PbI3）、文献引用（[12]）、
图表编号（Fig. 2）、否定（did not）、限定（only）、因果（because）、
让步（although）、指代（This/It）。跨页段 p6→p7 归并演示。
"""
import json
import os
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_a01_demo_')

PARAS = [
    {'para': 1, 'page': 1, 'role': 'title',
     'src': 'Humidity stability of perovskite solar cells with surface passivation'},
    {'para': 2, 'page': 1, 'role': 'abstract',
     'src': ('We report that surface passivation improved the humidity stability of perovskite solar '
             'cells. The power conversion efficiency (PCE) remained at 85% of its initial value after '
             '1000 h at 25°C and 60% relative humidity. Unpassivated devices did not survive 200 h.')},
    {'para': 3, 'page': 1, 'role': 'body',
     'src': ('Perovskite films of CH3NH3PbI3 were prepared as described in [12]. Although the '
             'passivation layer was only 5 nm thick, it blocked moisture ingress because the '
             'long alkyl chains formed a hydrophobic barrier.')},
    {'para': 4, 'page': 2, 'role': 'body',
     'src': ('This improvement was confirmed by XRD. It showed no PbI2 peak growth after aging, '
             'whereas the control films decomposed within 100 h (Fig. 2).')},
    {'para': 5, 'page': 2, 'role': 'caption',
     'src': 'Fig. 2. XRD patterns of passivated and control perovskite films after 1000 h aging.'},
    {'para': 6, 'page': 2, 'role': 'body',
     'src': ('The passivated perovskite devices retained 85% efficiency, and the mechanism is '
             'attributed to the hydrophobic barrier. However, the long-term outdoor stability')},
    {'para': 7, 'page': 3, 'role': 'body',
     'src': ('remains undetermined because field tests were not conducted in this study. '
             'These results suggest that passivation is necessary but not sufficient for '
             'commercial perovskite modules.')},
    {'para': 8, 'page': 3, 'role': 'conclusion',
     'src': ('In conclusion, surface passivation improved humidity stability of perovskite solar '
             'cells; PCE retention reached 85% after 1000 h. Outdoor durability was not verified.')},
]

TERMS = [
    {'en': 'perovskite', 'zh': '钙钛矿', 'first_seen': 'p1 para1', 'source': 'common_sense',
     'rejected_variants': ['钙钛矿型材料', '佩罗夫石']},
    {'en': 'passivation', 'zh': '钝化', 'first_seen': 'p1 para1', 'source': 'common_sense',
     'rejected_variants': ['表面改性', '活化处理']},
    {'en': 'PCE', 'zh': '光电转换效率（PCE）', 'first_seen': 'p1 para2', 'source': 'contextual',
     'rejected_variants': ['能量转化率']},
    {'en': 'humidity', 'zh': '湿度', 'first_seen': 'p1 para1', 'source': 'common_sense',
     'rejected_variants': ['潮湿']},
]

# 译文（跨页段 6+7 归并为 tgt para6；段号映射显式登记）
TGT = {
    1: '表面钝化钙钛矿太阳能电池的湿度稳定性',
    2: ('我们报道表面钝化改善了钙钛矿太阳能电池的湿度稳定性。光电转换效率（PCE）在 25°C、'
        '60% 相对湿度下经过 1000 h 后仍保持初始值的 85%。未钝化器件未能存活超过 200 h。'),
    3: ('CH3NH3PbI3 钙钛矿薄膜按文献 [12] 所述方法制备。虽然钝化层仅 5 nm 厚，'
        '但它阻挡了水分侵入，因为长烷基链形成了疏水屏障。'),
    4: ('这一改善由 XRD 证实。它显示老化后没有 PbI2 峰增长，'
        '而对照薄膜在 100 h 内分解（图 2）。'),
    5: '图 2. 钝化与对照钙钛矿薄膜老化 1000 h 后的 XRD 图谱。',
    6: ('钝化钙钛矿器件保持了 85% 效率，其机制归因于疏水屏障。然而，长期户外稳定性'
        '仍未确定，因为本研究未开展现场测试。这些结果表明钝化对商用钙钛矿组件'
        '是必要的但不是充分的。'),
    8: ('总之，表面钝化改善了钙钛矿太阳能电池的湿度稳定性；PCE 保持率在 1000 h 后'
        '达到 85%。户外耐久性未获验证。'),
}

NOTES = {
    1: '标题术语锁定：perovskite=钙钛矿、passivation=钝化、humidity=湿度（术语表 T1）',
    2: '缩写首现格式「光电转换效率（PCE）」；数字 85%/1000 h/25°C/60%/200 h 原样保留；did not→未能（否定保持）',
    3: '化学式 CH3NH3PbI3 原样；引用 [12] 保留；although→虽然（让步）、only→仅（限定）、because→因为（因果）',
    4: 'This→这一（先行词=前句改善）；It→它（先行词=XRD）；Fig. 2→图 2 编号对应；no PbI2→没有 PbI2（否定）',
    5: '图注随文对应：Fig. 2→图 2；1000 h 原样；perovskite 锁定钙钛矿',
    6: '跨页段 p2 para6 + p3 para7 归并（两端定位保留）；However→然而、because→因为、not conducted→未开展（否定）；necessary but not sufficient→必要但不充分（限定范围保持）',
    8: '结论段术语回查一致；85%/1000 h 原样；was not verified→未获验证（否定保持）',
}

RELATIONS = [
    {'para': 2, 'type': 'negation', 'ok': True, 'note': 'did not survive→未能存活'},
    {'para': 3, 'type': 'causality', 'ok': True, 'note': 'because→因为'},
    {'para': 4, 'type': 'reference', 'ok': True, 'antecedent': 'This=前句改善; It=XRD', 'note': '指代复核'},
    {'para': 4, 'type': 'number_unit', 'ok': True, 'note': '100 h 原样'},
    {'para': 6, 'type': 'negation', 'ok': True, 'note': 'not conducted→未开展; not sufficient→不充分'},
    {'para': 6, 'type': 'reference', 'ok': True, 'antecedent': 'These results=前句现场测试未开展的结论',
     'note': '跨页归并段指代复核'},
    {'para': 8, 'type': 'negation', 'ok': True, 'note': 'was not verified→未获验证'},
]


def build_good():
    bilingual = []
    pmap = []
    for p in PARAS:
        pn = p['para']
        if pn == 7:
            continue  # 归并到 6
        tp = 6 if pn in (6, 7) else pn
        sp = pn
        b = {'para': tp, 'src_para': sp, 'src': p['src'], 'tgt': TGT[tp],
             'translation_note': NOTES[tp], 'src_loc': {'page': p['page'], 'para': pn}}
        if pn == 6:
            b['src'] = PARAS[5]['src'] + ' ' + PARAS[6]['src']
            b['src_para'] = 6
        bilingual.append(b)
        pmap.append({'src_para': sp, 'tgt_para': tp})
    pmap[5] = {'src_para': 6, 'tgt_para': 6, 'merged_from': [6, 7],
               'src_loc_both_ends': {'start': {'page': 2, 'para': 6}, 'end': {'page': 3, 'para': 7}}}
    return {
        'case_id': 'demo-01-5a9928c1', 'task': 'literature_translation', 'status': 'success',
        'term_table': TERMS, 'bilingual': bilingual, 'paragraph_map': pmap,
        'relations_audit': RELATIONS,
        'term_check': {'terms': len(TERMS), 'consistent': len(TERMS), 'violations': []},
        'gaps': [], 'uncertainty_notes': ['跨页段 6+7 归并，两端定位保留'], 'changes': [],
    }


def main():
    if os.path.isdir(DEMO):
        shutil.rmtree(DEMO)  # 仅清理本脚本自建的演示目录
    os.makedirs(DEMO)
    case = {'case_id': 'demo-01-5a9928c1', 'target_language': 'zh',
            'paragraphs': PARAS,
            'scope_note': 'finite snapshot; demo text self-authored, not formal case answer'}
    good = build_good()
    with open(os.path.join(DEMO, 'case.json'), 'w', encoding='utf-8') as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(DEMO, 'translation_good.json'), 'w', encoding='utf-8') as fh:
        json.dump(good, fh, ensure_ascii=False, indent=1)

    # 坏例 1（术语侧）：译名不锁定+变体使用+首现位置错+缩写格式+来源未知
    bad_term = json.loads(json.dumps(good))
    bt = {t['en']: t for t in bad_term['term_table']}
    bt['perovskite']['first_seen'] = 'p2 para3'  # 非最早（para1 已出现）
    bt['PCE']['zh'] = '光电转换效率'  # 缩写首现无（PCE）格式
    bt['humidity']['source'] = 'guessed'  # 来源不受控
    b_by = {b['para']: b for b in bad_term['bilingual']}
    b_by[5]['tgt'] = '图 2. 钝化与对照钙钛矿型材料薄膜老化 1000 h 后的 XRD 图谱。'  # 变体
    b_by[8]['tgt'] = b_by[8]['tgt'].replace('钙钛矿', '佩罗夫石')  # 结论段变体
    with open(os.path.join(DEMO, 'term_bad.json'), 'w', encoding='utf-8') as fh:
        json.dump(bad_term, fh, ensure_ascii=False, indent=1)

    # 坏例 2（段落侧）：漏段+重段+src 非逐字+归并两端定位缺失+译法依据空
    bad_para = json.loads(json.dumps(good))
    bad_para['bilingual'] = [b for b in bad_para['bilingual'] if b['para'] != 5]  # 漏图注段
    dup = json.loads(json.dumps(bad_para['bilingual'][1]))
    bad_para['bilingual'].append(dup)  # 重段
    bp = {b['para']: b for b in bad_para['bilingual']}
    bp[2]['src'] = bp[2]['src'].replace('85%', '86%')  # 对照原文被改写
    bp[3]['translation_note'] = ''  # 译法依据空
    for m in bad_para['paragraph_map']:
        if m.get('merged_from'):
            m.pop('src_loc_both_ends')  # 归并两端定位缺失
    with open(os.path.join(DEMO, 'para_bad.json'), 'w', encoding='utf-8') as fh:
        json.dump(bad_para, fh, ensure_ascii=False, indent=1)

    # 坏例 3（关系侧）：数字改写+单位丢失+否定译丢+引用丢失+指代未登记+自报冲突
    bad_rel = json.loads(json.dumps(good))
    br = {b['para']: b for b in bad_rel['bilingual']}
    br[2]['tgt'] = br[2]['tgt'].replace('85%', '86%').replace('1000 h', '1000 小时')  # 数字改写+单位转写
    br[2]['tgt'] = br[2]['tgt'].replace('未能存活', '存活')  # 否定译丢
    br[3]['tgt'] = br[3]['tgt'].replace('[12]', '')  # 引用丢失
    br[4]['tgt'] = br[4]['tgt'].replace('没有 PbI2', '出现 PbI2')  # 否定译丢
    bad_rel['relations_audit'] = [r for r in bad_rel['relations_audit'] if r.get('type') != 'reference']
    # para2 自报 ok=true 但实测数字/否定失败 ⇒ self_report_conflict
    with open(os.path.join(DEMO, 'relation_bad.json'), 'w', encoding='utf-8') as fh:
        json.dump(bad_rel, fh, ensure_ascii=False, indent=1)

    with open(os.path.join(DEMO, 'case_empty.json'), 'w', encoding='utf-8') as fh:
        json.dump({'case_id': 'demo-empty', 'paragraphs': []}, fh)
    with open(os.path.join(DEMO, 'translation_empty.json'), 'w', encoding='utf-8') as fh:
        json.dump({'term_table': [], 'bilingual': []}, fh)
    with open(os.path.join(DEMO, 'broken.json'), 'w', encoding='utf-8') as fh:
        fh.write('{"term_table": [Infinity], ')

    print('demo files:', sorted(os.listdir(DEMO)))
    print('src_paras:', len(PARAS), 'terms:', len(TERMS),
          'bilingual:', len(good['bilingual']), 'relations:', len(RELATIONS))


if __name__ == '__main__':
    main()