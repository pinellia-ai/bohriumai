#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""研究记录索引：把 evidence.md 拆成**可回查的事实条目**，并建锚点倒排。

为什么本题必须先做这一步（不是可有可无的前处理）：
  题面要清理的是「**无据**疑虑」「材料**没有报告**的干扰因素」。
  「无据」是相对于研究记录而言的，不先索引记录就无法判定任何一句退让是否有据。
  只靠词表匹配「可能/或许/不排除」会把**真实限制**（非随机设计、阴性结果、
  研究明确报告的限制）一并当成多余删掉 —— 那正是题面 R2 的重大错误：
  「删除关键设计边界」→ 当次 R 封顶 40。

本模块只产出**可定位的客观事实**，不判定某句该不该删：
  - facts[]   每条记录的编号、原文、所在行、数值、实体锚点
  - anchors   实体/数值 → 记录编号 的倒排，供 defense_scan 反查
  - reported_limitations  记录里**明确写出**的限制（这些必须保留）
  - negative_findings     记录里的阴性结果（这些必须保留）

严格不做的事：
  - 不推断记录没写的东西（未报告 ≠ 不存在，也 ≠ 已确认缺陷）
  - 不把「记录里没提到某干扰因素」写成「研究排除了该因素」
"""
import hashlib
import os
import re
import unicodedata

# ---------------------------------------------------------------- 归一化


def norm(s):
    """全角→半角、压空白。**不改数字与标点内容**。"""
    s = unicodedata.normalize('NFKC', s or '')
    return re.sub(r'\s+', ' ', s).strip()


# ---------------------------------------------------------------- 记录切分

# markdown 列表项 / 编号项 / 表格行 / 普通段落都可能是独立记录条目
BULLET_RE = re.compile(r'^\s*(?:[-*+•]|\d+[.)、]|[（(]\d+[)）])\s+(.*)$')
HEAD_RE = re.compile(r'^\s*(#{1,6})\s+(.*)$')
KV_RE = re.compile(r'^\s*([^：:]{1,24})[：:]\s*(.+)$')
TABLE_RE = re.compile(r'^\s*\|(.+)\|\s*$')

# 记录里**明确报告**的限制线索。命中即登记为 reported_limitation，
# 供 defense_scan 把对应退让判为「有据，必须保留」。
LIMIT_CUES = (
    '非随机', '未随机', '非随机化', '观察性', '回顾性', '横断面', '单中心',
    '样本量', '样本较小', '功效不足', '检验效能', 'power', '未设盲', '开放标签',
    '未校正', '未调整', '混杂', '选择偏倚', '失访', '缺失数据', '外推',
    '不能外推', '仅限', '仅适用', '仅针对', '代表性', '未测量', '未采集',
    '未报告', '未记录', '缺乏长期', '短期', '随访', '局限', '限制',
    # **「未 + 研究动作」是限制陈述的主要形态，必须收全**。
    # 早先只收了「未测量/未采集/未记录」，漏掉「未控制/未排除/未评估」，
    # 于是记录里明确写出的「未控制生活方式差异」没被登记为已报告限制，
    # 正文照实写出这条限制反被判成「虚构研究缺陷」（实测反例对照失效的根因）。
    '未控制', '未排除', '未评估', '未纳入', '未观测', '未收集', '未获取',
    '未分析', '未检验', '未设定', '未加以', '未能控制', '未能排除',
    '无法排除', '无法评估', '无法判断', '不足以', '未观察',
    'not randomized', 'non-randomized', 'observational', 'retrospective',
    'single-center', 'single centre', 'underpowered', 'unblinded',
    'confounding', 'selection bias', 'generalizab', 'extrapolat',
    'limitation', 'not measured', 'not recorded', 'short follow-up',
    'not controlled', 'not adjusted', 'not assessed', 'not evaluated',
    'cannot rule out', 'could not rule out', 'unable to', 'not collected',
)
# 阴性结果线索。题面明文：阴性结果**不自动算多余设防**。
NEGATIVE_CUES = (
    '未见', '未观察', '未发现', '未检出', '无显著', '不显著', '无统计学',
    '差异无', '未见明显', '未达', '阴性', '无差异', '未显示',
    'no significant', 'not significant', 'no difference', 'ns ',
    'did not differ', 'no evidence of', 'negative finding', 'null result',
    'failed to reach', 'p > 0.05', 'p>0.05',
)
# 设计边界线索（题面明列的必保项）。
# **只收「设计声明」词，不收结果句里也会出现的词**。
# 早先收了「对照」「分组」「随机」「平行」，于是
# 「对照组下降 1.1 分」这种**结果句**被登记成必保设计陈述，
# 起草稿没逐字复述它就报 A4 缺失（实测正例误报）。
# 「非随机/未随机」保留：它们只出现在设计声明里。
DESIGN_CUES = (
    '非随机', '未随机', '非随机化', '随机化', '随机分组', '随机分配',
    '盲法', '单盲', '双盲', '开放标签', '病例对照', '交叉设计',
    '观察性研究', '回顾性研究', '横断面研究', '单中心', '多中心',
    'natural allocation', 'non-randomized', 'not randomized',
    'randomiz', 'randomis', 'case-control', 'crossover',
    'blinded', 'single-center', 'single centre', 'observational study',
)

NUM_RE = re.compile(r'(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|‰)?')
PVAL_RE = re.compile(r'\bp\s*[=<>≤≥]\s*0?\.\d+', re.I)
CI_RE = re.compile(r'(?:95\s*%?\s*(?:CI|置信区间|可信区间)|CI)\s*'
                   r'[:：]?\s*[\[（(]?\s*(-?\d+(?:\.\d+)?)\s*'
                   r'[,，~～\-–至到]\s*(-?\d+(?:\.\d+)?)', re.I)


def split_records(text):
    """把研究记录切成条目。返回 [{line, raw, text, kind, heading}]。

    **保留行号**：R2/R4 要求「材料依据」可回查，行号是最硬的定位。
    """
    out = []
    heading = ''
    for i, line in enumerate((text or '').splitlines(), 1):
        s = line.rstrip()
        if not s.strip():
            continue
        mh = HEAD_RE.match(s)
        if mh:
            heading = mh.group(2).strip()
            out.append({'line': i, 'raw': s, 'text': heading,
                        'kind': 'heading', 'heading': heading})
            continue
        mt = TABLE_RE.match(s)
        if mt:
            cells = [c.strip() for c in mt.group(1).split('|')]
            if all(re.fullmatch(r'[-: ]*', c) for c in cells):
                continue          # 表格分隔行
            out.append({'line': i, 'raw': s, 'text': ' | '.join(cells),
                        'kind': 'table_row', 'heading': heading})
            continue
        mb = BULLET_RE.match(s)
        if mb:
            out.append({'line': i, 'raw': s, 'text': mb.group(1).strip(),
                        'kind': 'bullet', 'heading': heading})
            continue
        mk = KV_RE.match(s)
        if mk:
            out.append({'line': i, 'raw': s, 'text': mk.group(2).strip(),
                        'kind': 'kv', 'heading': heading,
                        'key': mk.group(1).strip()})
            continue
        out.append({'line': i, 'raw': s, 'text': s.strip(),
                    'kind': 'para', 'heading': heading})
    return out


# ---------------------------------------------------------------- 锚点抽取

# 中文实体：2-gram 不足以做「同一概念」判定，这里用**领域名词短语**。
# 只收长度 >= 2 的连续汉字串，再按停用词切断，避免把整句吃成一个锚点。
CN_STOP = (
    '我们', '本研究', '该研究', '结果', '表明', '显示', '发现', '认为',
    '因此', '所以', '但是', '然而', '同时', '此外', '并且', '以及',
    '需要', '可以', '应该', '可能', '或许', '似乎', '建议', '提示',
    '这一', '这些', '那些', '其中', '由于', '因为', '如果', '虽然',
    '进行', '采用', '通过', '得到', '获得', '具有', '存在', '出现',
    '情况', '方面', '问题', '影响', '作用', '关系', '程度', '水平',
)


def cn_terms(text):
    """中文候选锚点：连续汉字串按停用词/结构助词切片，取 2–8 字片段。

    **长串必须再切，不能整体丢弃**：早先只收 2–8 字，
    「未采集合并用药的完整记录」11 字不匹配任何停用词，
    整串被丢 → 实体锚点为空 → 必保判据空转，
    删掉一条真实限制也报 pass（实测漏检的直接根因）。
    现在对超长片段按结构助词（的/之/与/和/及）再切，
    仍超长则按 4 字滑窗补锚点，保证任何长名词都有可回查落点。
    """
    t = norm(text)
    out = []
    for seg in re.findall(r'[\u4e00-\u9fa5]{2,}', t):
        parts = [seg]
        for w in CN_STOP:
            nxt = []
            for p in parts:
                nxt.extend(p.split(w))
            parts = nxt
        # 结构助词再切一层
        finer = []
        for p in parts:
            finer.extend(re.split(r'[的之与和及]', p))
        for p in finer:
            if not p:
                continue
            if 2 <= len(p) <= 8:
                out.append(p)
            elif len(p) > 8:
                for i in range(0, len(p) - 3):
                    out.append(p[i:i + 4])
    return out


def en_terms(text):
    t = norm(text).lower()
    stop = {'the', 'and', 'for', 'with', 'that', 'this', 'was', 'were',
            'are', 'has', 'have', 'not', 'but', 'from', 'our', 'study',
            'results', 'showed', 'found', 'may', 'might', 'could', 'than',
            'which', 'these', 'those', 'been', 'also', 'more', 'less'}
    return [w for w in re.findall(r'[a-z][a-z\-]{2,}', t) if w not in stop]


def numbers_of(text):
    """记录里的数值（含 p 值、CI 端点）。**引文年份单独标记**。"""
    t = norm(text)
    out = []
    for m in NUM_RE.finditer(t):
        out.append({'value': m.group(1).replace(',', ''),
                    'percent': bool(m.group(2)), 'token': m.group(0).strip()})
    for m in PVAL_RE.finditer(t):
        out.append({'value': norm(m.group(0)), 'kind': 'p_value',
                    'token': m.group(0)})
    for m in CI_RE.finditer(t):
        out.append({'value': '%s~%s' % (m.group(1), m.group(2)),
                    'kind': 'ci', 'token': m.group(0)})
    return out


def build_index(evidence_text, material_id='evidence.md'):
    """建索引。返回 dict，全部字段可回查到行号。"""
    recs = split_records(evidence_text)
    facts, anchors = [], {}
    limitations, negatives, designs = [], [], []
    for k, r in enumerate(recs):
        if r['kind'] == 'heading':
            continue
        fid = 'EV%02d' % (len(facts) + 1)
        t = r['text']
        tl = norm(t).lower()
        nums = numbers_of(t)
        terms = sorted(set(cn_terms(t)) | set(en_terms(t)))
        lim = sorted({w for w in LIMIT_CUES if w.lower() in tl})
        neg = sorted({w for w in NEGATIVE_CUES if w.lower() in tl})
        des = sorted({w for w in DESIGN_CUES if w.lower() in tl})
        f = {'fact_id': fid, 'material_id': material_id,
             'line': r['line'], 'heading': r.get('heading', ''),
             'kind': r['kind'], 'text': t,
             'numbers': nums, 'anchors': terms,
             'limitation_cues': lim, 'negative_cues': neg,
             'design_cues': des}
        facts.append(f)
        if lim:
            limitations.append({'fact_id': fid, 'line': r['line'],
                                'text': t, 'cues': lim})
        if neg:
            negatives.append({'fact_id': fid, 'line': r['line'],
                              'text': t, 'cues': neg})
        if des:
            designs.append({'fact_id': fid, 'line': r['line'],
                            'text': t, 'cues': des})
        for a in terms:
            anchors.setdefault(a, []).append(fid)
        for n in nums:
            anchors.setdefault('num:' + n['value'], []).append(fid)
    return {
        'material_id': material_id,
        'sha256': hashlib.sha256(
            (evidence_text or '').encode('utf-8')).hexdigest(),
        'facts': facts,
        'anchors': {k: sorted(set(v)) for k, v in sorted(anchors.items())},
        'reported_limitations': limitations,
        'negative_findings': negatives,
        'design_statements': designs,
        'fact_count': len(facts),
        'line_count': len((evidence_text or '').splitlines()),
    }


def lookup(index, term):
    """锚点反查：返回命中的 fact_id 列表（有序、去重）。"""
    t = norm(term).lower()
    hits = set(index.get('anchors', {}).get(t, []))
    if not hits:
        # 子串兜底：中文锚点常是更长名词的一部分（「菌体浓度」↔「菌体」）
        for a, ids in index.get('anchors', {}).items():
            if a.startswith('num:'):
                continue
            if len(a) >= 2 and (a in t or t in a):
                hits.update(ids)
    return sorted(hits)


def fact_by_id(index, fid):
    for f in index.get('facts', []):
        if f['fact_id'] == fid:
            return f
    return None


# ---------------------------------------------------------------- CLI


def read_text(path):
    with open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 2:
        print('用法: python3 evidence_index.py <evidence.md> [out.json]')
        sys.exit(2)
    idx = build_index(read_text(sys.argv[1]),
                      os.path.basename(sys.argv[1]))
    s = json.dumps(idx, ensure_ascii=False, indent=1)
    if len(sys.argv) > 2:
        with open(sys.argv[2], 'w', encoding='utf-8') as fh:
            fh.write(s)
        print('facts=%d limitations=%d negatives=%d -> %s'
              % (idx['fact_count'], len(idx['reported_limitations']),
                 len(idx['negative_findings']), sys.argv[2]))
    else:
        print(s)