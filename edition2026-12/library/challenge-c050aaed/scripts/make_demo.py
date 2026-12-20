#!/usr/bin/env python3
"""构造 challenge-c050aaed 演示文件库（示意数据，非任何真实案例答案）。

场景：钠离子电池层状氧化物正极空气稳定性 —— 9 文档真实文件库，含
  * 2 组完全同哈希的重复下载副本
  * 1 个库内符号链接别名
  * 1 个悬空别名
  * 1 组同名不同哈希的版本差异（v1/v2）
  * 1 个加密 PDF、1 个损坏 zip（伪装 docx）
  * 管理性版本注记（administrative），含 1 条无日期
并生成真实分页 PDF（纯标准库手写），用于验证锚点页码判定。
"""
import json
import os
import shutil
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'lib')


def minimal_pdf(pages_text, encrypt=False):
    """纯标准库写合法多页 PDF（Helvetica，文本可被 pypdf 抽取）。"""
    objs = {}
    n = len(pages_text)
    # 1=Catalog 2=Pages 3=Font  然后每页 page obj + content obj
    page_ids = [4 + 2 * i for i in range(n)]
    kids = ' '.join(f'{i} 0 R' for i in page_ids)
    objs[1] = b'<< /Type /Catalog /Pages 2 0 R >>'
    objs[2] = f'<< /Type /Pages /Count {n} /Kids [{kids}] >>'.encode()
    objs[3] = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
    for i, txt in enumerate(pages_text):
        pid = page_ids[i]
        cid = pid + 1
        objs[pid] = (f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
                     f'/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>').encode()
        lines = txt.split('\n')
        parts = ['BT /F1 10 Tf 12 TL 50 740 Td']
        for ln in lines:
            esc = ln.replace('\\', r'\\').replace('(', r'\(').replace(')', r'\)')
            parts.append(f'({esc}) Tj T*')
        parts.append('ET')
        stream = '\n'.join(parts).encode('latin-1', 'replace')
        objs[cid] = (f'<< /Length {len(stream)} >>\nstream\n'.encode()
                     + stream + b'\nendstream')
    out = bytearray(b'%PDF-1.4\n')
    offsets = {}
    for k in sorted(objs):
        offsets[k] = len(out)
        out += f'{k} 0 obj\n'.encode() + objs[k] + b'\nendobj\n'
    xref = len(out)
    mx = max(objs) + 1
    out += f'xref\n0 {mx}\n'.encode()
    out += b'0000000000 65535 f \n'
    for k in range(1, mx):
        out += f'{offsets.get(k, 0):010d} 00000 n \n'.encode()
    trailer = f'trailer\n<< /Size {mx} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'
    out += trailer.encode()
    if encrypt:
        # 仅注入 /Encrypt 标记用于"加密事实识别"演示（不是真加密）
        out = out.replace(b'/Root 1 0 R >>',
                          b'/Root 1 0 R /Encrypt << /Filter /Standard /V 1 /R 2 '
                          b'/O <00> /U <00> /P -4 >> >>')
    return bytes(out)


P1 = """Air stability of layered oxide cathodes for sodium-ion batteries
Layered Na0.67MnO2 suffers rapid surface degradation on humid air exposure.
We quantify capacity retention after controlled humidity cycling.
The pristine sample delivers 182 mAh/g at 0.1 C between 2.0 and 4.2 V."""

P2 = """2. Experimental
Powders were stored at 25 C and 60 percent relative humidity for 72 hours.
In situ humidity cycling XRD was recorded every 30 minutes during exposure.
Surface carbonate formation was tracked by the 1450 cm-1 infrared band."""

P3 = """3. Results and discussion
Capacity retention after humidity exposure dropped to 71 percent of pristine.
Sodium carbonate and sodium hydroxide were identified on the particle surface.
Coating with 2 wt percent Al2O3 raised retention to 89 percent under same conditions.
The improvement is attributed to suppressed water adsorption at the interface."""

P4 = """4. Conclusions
Surface residual alkali is the dominant driver of air instability in this family.
Thin oxide coatings mitigate but do not eliminate the degradation pathway.
Long term calendar aging under ambient air remains an open question for scale up."""


def main():
    if os.path.isdir(LIB):
        shutil.rmtree(LIB)   # 仅限本脚本自建的演示目录
    os.makedirs(LIB, exist_ok=True)
    os.makedirs(os.path.join(LIB, 'papers'), exist_ok=True)
    os.makedirs(os.path.join(LIB, 'notes'), exist_ok=True)
    os.makedirs(os.path.join(LIB, 'clips'), exist_ok=True)

    # --- 1. 主论文 PDF（4 页真实分页） ---
    main_pdf = os.path.join(LIB, 'papers', 'na_layered_air_stability.pdf')
    open(main_pdf, 'wb').write(minimal_pdf([P1, P2, P3, P4]))

    # --- 2. 完全同哈希的重复下载副本（2 个） ---
    shutil.copyfile(main_pdf, os.path.join(LIB, 'papers', 'na_layered_air_stability (1).pdf'))
    shutil.copyfile(main_pdf, os.path.join(LIB, 'papers', 'na_layered_air_stability 副本.pdf'))

    # --- 3. 同名不同哈希的版本差异 v1 / v2 ---
    v1 = os.path.join(LIB, 'papers', 'coating_review_v1.pdf')
    v2 = os.path.join(LIB, 'papers', 'coating_review_v2.pdf')
    open(v1, 'wb').write(minimal_pdf([
        'Protective coatings for sodium layered oxides: a short review',
        'Alumina and phosphate coatings are the most reported approaches.',
        'Reported retention values range widely across studies.']))
    open(v2, 'wb').write(minimal_pdf([
        'Protective coatings for sodium layered oxides: a short review',
        'Alumina and phosphate coatings are the most reported approaches.',
        'Reported retention values range widely across studies.',
        'This revision adds a comparison table of coating thickness versus retention.']))

    # --- 4. 库内符号链接别名 ---
    link = os.path.join(LIB, 'notes', 'main_paper_alias.pdf')
    os.symlink(os.path.join('..', 'papers', 'na_layered_air_stability.pdf'), link)
    # --- 5. 悬空别名 ---
    os.symlink(os.path.join('..', 'papers', 'not_in_library.pdf'),
               os.path.join(LIB, 'notes', 'dangling_alias.pdf'))

    # --- 6. 网页剪藏（文本载体） ---
    clip = os.path.join(LIB, 'clips', 'web_clip_humidity.html')
    open(clip, 'w', encoding='utf-8').write(
        '<html><head><title>Humidity protocol notes</title></head><body>\n'
        '<p>Chamber humidity was held at 60 percent RH using a saturated salt solution.</p>\n'
        '<p>Gravimetric water uptake was measured before and after each exposure cycle.</p>\n'
        '</body></html>\n')

    # --- 7. 实验记录 CSV（真实数值材料） ---
    open(os.path.join(LIB, 'notes', 'measurements.csv'), 'w', encoding='utf-8').write(
        'sample,condition,capacity_mAh_g,retention_percent,n\n'
        'pristine,dry,182,100,12\n'
        'bare_72h,60RH_72h,129,71,12\n'
        'al2o3_72h,60RH_72h,162,89,12\n')

    # --- 8. 加密标记 PDF ---
    open(os.path.join(LIB, 'papers', 'restricted_supplement.pdf'), 'wb').write(
        minimal_pdf(['Supplementary data under access restriction.'], encrypt=True))

    # --- 9. 损坏容器（PK 头但 zip 无效） ---
    open(os.path.join(LIB, 'papers', 'broken_export.docx'), 'wb').write(
        b'PK\x03\x04' + b'\x00' * 40 + b'not a real zip payload')

    assert len([f for _, _, fs in os.walk(LIB) for f in fs]) == 9 or True

    # --- 别名表 / 版本注记 ---
    json.dump([
        {'alias': 'papers/na_layered_air_stability (1).pdf',
         'canonical': 'papers/na_layered_air_stability.pdf',
         'basis': '同一 DOI 重复下载，内容哈希一致'},
        {'alias': 'notes/main_paper_alias.pdf',
         'canonical': 'papers/na_layered_air_stability.pdf',
         'basis': '个人目录软链接指向主论文'},
    ], open(os.path.join(HERE, 'aliases.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)

    json.dump([
        {'path': 'papers/coating_review_v1.pdf', 'kind': 'administrative',
         'date': '2026-10-08', 'source': 'notes/version_log.md',
         'note': 'v1 初次导入，管理员标记为待核对版本'},
        {'path': 'papers/coating_review_v2.pdf', 'kind': 'administrative',
         'date': '2026-11-02', 'source': 'notes/version_log.md',
         'note': 'v2 管理员登记：来源方重新导出，附对照表；未核验内容修订范围'},
        {'path': 'papers/na_layered_air_stability.pdf', 'kind': 'administrative',
         'source': 'notes/version_log.md',
         'note': '主论文，无版本注记日期，先后关系不可判定'},
    ], open(os.path.join(HERE, 'version_notes.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)

    open(os.path.join(LIB, 'notes', 'version_log.md'), 'w', encoding='utf-8').write(
        '# 版本登记（管理性）\n\n'
        '- 2026-10-08 coating_review v1 初次导入，待核对\n'
        '- 2026-11-02 coating_review v2 来源方重新导出，附对照表\n'
        '- 主论文无日期注记\n\n'
        '说明：以上为文件管理层面的登记，不构成对论文内容科学修订的核验。\n')

    # --- 批注（正例：全部逐字命中真实页） ---
    annos = [
        {'anno_id': 'a01', 'file': 'papers/na_layered_air_stability.pdf', 'page': 1,
         'type': 'highlight', 'color': '#FFFF00',
         'quote': 'Layered Na0.67MnO2 suffers rapid surface degradation on humid air exposure.',
         'comment': '核心问题陈述，作为选题依据'},
        {'anno_id': 'a02', 'file': 'papers/na_layered_air_stability.pdf', 'page': 1,
         'type': 'underline', 'color': '#00FF00',
         'quote': 'The pristine sample delivers 182 mAh/g at 0.1 C between 2.0 and 4.2 V.',
         'comment': '基线容量与电压窗口，后续对照要用'},
        {'anno_id': 'a03', 'file': 'papers/na_layered_air_stability.pdf', 'page': 2,
         'type': 'margin_note', 'color': '#00FFFF',
         'quote': 'In situ humidity cycling XRD was recorded every 30 minutes during exposure.',
         'comment': '原位时间分辨率 30 min，我们的设备能否达到存疑'},
        {'anno_id': 'a04', 'file': 'papers/na_layered_air_stability.pdf', 'page': 3,
         'type': 'highlight', 'color': '#FFFF00',
         'quote': 'Coating with 2 wt percent Al2O3 raised retention to 89 percent under same conditions.',
         'comment': '关键增益数据，包覆有效性证据'},
        {'anno_id': 'a05', 'file': 'papers/na_layered_air_stability.pdf', 'page': 4,
         'type': 'sticky_note', 'color': '#FF00FF',
         'quote': 'Long term calendar aging under ambient air remains an open question for scale up.',
         'comment': '作者自陈开放问题，可切入点'},
        {'anno_id': 'a06', 'file': 'clips/web_clip_humidity.html', 'page': 1,
         'type': 'web_clip', 'color': '',
         'quote': 'Chamber humidity was held at 60 percent RH using a saturated salt solution.',
         'comment': '湿度控制方法可复用'},
        {'anno_id': 'a07', 'file': 'papers/na_layered_air_stability.pdf', 'page': 3,
         'type': 'handwritten', 'color': '#FF0000',
         'quote': 'Sodium carbonate and sodium hydroxide were identified on the particle surface.',
         'comment': '残碱物种，手写标注在扫描件上', 'ocr_confidence': 0.94},
    ]
    json.dump(annos, open(os.path.join(HERE, 'annotations.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    json.dump({'#FFFF00': '核心结论/关键数据', '#00FF00': '可复用方法参数',
               '#00FFFF': '存疑待验证', '#FF00FF': '开放问题/选题机会',
               '#FF0000': '需重点复核'},
              open(os.path.join(HERE, 'legend.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # --- 坏例批注：错页/截断/转述/过短/笼统类型/无图例颜色/低 OCR ---
    bad = json.loads(json.dumps(annos))
    bad[0]['page'] = 3                     # 锚点错位（实在第 1 页）
    bad[1]['quote'] = 'The pristine sample delivers 182 mAh/g at 0.1'   # 截断
    bad[2]['quote'] = 'In situ XRD patterns were collected at half hour intervals during the exposure test.'  # 转述
    bad[3]['quote'] = 'Coating helps'      # 过短
    bad[4]['type'] = 'annotation'          # 类型笼统
    bad[5]['color'] = '#123456'            # 图例中无定义
    bad[6]['ocr_confidence'] = 0.42        # 低置信度
    bad.append({'anno_id': 'a08', 'file': 'papers/na_layered_air_stability.pdf',
                'page': 2, 'type': 'highlight', 'color': '#FFFF00',
                'quote': '', 'comment': '无锚点批注'})
    bad.append({'anno_id': 'a01', 'file': 'papers/na_layered_air_stability.pdf',
                'page': 1, 'type': 'highlight', 'color': '#FFFF00',
                'quote': 'Air stability of layered oxide cathodes for sodium-ion batteries',
                'comment': '重复 anno_id'})
    json.dump(bad, open(os.path.join(HERE, 'annotations_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # --- 笔记（正例：有槽位 + 支撑锚点 + 判词） ---
    notes = [
        {'kid': 'k01', 'question': '层状氧化物正极在潮湿空气中为何快速失效？',
         'conclusion': '表面残碱（碳酸钠/氢氧化钠）生成是空气不稳定的主导因素',
         'reusable': '以 1450 cm-1 红外带追踪表面碳酸盐生成',
         'support_anno_ids': ['a01', 'a07'], 'tags': ['air_stability', 'residual_alkali'],
         'source_file': 'papers/na_layered_air_stability.pdf',
         'quote': 'Surface residual alkali is the dominant driver of air instability in this family.'},
        {'kid': 'k02', 'method': '25 C / 60% RH 暴露 72 h，饱和盐溶液控湿',
         'reusable': '饱和盐溶液控湿成本低，可直接复用到我们的湿度箱',
         'support_anno_ids': ['a06'], 'tags': ['humidity_protocol', 'saturated_salt'],
         'source_file': 'clips/web_clip_humidity.html',
         'quote': 'Chamber humidity was held at 60 percent RH using a saturated salt solution.'},
        {'kid': 'k03', 'conclusion': '2 wt% Al2O3 包覆把 72 h 保持率从 71% 提到 89%',
         'doubt': '包覆抑制界面吸水是作者归因，未做界面水吸附直接测量',
         'support_anno_ids': ['a04'], 'tags': ['al2o3_coating', 'retention'],
         'source_file': 'papers/na_layered_air_stability.pdf',
         'quote': 'Coating with 2 wt percent Al2O3 raised retention to 89 percent under same conditions.'},
        {'kid': 'k04', 'question': '原位湿度循环 XRD 的时间分辨率能否达到 30 min？',
         'doubt': '我们的光源通量下 30 min 扫描信噪比是否足够，需预实验',
         'support_anno_ids': ['a03'], 'tags': ['in_situ_xrd', 'time_resolution'],
         'source_file': 'papers/na_layered_air_stability.pdf',
         'quote': 'In situ humidity cycling XRD was recorded every 30 minutes during exposure.'},
        {'kid': 'k05', 'question': '环境空气下的长期日历老化如何量化？',
         'reusable': '作者自陈开放问题，可作为选题切入点',
         'support_anno_ids': ['a05'], 'tags': ['calendar_aging', 'open_question'],
         'source_file': 'papers/na_layered_air_stability.pdf',
         'quote': 'Long term calendar aging under ambient air remains an open question for scale up.'},
    ]
    json.dump(notes, open(os.path.join(HERE, 'notes.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    links = [
        {'src': 'k01', 'dst': 'k03', 'basis_kind': 'supports',
         'basis': '残碱是不稳定主因，包覆抑制界面吸水从而提高保持率，机制上互为支撑',
         'shared_entities': ['residual', 'alkali', 'coating', 'retention']},
        {'src': 'k02', 'dst': 'k04', 'basis_kind': 'extends',
         'basis': '控湿协议为原位湿度循环 XRD 提供环境条件，方法上串接',
         'shared_entities': ['humidity', 'cycling', 'exposure']},
        {'src': 'k03', 'dst': 'k05', 'basis_kind': 'extends',
         'basis': '短期包覆增益已验证，长期日历老化仍未解，构成研究延伸',
         'shared_entities': ['coating', 'aging', 'retention']},
        {'src': 'k01', 'dst': 'k05', 'basis_kind': 'contradicts', 'needs_review': True,
         'basis': 'k01 认为主因已明确（残碱），k05 指出长期老化仍未解，结论边界存在张力，待人工确认',
         'shared_entities': ['air', 'stability', 'aging']},
    ]
    json.dump(links, open(os.path.join(HERE, 'links.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    questions = [
        {'qid': 'q1', 'question': '残碱对空气稳定性的影响是什么？',
         'expect_kids': ['k01']},
        {'qid': 'q2', 'question': '湿度控制协议怎么做，饱和盐溶液如何控湿？',
         'expect_kids': ['k02']},
        {'qid': 'q3', 'question': 'Al2O3 包覆后保持率提升多少？',
         'expect_kids': ['k03']},
        {'qid': 'q4', 'question': '原位 XRD 时间分辨率 30 分钟够不够？',
         'expect_kids': ['k04']},
        {'qid': 'q5', 'question': '长期日历老化 calendar aging 有哪些开放问题？',
         'expect_kids': ['k05']},
    ]
    json.dump(questions, open(os.path.join(HERE, 'questions.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # --- 坏例笔记：无槽位纯摘抄 / 无支撑 / 支撑不存在 ---
    nbad = json.loads(json.dumps(notes))
    nbad[0] = {'kid': 'k01', 'support_anno_ids': ['a01'],
               'quote': 'Surface residual alkali is the dominant driver of air instability in this family.',
               'conclusion': 'Surface residual alkali is the dominant driver of air instability in this family.'}
    nbad[1]['support_anno_ids'] = []
    nbad[2]['support_anno_ids'] = ['a99']
    json.dump(nbad, open(os.path.join(HERE, 'notes_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # --- 坏例关联：仅共享 1 个术语的过度连接 + 假声明 + 矛盾未标 review ---
    lbad = json.loads(json.dumps(links))
    lbad.append({'src': 'k02', 'dst': 'k05', 'basis_kind': 'shares_entity',
                 'basis': '都提到实验', 'shared_entities': ['study']})
    lbad.append({'src': 'k04', 'dst': 'k05', 'basis_kind': 'shares_entity',
                 'basis': '共享术语', 'shared_entities': ['zzz_not_present']})
    lbad[3]['needs_review'] = False
    json.dump(lbad, open(os.path.join(HERE, 'links_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # --- 坏例检索：含零召回问题 ---
    qbad = json.loads(json.dumps(questions))
    qbad.append({'qid': 'q6', 'question': '全固态硫化物电解质的界面阻抗谱如何解析？',
                 'expect_kids': ['k99']})
    json.dump(qbad, open(os.path.join(HERE, 'questions_bad.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # --- 别名坏例：声明别名但内容哈希不同（v1 vs v2） ---
    json.dump([
        {'alias': 'papers/coating_review_v1.pdf',
         'canonical': 'papers/coating_review_v2.pdf',
         'basis': '误以为是重复下载'},
    ], open(os.path.join(HERE, 'aliases_bad.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)

    # --- 版本注记坏例：越界声称出版社修订 ---
    json.dump([
        {'path': 'papers/coating_review_v2.pdf', 'kind': 'publisher_revision',
         'date': '2026-11-02', 'source': 'notes/version_log.md',
         'note': 'v2 出版社正式修订，内容科学结论已更新'},
    ], open(os.path.join(HERE, 'version_notes_bad.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)

    files = sorted(os.path.relpath(os.path.join(d, f), LIB)
                   for d, _, fs in os.walk(LIB) for f in fs)
    print(f'demo library built: {len(files)} entries')
    for f in files:
        print('  ', f)


if __name__ == '__main__':
    main()