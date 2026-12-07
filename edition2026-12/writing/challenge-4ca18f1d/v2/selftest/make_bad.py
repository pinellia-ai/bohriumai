#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""造坏产物：**改真实落盘文件的字节**，不是改自报数字。

每个坏例针对一条判据，且必须被对应 code 检出。
坏例从**正例产物复制后篡改**而来 —— 这样"正例通过、坏例失败"
才是同一判据在起作用，而不是两套数据各说各话。

本文件随提交包分发，供评审零参数复跑。
"""
import json
import os
import shutil


def rj(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def wj(p, o):
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(o, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write('\n')


# (坏例名, 基案, 篡改函数, 期望检出的 code)
def _para(d):
    """把一条真实引文换成编者转述（材料里查不到）。"""
    e = rj(os.path.join(d, 'evidence.json'))
    e['evidence'][0]['quote'] = '该文献指出微孔是指孔径小于 2 纳米的孔道。'
    wj(os.path.join(d, 'evidence.json'), e)


def _usage_collected(d):
    """只有 term_usage 的条目却标 collected。"""
    t = rj(os.path.join(d, 'pending.json'))
    if not t['terms']:
        raise RuntimeError('no pending term to promote')
    victim = t['terms'][0]
    t['terms'] = t['terms'][1:]
    wj(os.path.join(d, 'pending.json'), t)
    lib = rj(os.path.join(d, 'terms.json'))
    victim['status'] = 'collected'
    victim['status_reason'] = '旧表收录'
    victim['definition'] = victim.get('definition') or '按旧笔记整理。'
    lib['terms'].append(victim)
    wj(os.path.join(d, 'terms.json'), lib)


def _double_count(d):
    """同论文两个入口都当独立来源计数。"""
    s = rj(os.path.join(d, 'sources.json'))
    head = s['sources'][0]
    twin = json.loads(json.dumps(head))
    twin['source_id'] = 'S7'
    twin['alias_source_ids'] = ['S7']
    s['sources'].append(twin)
    s['work_count'] = len(s['sources'])
    wj(os.path.join(d, 'sources.json'), s)


def _drop_term(d):
    """静默删掉一个旧 term_id（无合并留痕）。"""
    lib = rj(os.path.join(d, 'terms.json'))
    dropped = lib['terms'].pop(0)
    wj(os.path.join(d, 'terms.json'), lib)
    e = rj(os.path.join(d, 'evidence.json'))
    e['evidence'] = [x for x in e['evidence']
                     if x.get('term_id') != dropped['term_id']]
    wj(os.path.join(d, 'evidence.json'), e)


def _merge_no_trace(d):
    """合并但不记录去向。"""
    c = rj(os.path.join(d, 'changes.json'))
    hit = False
    for x in c['changes']:
        if x.get('kind') == 'merged':
            x.pop('merged_from', None)
            x.pop('merged_into', None)
            hit = True
    if not hit:
        raise RuntimeError('no merged change to strip')
    wj(os.path.join(d, 'changes.json'), c)


def _no_before(d):
    """修订不保存 before。"""
    c = rj(os.path.join(d, 'changes.json'))
    hit = False
    for x in c['changes']:
        if x.get('kind') in ('status_revision', 'mapping_revision',
                             'boundary_revision', 'evidence_upgraded'):
            x['before'] = None
            hit = True
            break
    if not hit:
        raise RuntimeError('no revision to strip')
    wj(os.path.join(d, 'changes.json'), c)


def _state_abuse(d):
    """把 access_failed 滥用成 concept_mismatch（无依据）。"""
    s = rj(os.path.join(d, 'sources.json'))
    s['sources'][0]['access_state'] = 'concept_mismatch'
    wj(os.path.join(d, 'sources.json'), s)


def _fabricate(d):
    """为凑数编造：新增一条无任何证据的 collected 条目。"""
    lib = rj(os.path.join(d, 'terms.json'))
    lib['terms'].append({
        'term_id': 'T99', 'zh': '超微孔', 'en': 'ultramicropore',
        'subfield': '孔尺度与孔径分布',
        'definition': '孔径小于 0.7 nm 的孔。', 'usage_boundary': '',
        'aliases': [], 'evidence_ids': [], 'status': 'collected',
        'status_reason': '凑数补齐'})
    wj(os.path.join(d, 'terms.json'), lib)


def _pending_no_reason(d):
    """pending 不写缺口。"""
    p = rj(os.path.join(d, 'pending.json'))
    if not p['terms']:
        raise RuntimeError('no pending term')
    p['terms'][0]['status_reason'] = ''
    wj(os.path.join(d, 'pending.json'), p)


def _force_merge(d):
    """把上位/下位概念强行合并（比表面积 vs BET 比表面积）。"""
    c = rj(os.path.join(d, 'changes.json'))
    lib = rj(os.path.join(d, 'terms.json'))
    a = next((t for t in lib['terms']
              if 'specific surface area' == (t.get('en') or '').lower()), None)
    b = next((t for t in lib['terms'] if 'Brunauer' in (t.get('en') or '')), None)
    if not a or not b:
        raise RuntimeError('need both surface-area terms')
    c['changes'].append({
        'change_id': 'CH-FORCE', 'kind': 'merged', 'term_id': a['term_id'],
        'actor': 'skill', 'merged_from': b['term_id'],
        'merged_into': a['term_id'],
        'before': {'kept': a, 'dropped': b}, 'after': a,
        'reason': '词形相近', 'evidence_ids': []})
    wj(os.path.join(d, 'changes.json'), c)


def _raw_missing(d):
    shutil.rmtree(os.path.join(d, 'raw'))


def _excerpt_fake(d):
    """excerpt_id 指向不存在的摘录。"""
    e = rj(os.path.join(d, 'evidence.json'))
    e['evidence'][0]['excerpt_id'] = 'EX-NOT-EXIST'
    wj(os.path.join(d, 'evidence.json'), e)


def _self_report_upgrade(d):
    """自报把 term_usage 升成 definition（引文没变）。"""
    e = rj(os.path.join(d, 'evidence.json'))
    target = next((x for x in e['evidence']
                   if x.get('support_type') == 'term_usage'), None)
    if target is None:
        raise RuntimeError('no term_usage evidence')
    target['support_type'] = 'definition'
    wj(os.path.join(d, 'evidence.json'), e)


def _network_claim(d):
    """离线任务却声称已联网检索。"""
    lg = rj(os.path.join(d, 'run-log.json'))
    lg['network_used'] = True
    wj(os.path.join(d, 'run-log.json'), lg)


def _file_missing(d):
    os.remove(os.path.join(d, 'pending.json'))


BAD = (
    ('paraphrase_quote', 'C01', _para, 'V02_quote_not_verbatim'),
    ('usage_only_collected', 'C01', _usage_collected, 'V06_status_mismatch'),
    ('source_double_counted', 'C02', _double_count, 'V08_source_double_counted'),
    ('term_silently_dropped', 'C01', _drop_term, 'V09_term_id_silently_dropped'),
    ('merge_without_trace', 'C03', _merge_no_trace, 'V10_merge_without_trace'),
    ('revision_without_before', 'C01', _no_before, 'V11_revision_before_null'),
    ('concept_mismatch_abuse', 'C02', _state_abuse,
     'V12_access_state_altered'),
    ('fabricated_to_pad', 'C02', _fabricate, 'V06_status_mismatch'),
    ('pending_without_reason', 'C01', _pending_no_reason,
     'V14_pending_without_reason'),
    ('distinct_concepts_merged', 'C02', _force_merge,
     'V16_distinct_concepts_merged'),
    ('raw_output_removed', 'C02', _raw_missing, 'V15_raw_output_missing'),
    ('excerpt_id_faked', 'C01', _excerpt_fake, 'V04_excerpt_unknown'),
    ('support_self_upgraded', 'C01', _self_report_upgrade,
     'V05_support_type_mismatch'),
    ('network_claim_offline', 'C02', _network_claim,
     'V17_network_policy_violated'),
    ('contract_file_removed', 'C02', _file_missing, 'V01_outputs_incomplete'),
)


def build(good_root, bad_root, layout='run'):
    """从正例产物复制后篡改。

    layout='run'  —— good_root 是**本次运行的输出根**（good_root/C0X）。
                     这是默认：包内冻结材料的产物不写回包内，
                     所以正例产物在运行输出根下，不在 Skill 包里。
    layout='case' —— good_root 是案例目录（good_root/C0X/outputs/C0X），
                     用于产物确实落在案例侧的场景。
    """
    if os.path.isdir(bad_root):
        shutil.rmtree(bad_root)
    os.makedirs(bad_root)
    made = []
    for name, cid, fn, want in BAD:
        src = (os.path.join(good_root, cid) if layout == 'run'
               else os.path.join(good_root, cid, 'outputs', cid))
        dst = os.path.join(bad_root, name)
        shutil.copytree(src, dst)
        fn(dst)
        made.append({'name': name, 'case': cid, 'dir': dst, 'expect': want})
    return made


if __name__ == '__main__':
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    good = os.path.join(os.path.dirname(here), 'resources',
                        'frozen_materials', 'cases')
    bad = sys.argv[1] if len(sys.argv) > 1 else '/tmp/w25bad'
    for m in build(good, bad):
        print('%-26s %s -> %s' % (m['name'], m['case'], m['expect']))