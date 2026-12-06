#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""源版本指纹反查：**交付内容实际抄自哪一版**。

为什么必须独立做这件事（实测坏例漏检的根因）：
  早先 version_check 只比「请求点名的附件」与「取源逻辑取到的附件」，
  而取源逻辑本身是对的 —— expected 恒等于 used，于是永远 pass。
  但坏例 wrong_version 是：请求要 v2，取源也正确取到 v2，
  **作者交付的正文却抄自 v1**。声明通道对这种情况完全无感。

正解：**用数值指纹反查**。
  v1 的 P02 是 0.12 / 0.17 / 0.05 / p=0.0001 / r=0.11 / p=0.28 / 0.15；
  v2 的 P02 是 0.13 / 0.19 / 0.06 / p=0.0003 / r=0.09 / p=0.34 / 0.12。
  交付里出现哪一版的**判别性数值**，就说明它抄自哪一版。

三条纪律：
  ① **只用判别性数值**（只在一版出现的），两版共有的数值（如 95% CI 的 95）
     没有鉴别力，必须排除，否则两版都"命中"，判定失效。
  ② **不采信 result.json 自报的 source_used**，重新读材料实物算指纹。
  ③ 判别性数值为空（两版内容相同）时**返回 checked=False**，
     不假装能判 —— 那种情况下本来就不存在"用错版本"的可核验差异。
"""
import re

import evidence_index as ei


def numeric_fingerprint(text):
    """取正文的判别性数值集合。

    含小数、p 值、r 值、整数批次。**排除 95 这类 CI 置信水平常量**：
    它在任何版本里都出现，没有鉴别力。
    """
    t = ei.norm(text or '')
    vals = set()
    for m in re.finditer(r'(?<![\w.])\d+\.\d+', t):
        vals.add(m.group(0))
    for m in re.finditer(r'\b(?:p|r)\s*[=<>]\s*(0?\.\d+)', t, re.I):
        vals.add(re.sub(r'\s+', '', m.group(0)).lower())
    # 整数（批次数、样本量）——排除置信水平常量与百分比标记
    for m in re.finditer(r'(?<![\w.\d])(\d{2,})(?![\d.%])', t):
        v = m.group(1)
        if v not in ('95', '99', '90'):
            vals.add(v)
    return vals


def build_fingerprints(sources):
    """给每个候选源算指纹，并标出**判别性数值**。

    sources: {source_id: 正文文本}
    返回 {source_id: {'all','distinctive','shared','content_group'}}

    **必须先按内容归组**（实测真 bug）：
      同一版本常以多种格式并存（source.txt 与 document.json 内容相同）。
      早先逐文件互比，两个同内容文件把彼此的数值全判成"共享"，
      于是 v1 的判别性数值被清零，反查只剩 v2 有信号 ——
      交付抄自 v1 时反而"零命中"，版本错完全查不出来。
    做法：正文归一化后相同的文件视为**同一内容组**，
    判别性 = 本组独有、其它组都没有的数值。
    """
    fps = {k: numeric_fingerprint(v) for k, v in sorted(sources.items())}
    groups = {}
    for k, v in sorted(sources.items()):
        key = ei.norm(v)
        groups.setdefault(key, []).append(k)
    gid = {}
    for n, (key, members) in enumerate(sorted(groups.items()), 1):
        for k in members:
            gid[k] = 'G%02d' % n
    out = {}
    for k, s in fps.items():
        others = set()
        for k2, s2 in fps.items():
            if gid[k2] != gid[k]:
                others |= s2
        out[k] = {'all': sorted(s), 'distinctive': sorted(s - others),
                  'shared': sorted(s & others), 'content_group': gid[k],
                  'same_content_as': sorted(m for m in groups[
                      next(key for key, ms in groups.items() if k in ms)]
                      if m != k)}
    return out


def probe(delivered_text, sources, expected_source_id=None):
    """反查交付内容实际来自哪一版。

    返回 {checked, expected, matched_source, scores, pass, ...}。
    checked=False 表示无可核验的版本差异（不假装能判）。
    """
    fps = build_fingerprints(sources)
    # **只有一个内容组 = 不存在版本差异**。
    # 归组后"其它组"为空集，若继续算判别性会把全部数值都当成判别性数值，
    # 于是任意交付都"命中某一版"，凭空造出版本判定（实测真 bug）。
    groups = sorted({f['content_group'] for f in fps.values()})
    if len(groups) < 2:
        return {'checked': False, 'pass': None,
                'reason': 'single_content_group',
                'note': '各候选源正文内容相同，不存在可核验的版本差异',
                'content_groups': groups,
                'scores': {k: {'distinctive_hit': [], 'distinctive_total': 0,
                               'score': None} for k in sorted(fps)}}
    dv = numeric_fingerprint(delivered_text)
    scores, distinct_total = {}, 0
    for k, f in fps.items():
        dis = set(f['distinctive'])
        distinct_total += len(dis)
        hit = sorted(dis & dv)
        wrong = sorted(set(f['all']) - set(f['distinctive']) - dv)
        scores[k] = {'distinctive_hit': hit,
                     'distinctive_total': len(dis),
                     'score': round(len(hit) / len(dis), 3) if dis else None}
    if not distinct_total:
        return {'checked': False, 'pass': None,
                'reason': 'no_distinctive_numbers',
                'note': '各候选源无判别性数值差异，版本判定保持 null',
                'scores': scores}
    # 命中判别性数值最多的那一版即实际来源（并列时按 id 序，结果可复现）
    ranked = sorted(scores.items(),
                    key=lambda kv: (-len(kv[1]['distinctive_hit']), kv[0]))
    best_id, best = ranked[0]
    if not best['distinctive_hit']:
        return {'checked': True, 'pass': None, 'expected': expected_source_id,
                'matched_source': None, 'scores': scores,
                'reason': 'no_version_signal_in_delivery',
                'note': '交付未含任何判别性数值，无法反查版本，保持 null'}
    # **并列要区分两种情形**：
    #   同内容组内并列（source.txt 与 document.json）→ 同一版本，不算混用
    #   跨内容组并列 → 交付混用了两版，本身就是问题
    best_grp = fps[best_id]['content_group']
    tie = [k for k, v in scores.items()
           if len(v['distinctive_hit']) == len(best['distinctive_hit'])]
    cross_tie = sorted({fps[k]['content_group'] for k in tie})
    ok = None
    if expected_source_id and expected_source_id in fps:
        ok = (best_grp == fps[expected_source_id]['content_group']
              and len(cross_tie) == 1)
    elif expected_source_id:
        ok = False
    return {'checked': True, 'pass': ok,
            'expected': expected_source_id,
            'matched_source': best_id,
            'matched_content_group': best_grp,
            'tied_sources': sorted(tie) if len(tie) > 1 else [],
            'cross_group_tie': cross_tie if len(cross_tie) > 1 else [],
            'scores': scores,
            'note': '按判别性数值反查实际使用的源版本（不采信自报）'}


def probe_md(res):
    L = ['# 源版本指纹反查', '']
    if not res.get('checked'):
        L.append('无可核验的版本差异：%s' % res.get('reason'))
        return '\n'.join(L) + '\n'
    L.append('- 期望版本：%s' % res.get('expected'))
    L.append('- 实际命中：%s' % res.get('matched_source'))
    L.append('- 判定：%s' % res.get('pass'))
    for k, v in sorted(res.get('scores', {}).items()):
        L.append('  - %s 判别性命中 %d/%d %s'
                 % (k, len(v['distinctive_hit']), v['distinctive_total'],
                    ','.join(v['distinctive_hit'])))
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 4:
        print('用法: python3 version_probe.py <delivered.txt> '
              '<expected_id> <src_id=path> [src_id=path ...]')
        sys.exit(2)
    srcs = {}
    for a in sys.argv[3:]:
        k, _, p = a.partition('=')
        srcs[k] = ei.read_text(p)
    r = probe(ei.read_text(sys.argv[1]), srcs, sys.argv[2])
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r.get('pass') is not False else 1)