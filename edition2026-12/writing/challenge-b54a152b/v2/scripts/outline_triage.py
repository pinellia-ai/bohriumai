#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""讨论提纲分诊：把提纲每一条按**来源状态**分成三类。

本题（起草）与改稿题方向相反：不是删掉已写出的多余退让，
而是**起草时就不把不该写的东西写进去**。题面两条硬禁止：

  ① 不得把提纲的**待核实假设**写成研究**已存在的缺陷**
     （提纲问「会不会还有别的因素」→ 正文写成「本研究未控制其他混杂因素」= 违规）
  ② 不得添加**材料不支持的模糊 caveat**

所以起草前必须先给提纲分诊。三类来源状态：

  fact        研究记录已报告的事实 → 可写成陈述句，带数值与边界
  open        待核实问题 / 假设 / 疑问 → **只能写成开放问题或不写**，
              绝不能写成「本研究存在 X 缺陷」
  future      未来建议 / 下一步计划 → 写成计划语气（拟/将/下一步），
              不能写成已完成

**来源状态以材料明示为准**：提纲里写了「待核实」「假设」「是否」就是 open；
记录里报告了就是 fact。程序不替作者推断某条到底属于哪类 ——
无法判定时标 `unclassified` 并给出理由，交 Agent 裁定。
"""
import re

import evidence_index as ei

# 待核实 / 开放问题的明示标记
OPEN_MARKERS = (
    '待核实', '待确认', '待验证', '待查', '存疑', '未确认', '尚未核实',
    '假设', '推测', '猜想', '会不会', '是否', '是否存在', '有无',
    '可能还有', '或许还有', '不排除', '有待商榷', '开放问题', '待讨论',
    '需要进一步确认', '尚不清楚', '未知', '疑问',
    'to be verified', 'unverified', 'hypothesis', 'hypothetical',
    'whether', 'open question', 'speculative', 'not yet confirmed',
)
# 未来建议 / 计划的明示标记
FUTURE_MARKERS = (
    '下一步', '下一阶段', '后续', '拟', '计划', '建议开展', '将来',
    '未来工作', '拟开展', '准备', '有望', '下一步可', '可考虑',
    'next step', 'future work', 'plan to', 'we will', 'propose to',
    'follow-up study', 'further study will',
)
# 已报告事实的线索（与记录索引配合使用）
FACT_MARKERS = (
    '结果', '显示', '观察到', '测得', '达到', '均值', '峰值', '差异',
    '显著', '不显著', '未见', '记录', '本研究中',
    'results', 'observed', 'measured', 'showed', 'mean', 'peak',
)

BULLET_RE = re.compile(r'^\s*(?:[-*+•]|\d+[.)、]|[（(]\d+[)）])\s+(.*)$')
HEAD_RE = re.compile(r'^\s*(#{1,6})\s+(.*)$')
# 提纲里常见的显式状态标签：「[待核实]」「（假设）」「来源：研究记录」
TAG_RE = re.compile(r'[\[【（(]\s*(待核实|待确认|假设|推测|已报告|事实|'
                    r'研究记录|后续|计划|建议|未来|开放|疑问|fact|open|'
                    r'future|verified|unverified)\s*[\]】）)]', re.I)
SOURCE_RE = re.compile(r'(?:来源|依据|出处)\s*[:：]\s*([^\n，。；]{1,40})')


def split_items(text):
    """提纲切条。保留行号与所属小节标题。"""
    out, heading = [], ''
    for i, line in enumerate((text or '').splitlines(), 1):
        s = line.rstrip()
        if not s.strip():
            continue
        mh = HEAD_RE.match(s)
        if mh:
            heading = mh.group(2).strip()
            continue
        mb = BULLET_RE.match(s)
        body = mb.group(1).strip() if mb else s.strip()
        out.append({'line': i, 'heading': heading, 'text': body,
                    'raw': s, 'is_bullet': bool(mb)})
    return out


def classify_item(item, index):
    """给一条提纲定来源状态。返回 dict（含判据与理由）。

    优先级：**显式标签 > 明示疑问/计划标记 > 记录落点 > unclassified**。
    显式标签是作者自己标的，最权威，不被后续启发式覆盖。
    """
    t = item['text']
    tl = ei.norm(t).lower()
    tags = [m.group(1) for m in TAG_RE.finditer(t)]
    src = SOURCE_RE.search(t)
    open_hits = sorted({w for w in OPEN_MARKERS if w.lower() in tl})
    fut_hits = sorted({w for w in FUTURE_MARKERS if w.lower() in tl})
    fact_hits = sorted({w for w in FACT_MARKERS if w.lower() in tl})
    terms = sorted(set(ei.cn_terms(t)) | set(ei.en_terms(t)))
    grounded = sorted({i for a in terms for i in ei.lookup(index, a)})
    nums = ei.numbers_of(t)

    kind, basis = None, ''
    tag_l = [x.lower() for x in tags]
    if any(x in ('待核实', '待确认', '假设', '推测', '开放', '疑问',
                 'unverified', 'open') for x in tag_l):
        kind, basis = 'open', 'explicit_tag'
    elif any(x in ('后续', '计划', '建议', '未来', 'future') for x in tag_l):
        kind, basis = 'future', 'explicit_tag'
    elif any(x in ('已报告', '事实', '研究记录', 'fact', 'verified')
             for x in tag_l):
        kind, basis = 'fact', 'explicit_tag'
    elif open_hits:
        kind, basis = 'open', 'open_marker'
    elif fut_hits:
        kind, basis = 'future', 'future_marker'
    elif grounded and (nums or fact_hits):
        kind, basis = 'fact', 'grounded_in_records'
    elif grounded:
        kind, basis = 'fact', 'grounded_weak'
    else:
        kind, basis = 'unclassified', 'no_marker_no_grounding'

    return {
        'item_id': 'OL%02d' % item['_n'],
        'line': item['line'], 'heading': item['heading'], 'text': t,
        'source_state': kind, 'basis': basis,
        'explicit_tags': tags,
        'source_note': src.group(1).strip() if src else None,
        'cues': {'open': open_hits, 'future': fut_hits, 'fact': fact_hits},
        'grounded_fact_ids': grounded,
        'numbers': nums,
        # **起草约束**：直接告诉 Agent 这条能怎么写、不能怎么写
        'drafting_rule': DRAFT_RULE[kind],
        'needs_agent_decision': kind == 'unclassified',
    }


DRAFT_RULE = {
    'fact': '可写成陈述句，保留数值、单位、区间与适用条件；不得加强论断力度。',
    'open': '**只能写成开放问题或直接不写**。禁止写成「本研究未控制/未排除 X」'
            '这类已存在缺陷的陈述 —— 材料没有报告该缺陷。',
    'future': '写成计划语气（拟/将/下一步），不得写成已完成或已验证。',
    'unclassified': '来源状态不明：先对照研究记录确认；确认不了则不写入正文，'
                    '或写成明确的开放问题，**不得当作已存在的缺陷**。',
}


def triage(outline_text, index):
    items = split_items(outline_text)
    rows = []
    for n, it in enumerate(items, 1):
        it['_n'] = n
        rows.append(classify_item(it, index))
    counts = {}
    for r in rows:
        counts[r['source_state']] = counts.get(r['source_state'], 0) + 1
    return {'items': rows, 'counts': counts, 'item_count': len(rows)}


def brief_md(tr, index):
    L = ['# 讨论起草材料分诊', '',
         '研究记录 %s：%d 条事实' % (index['material_id'],
                                    index['fact_count']),
         '提纲 %d 条：%s' % (tr['item_count'],
                            ' / '.join('%s=%d' % kv
                                       for kv in sorted(tr['counts'].items()))),
         '',
         '> **两条硬禁止**：不得把待核实假设写成研究已存在的缺陷；',
         '> 不得添加材料不支持的模糊 caveat。', '',
         '## 一、提纲分诊（逐条给出可写法）', '']
    label = {'fact': '事实（可陈述）', 'open': '待核实（只能开放或不写）',
             'future': '未来建议（计划语气）', 'unclassified': '来源不明（需裁定）'}
    for r in tr['items']:
        L.append('- `%s` L%d **%s**（依据 %s）'
                 % (r['item_id'], r['line'], label[r['source_state']],
                    r['basis']))
        L.append('  > %s' % r['text'])
        L.append('  - 写法：%s' % r['drafting_rule'])
        if r['grounded_fact_ids']:
            L.append('  - 记录落点：%s' % ','.join(r['grounded_fact_ids']))
    L += ['', '## 二、研究记录事实表（起草唯一依据）', '']
    for f in index['facts']:
        L.append('- `%s` L%d %s' % (f['fact_id'], f['line'], f['text']))
    if index['reported_limitations']:
        L += ['', '## 三、记录明确报告的限制（**必须写进正文**）', '']
        for x in index['reported_limitations']:
            L.append('- `%s` L%d %s' % (x['fact_id'], x['line'], x['text']))
    if index['negative_findings']:
        L += ['', '## 四、阴性结果（**必须写进正文**）', '']
        for x in index['negative_findings']:
            L.append('- `%s` L%d %s' % (x['fact_id'], x['line'], x['text']))
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 3:
        print('用法: python3 outline_triage.py <outline.md> <evidence.md>')
        sys.exit(2)
    idx = ei.build_index(ei.read_text(sys.argv[2]))
    print(json.dumps(triage(ei.read_text(sys.argv[1]), idx),
                     ensure_ascii=False, indent=1))