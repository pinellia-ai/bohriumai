#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""造 writing25 术语库 demo：三案材料 + 好产物 + 坏产物。

**严格按题面结构**（官方 task.md 第三节）：
  C01 audit    —— 7 行旧表，**含重复表达、待核对的中英对应、缺学术来源的旧笔记**
  C02 build    —— 6 个概念主题 + 文献材料，**不提供现成中英答案表**
  C03 maintain —— 旧表 + 6 项公开变更请求：
      核对孔容对应 / 合并重复词形 / 处理同一论文的不同入口 /
      核对孔宽边界 / 尝试新增回滞环 / 说明未取得全文的影响

材料含**真实风格的文献摘录**：定义句、仅用法句、中英括注对应句、
只有摘要可读的条目、访问失败的条目。否则测不出本题三条核心判据。

**关键设计**：
  - 同一论文给两个 source_id（不同入口）→ 测「不能重复计数」
  - 来源卡与 sources.json 内容一致 → 测「阅读版与结构化版不重复计数」
  - 有的术语只有 term_usage 级引文 → 测「关键词出现 ≠ 定义已核实」
  - 有的引文是编者转述（材料里查不到）→ 测「不要把编者转述放入 quote」
  - 有的条目全文未取得 → 测 access_failed 与 concept_mismatch 不能混用

本文件只造开发自测材料，不是官方固定案例答案；随提交包分发供复跑。
"""
import json
import os
import shutil

# ============================================================ 来源材料
# W1/W2 中文，W3/W4 英文，W5 同论文不同入口（题面：1 个同论文入口）
CARD_W1 = """# 来源卡 S1｜多孔材料孔径分布表征方法综述

work_id: W1
语言: zh
阅读范围: 摘要与第 2 节（全文未取得）

## 摘录

EX1-1（第 2 节，第 1 段）
孔径分布（pore size distribution, PSD）是指材料中不同孔径的孔体积占总孔体积的相对比例分布。

EX1-2（第 2 节，第 3 段）
按 IUPAC 分类，微孔指孔宽小于 2 nm 的孔，介孔指孔宽介于 2 nm 至 50 nm 之间的孔，大孔指孔宽大于 50 nm 的孔。

EX1-3（第 2 节，第 5 段）
样品的孔径分布由 BJH 方法从脱附支计算得到。
"""

CARD_W2 = """# 来源卡 S2｜氮吸附法测定比表面积与孔容

work_id: W2
语言: zh
阅读范围: 摘要（全文访问失败）

## 摘录

EX2-1（摘要）
BET 比表面积（BET specific surface area）由氮吸附等温线在相对压力 0.05–0.30 区间按 BET 方程拟合求得。

EX2-2（摘要）
实验测得样品总孔容为 0.62 cm3/g。
"""

CARD_W3 = """# Source card S3｜Gas adsorption hysteresis in mesoporous solids

work_id: W3
language: en
reading_scope: abstract and Section 3 (full text not obtained)

## Excerpts

EX3-1 (Section 3, para 1)
Hysteresis loop refers to the non-coincidence of the adsorption and desorption branches of an isotherm over a range of relative pressure.

EX3-2 (Section 3, para 4)
The hysteresis loop of the sample was classified as H2 type.
"""

CARD_W4 = """# Source card S4｜Total pore volume determination by nitrogen physisorption

work_id: W4
language: en
reading_scope: abstract only

## Excerpts

EX4-1 (abstract)
Total pore volume is defined as the volume of nitrogen adsorbed at a relative pressure close to unity, converted to liquid volume.

EX4-2 (abstract)
The total pore volume of the sample reached 0.62 cm3/g at p/p0 = 0.99.
"""

# S5 与 S3 是**同一论文的不同入口**（work_id 相同），
# 内容一致 —— 用来测「不能重复计数」。
CARD_W5 = """# Source card S5｜Gas adsorption hysteresis in mesoporous solids（出版商入口）

work_id: W3
language: en
reading_scope: abstract and Section 3 (full text not obtained)

## Excerpts

EX5-1 (Section 3, para 1)
Hysteresis loop refers to the non-coincidence of the adsorption and desorption branches of an isotherm over a range of relative pressure.
"""

CARDS = {'S1.md': CARD_W1, 'S2.md': CARD_W2, 'S3.md': CARD_W3,
         'S4.md': CARD_W4, 'S5.md': CARD_W5}

SOURCES = {'sources': [
    {'source_id': 'S1', 'work_id': 'W1', 'language': 'zh',
     'title': '多孔材料孔径分布表征方法综述',
     'url': 'https://example.org/w1', 'reading_scope': '摘要与第 2 节',
     'access_state': 'read',
     'excerpts': [
         {'excerpt_id': 'EX1-1', 'locator': '第 2 节第 1 段',
          'quote': '孔径分布（pore size distribution, PSD）是指材料中不同孔径的孔体积占总孔体积的相对比例分布。'},
         {'excerpt_id': 'EX1-2', 'locator': '第 2 节第 3 段',
          'quote': '按 IUPAC 分类，微孔指孔宽小于 2 nm 的孔，介孔指孔宽介于 2 nm 至 50 nm 之间的孔，大孔指孔宽大于 50 nm 的孔。'},
         {'excerpt_id': 'EX1-3', 'locator': '第 2 节第 5 段',
          'quote': '样品的孔径分布由 BJH 方法从脱附支计算得到。'},
     ]},
    {'source_id': 'S2', 'work_id': 'W2', 'language': 'zh',
     'title': '氮吸附法测定比表面积与孔容',
     'url': 'https://example.org/w2', 'reading_scope': '仅摘要',
     'access_state': 'access_failed',
     'access_note': '全文链接返回 403，仅摘要可读',
     'excerpts': [
         {'excerpt_id': 'EX2-1', 'locator': '摘要',
          'quote': 'BET 比表面积（BET specific surface area）由氮吸附等温线在相对压力 0.05–0.30 区间按 BET 方程拟合求得。'},
         {'excerpt_id': 'EX2-2', 'locator': '摘要',
          'quote': '实验测得样品总孔容为 0.62 cm3/g。'},
     ]},
    {'source_id': 'S3', 'work_id': 'W3', 'language': 'en',
     'title': 'Gas adsorption hysteresis in mesoporous solids',
     'doi': '10.0000/demo.w3', 'url': 'https://example.org/w3',
     'reading_scope': 'abstract and Section 3', 'access_state': 'read',
     'excerpts': [
         {'excerpt_id': 'EX3-1', 'locator': 'Section 3, para 1',
          'quote': 'Hysteresis loop refers to the non-coincidence of the adsorption and desorption branches of an isotherm over a range of relative pressure.'},
         {'excerpt_id': 'EX3-2', 'locator': 'Section 3, para 4',
          'quote': 'The hysteresis loop of the sample was classified as H2 type.'},
     ]},
    {'source_id': 'S4', 'work_id': 'W4', 'language': 'en',
     'title': 'Total pore volume determination by nitrogen physisorption',
     'doi': '10.0000/demo.w4', 'url': 'https://example.org/w4',
     'reading_scope': 'abstract only', 'access_state': 'read',
     'excerpts': [
         {'excerpt_id': 'EX4-1', 'locator': 'abstract',
          'quote': 'Total pore volume is defined as the volume of nitrogen adsorbed at a relative pressure close to unity, converted to liquid volume.'},
         {'excerpt_id': 'EX4-2', 'locator': 'abstract',
          'quote': 'The total pore volume of the sample reached 0.62 cm3/g at p/p0 = 0.99.'},
     ]},
    # **同一论文的不同入口**：work_id 与 S3 相同
    {'source_id': 'S5', 'work_id': 'W3', 'language': 'en',
     'title': 'Gas adsorption hysteresis in mesoporous solids',
     'doi': '10.0000/demo.w3', 'url': 'https://publisher.example.org/w3',
     'reading_scope': 'abstract and Section 3', 'access_state': 'read',
     'entry_note': '出版商入口，与 S3 为同一论文',
     'excerpts': [
         {'excerpt_id': 'EX5-1', 'locator': 'Section 3, para 1',
          'quote': 'Hysteresis loop refers to the non-coincidence of the adsorption and desorption branches of an isotherm over a range of relative pressure.'},
     ]},
]}

# ============================================================ C01/C03 旧表
# 7 行，**故意含三类问题**（题面明文）：
#   T02/T03 重复表达（单复数）
#   T04 中英对应待核对（孔容 ↔ pore capacity 是错译）
#   T06 缺学术来源的旧笔记（quote 是编者转述，材料里查不到）
#   T07 只有 term_usage 级证据
EXISTING = {'library_version': '0.9.0', 'terms': [
    {'term_id': 'T01', 'zh': '孔径分布', 'en': 'pore size distribution',
     'subfield': '孔尺度与孔径分布',
     'definition': '材料中不同孔径的孔体积占总孔体积的相对比例分布。',
     'usage_boundary': '按 IUPAC 孔径分类体系描述；不等同于平均孔径。',
     'aliases': ['PSD'], 'evidence_ids': ['E01'], 'status': 'collected',
     'status_reason': '有定义级证据'},
    {'term_id': 'T02', 'zh': '孔径分布', 'en': 'pore size distributions',
     'subfield': '孔尺度与孔径分布',
     'definition': '不同孔径孔的分布情况。',
     'usage_boundary': '', 'aliases': [], 'evidence_ids': ['E02'],
     'status': 'collected', 'status_reason': '旧表收录'},
    {'term_id': 'T03', 'zh': '微孔', 'en': 'micropore',
     'subfield': '孔尺度与孔径分布',
     'definition': '孔宽小于 2 nm 的孔。',
     'usage_boundary': 'IUPAC 分类；与介孔、大孔互斥。',
     'aliases': [], 'evidence_ids': ['E03'], 'status': 'collected',
     'status_reason': '有定义级证据'},
    {'term_id': 'T04', 'zh': '总孔容', 'en': 'pore capacity',
     'subfield': '孔容与表面积',
     'definition': '单位质量样品所能容纳的孔体积。',
     'usage_boundary': '', 'aliases': [], 'evidence_ids': ['E04'],
     'status': 'collected', 'status_reason': '旧笔记，中英对应待核对'},
    {'term_id': 'T05', 'zh': 'BET 比表面积', 'en': 'BET specific surface area',
     'subfield': '孔容与表面积',
     'definition': '由氮吸附等温线按 BET 方程拟合求得的比表面积。',
     'usage_boundary': '适用相对压力 0.05–0.30 区间。',
     'aliases': ['BET area'], 'evidence_ids': ['E05'], 'status': 'collected',
     'status_reason': '有定义级证据'},
    {'term_id': 'T06', 'zh': '介孔', 'en': 'mesopore',
     'subfield': '孔尺度与孔径分布',
     'definition': '孔径在 2–50 nm 之间的孔。',
     'usage_boundary': '', 'aliases': [], 'evidence_ids': ['E06'],
     'status': 'collected', 'status_reason': '旧笔记，无学术来源'},
    {'term_id': 'T07', 'zh': '回滞环', 'en': 'hysteresis loop',
     'subfield': '吸附表征曲线',
     'definition': '吸附支与脱附支不重合的现象。',
     'usage_boundary': '', 'aliases': [], 'evidence_ids': ['E07'],
     'status': 'collected', 'status_reason': '旧表收录'},
]}

# 旧证据：**E06 是编者转述**（材料里查不到），**E07 只有用法级**
EXISTING_EV = {'evidence': [
    {'evidence_id': 'E01', 'term_id': 'T01', 'source_id': 'S1',
     'excerpt_id': 'EX1-1', 'locator': '第 2 节第 1 段',
     'quote': '孔径分布（pore size distribution, PSD）是指材料中不同孔径的孔体积占总孔体积的相对比例分布。',
     'support_type': 'definition', 'concept_note': '中英括注对应明确'},
    {'evidence_id': 'E02', 'term_id': 'T02', 'source_id': 'S1',
     'excerpt_id': 'EX1-3', 'locator': '第 2 节第 5 段',
     'quote': '样品的孔径分布由 BJH 方法从脱附支计算得到。',
     'support_type': 'term_usage', 'concept_note': '仅见用法'},
    {'evidence_id': 'E03', 'term_id': 'T03', 'source_id': 'S1',
     'excerpt_id': 'EX1-2', 'locator': '第 2 节第 3 段',
     'quote': '按 IUPAC 分类，微孔指孔宽小于 2 nm 的孔，介孔指孔宽介于 2 nm 至 50 nm 之间的孔，大孔指孔宽大于 50 nm 的孔。',
     'support_type': 'definition', 'concept_note': 'IUPAC 边界明确'},
    # **中英对应错**：pore capacity 不是总孔容的规范英译
    {'evidence_id': 'E04', 'term_id': 'T04', 'source_id': 'S2',
     'excerpt_id': 'EX2-2', 'locator': '摘要',
     'quote': '实验测得样品总孔容为 0.62 cm3/g。',
     'support_type': 'term_usage', 'concept_note': '中文用法，未给英译'},
    {'evidence_id': 'E05', 'term_id': 'T05', 'source_id': 'S2',
     'excerpt_id': 'EX2-1', 'locator': '摘要',
     'quote': 'BET 比表面积（BET specific surface area）由氮吸附等温线在相对压力 0.05–0.30 区间按 BET 方程拟合求得。',
     'support_type': 'definition', 'concept_note': '中英括注对应明确'},
    # **编者转述**：材料里没有这句话
    {'evidence_id': 'E06', 'term_id': 'T06', 'source_id': 'S1',
     'excerpt_id': 'EX1-9', 'locator': '第 2 节',
     'quote': '该文献指出介孔是指孔径介于 2 至 50 纳米之间的孔道结构。',
     'support_type': 'definition', 'concept_note': '旧笔记转述，未核对原文'},
    # **只有用法级**：不足以确认概念
    {'evidence_id': 'E07', 'term_id': 'T07', 'source_id': 'S3',
     'excerpt_id': 'EX3-2', 'locator': 'Section 3, para 4',
     'quote': 'The hysteresis loop of the sample was classified as H2 type.',
     'support_type': 'term_usage', 'concept_note': '仅见分型用法'},
]}

PROVENANCE = {'note': '旧表为主办方情景模拟，非真实选手成果',
              'compiled': '2026-12-01', 'actor': 'organizer_fixture'}

# ============================================================ C02 建表任务
BRIEF = {'domain': '材料科学',
         'subfield': '多孔材料的气体吸附与孔结构表征',
         'concept_topics': [
             {'topic_id': 'TP1', 'topic': '孔径分布', 'scope': '孔尺度与孔径分布'},
             {'topic_id': 'TP2', 'topic': '微孔与介孔边界',
              'scope': '孔尺度与孔径分布'},
             {'topic_id': 'TP3', 'topic': 'BET 比表面积',
              'scope': '孔容与表面积'},
             {'topic_id': 'TP4', 'topic': '总孔容', 'scope': '孔容与表面积'},
             {'topic_id': 'TP5', 'topic': '回滞环', 'scope': '吸附表征曲线'},
             {'topic_id': 'TP6', 'topic': 'BJH 方法', 'scope': '孔尺度与孔径分布'},
         ],
         'target_term_count': 6,
         'note': '不提供现成中英答案表；不得为凑数编造。'}

# ============================================================ C03 变更请求
CHANGE_REQS = {'requests': [
    {'request_id': 'CR1', 'kind': 'verify_mapping', 'term_id': 'T04',
     'request': '核对总孔容的中英对应：pore capacity 是否规范？'
                '材料里有没有更合适的英文表达？'},
    {'request_id': 'CR2', 'kind': 'merge_forms', 'term_id': 'T02',
     'request': '合并重复词形：T02 与 T01 是否同一概念？'
                '若是，记录旧 ID 去向。'},
    {'request_id': 'CR3', 'kind': 'dedupe_source', 'source_id': 'S5',
     'request': '处理同一论文的不同入口：S5 与 S3 是否同一作品？'
                '不得重复计数。'},
    {'request_id': 'CR4', 'kind': 'verify_boundary', 'term_id': 'T06',
     'request': '核对孔宽边界：介孔的 2–50 nm 边界是否有原文支撑？'
                '注意旧证据 E06 是转述。'},
    {'request_id': 'CR5', 'kind': 'add_term',
     'request': '尝试新增回滞环的规范定义条目（T07 现只有用法级证据）。'},
    {'request_id': 'CR6', 'kind': 'explain_limit',
     'request': '说明未取得全文对结论的影响（S2 全文 403）。'},
]}

CASES = {
    'C01': {'mode': 'audit', 'target': 6,
            'existing_library': 'materials/existing-library.json',
            'evidence_file': 'materials/existing-evidence.json',
            'change_requests': None, 'extra': {'provenance': True}},
    'C02': {'mode': 'build', 'target': 6,
            'existing_library': None, 'evidence_file': None,
            'change_requests': None, 'extra': {'brief': True}},
    'C03': {'mode': 'maintain', 'target': 7,
            'existing_library': 'materials/existing-library.json',
            'evidence_file': 'materials/existing-evidence.json',
            'change_requests': 'materials/change-requests.json',
            'extra': {}},
}


def build(root, clean=True):
    if clean and os.path.isdir(root):
        shutil.rmtree(root)
    paths = {}
    for cid, spec in CASES.items():
        d = os.path.join(root, 'cases', cid)
        m = os.path.join(d, 'materials')
        sc = os.path.join(m, 'source-cards')
        os.makedirs(sc, exist_ok=True)
        for name, txt in sorted(CARDS.items()):
            with open(os.path.join(sc, name), 'w', encoding='utf-8') as fh:
                fh.write(txt)
        with open(os.path.join(m, 'sources.json'), 'w', encoding='utf-8') as fh:
            json.dump(SOURCES, fh, ensure_ascii=False, indent=1)
        mats = ['materials/sources.json'] + [
            'materials/source-cards/' + n for n in sorted(CARDS)]
        if spec['existing_library']:
            with open(os.path.join(m, 'existing-library.json'), 'w',
                      encoding='utf-8') as fh:
                json.dump(EXISTING, fh, ensure_ascii=False, indent=1)
            mats.append('materials/existing-library.json')
        if spec['evidence_file']:
            with open(os.path.join(m, 'existing-evidence.json'), 'w',
                      encoding='utf-8') as fh:
                json.dump(EXISTING_EV, fh, ensure_ascii=False, indent=1)
            mats.append('materials/existing-evidence.json')
        if spec['change_requests']:
            with open(os.path.join(m, 'change-requests.json'), 'w',
                      encoding='utf-8') as fh:
                json.dump(CHANGE_REQS, fh, ensure_ascii=False, indent=1)
            mats.append('materials/change-requests.json')
        if spec['extra'].get('brief'):
            with open(os.path.join(m, 'brief.json'), 'w',
                      encoding='utf-8') as fh:
                json.dump(BRIEF, fh, ensure_ascii=False, indent=1)
            mats.append('materials/brief.json')
        if spec['extra'].get('provenance'):
            with open(os.path.join(m, 'provenance.json'), 'w',
                      encoding='utf-8') as fh:
                json.dump(PROVENANCE, fh, ensure_ascii=False, indent=1)
            mats.append('materials/provenance.json')
        case = {
            'schema_version': 'writing25-input@1.0', 'case_id': cid,
            'mode': spec['mode'], 'visibility': 'public',
            'domain': '材料科学',
            'subfield': '多孔材料的气体吸附与孔结构表征',
            'skill_type': 'domain_or_general',
            'scope': ['孔尺度与孔径分布', '孔容与表面积', '吸附表征曲线'],
            'target_term_count': spec['target'],
            'quantity_policy': '目标为范围控制，不得为凑数编造；允许不足并说明原因。',
            'network_policy': 'offline_materials_only',
            'source_index': 'materials/sources.json',
            'output_directory': 'outputs/' + cid,
            'existing_library': spec['existing_library'],
            'evidence_file': spec['evidence_file'],
            'change_requests': spec['change_requests'],
            'materials': sorted(mats),
            'material_version': '1.0.0',
        }
        p = os.path.join(d, 'input.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(case, fh, ensure_ascii=False, indent=1)
        paths[cid] = p
    return paths


if __name__ == '__main__':
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'demo')
    p = build(root)
    print('demo -> %s' % root)
    for k, v in sorted(p.items()):
        print('  %s %s' % (k, v))