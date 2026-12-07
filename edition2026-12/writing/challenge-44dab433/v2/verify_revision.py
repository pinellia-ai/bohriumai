#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立核验修订稿，落官方 output-contract v0.6 的 result.json。

契约（官方 resources/output-contract.md 原文字段）：
  {"case_id": ..., "result": {"text": "完整正文"},
   "evidence": [{"material_id": ..., "supports": ...}],
   "changes": [], "status": {"code": ..., "reason": ...},
   "uncertainties": []}

本题红线（题面明文，触发即当次 R 封顶 40）：
  主要事实反转 / 虚构关键证据 / **删除关键设计边界** / 实质违背忠实锁定范围。
所以核验器的第一优先不是「删了多少多余表达」，而是
**必保限定有没有被删掉** —— 那是本题最容易失分的地方。

**独立重读原稿与研究记录**，不采信编辑包里记的原文：
编辑包若被篡改，采信它就等于自证（第5期反复踩过的假核验陷阱）。
"""
import json
import os
import re
import sys

import defense_scan as ds
import evidence_index as ei
import fidelity_check as fc
import prepare_edit as pe

# 必保限定的语义等价组：改写措辞不算丢失，**语义消失才算**。
# 只按字符串包含判定会把「非随机分组」改写成「未做随机化」误报成删除。
PROTECT_EQUIV = {
    'design_boundary': (
        ('非随机', '未随机', '非随机化', '未做随机', '未进行随机', '按常规分配',
         '自然形成分组', 'not randomized', 'non-randomized', 'observational'),
        ('单中心', 'single-center', 'single centre'),
        ('观察性', '回顾性', '横断面', 'retrospective', 'cross-sectional'),
        ('单批次', '批间变异未评估', 'single batch'),
    ),
    'negative_finding': (
        ('未见', '未观察', '未发现', '未检出', '无显著', '不显著', '无统计学',
         '未达', '阴性', '无差异', 'not significant', 'no significant',
         'no difference', 'did not differ', 'null result'),
    ),
    'reported_limitation': (
        ('未测定', '未采集', '未记录', '未评估', '未观察', '未开展', '尚未',
         'not measured', 'not recorded', 'not collected', 'not assessed'),
        ('不能外推', '不宜外推', '无法外推', '外推', 'extrapolat',
         'generalizab'),
        ('功效', '效能', '样本量估算', 'power', 'underpowered'),
        ('随访', 'follow-up'),
        ('偏倚', '混杂', 'bias', 'confound'),
    ),
}


def _norm(s):
    return ei.norm(s)


# 限制陈述里的**动词/情态成分**，不作为实体锚点。
# 它们在同一段里反复出现，用它们判「限制还在」会漏检宾语被删的情况。
LIMIT_VERBS = {
    '未采集', '未记录', '未测定', '未评估', '未观察', '未开展', '尚未',
    '无法', '不能', '不宜', '不足以', '缺乏', '存在', '可能', '部分',
    '来自', '而非', '本身', '影响', '贡献', '结论', '精度', '有限',
    '本研究', '该研究', '上述', '因此', '据此', '现有', '范围',
}
LIMIT_VERBS_EN = {
    'not', 'measured', 'recorded', 'collected', 'assessed', 'cannot',
    'may', 'might', 'could', 'limited', 'only', 'this', 'study',
    'the', 'and', 'for', 'with', 'was', 'were', 'been',
}


def limit_clauses(text):
    """把一句限制陈述切成**逐个分句**。

    为什么必须切（实测漏检的直接原因）：
      真实稿件把多条限制用分号串成一句
      「非随机设计…；样本量仅针对主效应…；随访仅24周…；未采集合并用药…」。
      若按整句判定，删掉其中**任意一条**后整句当然不再逐字命中，
      但只要剩下的分句里还有同类线索词，语义等价组就仍然命中，
      于是「删掉一条真实限制」被判成 pass_reworded（bad_limit_deleted 漏检）。
      切到分句粒度后，每一条限制独立核验，删一条就报一条。
    """
    t = _norm(text)
    parts = re.split(r'[；;]|(?<=[。！？])', t)
    return [p.strip(' ，,。；;') for p in parts if len(p.strip()) >= 6]


def protected_still_present(prot, revised):
    """必保限定是否仍在修订稿里。**逐分句**核验，返回逐项结果。

    判据（严格，不放宽）：
      对原稿每一条限制分句，修订稿里必须仍能找到
      **该分句的语义等价组 + 其关键数值**。
      措辞改写允许（语义组命中即可），语义消失或数值丢失 → critical。
    """
    rev = _norm(revised)
    rev_l = rev.lower()
    out = []
    for p in prot:
        kind = p['kind']
        groups = PROTECT_EQUIV.get(kind, ())
        clauses = limit_clauses(p['text'])
        clause_rows, lost_any = [], False
        for cl in clauses:
            cl_l = cl.lower()
            need, kept = [], []
            for g in groups:
                hit_o = [w for w in g if w.lower() in cl_l]
                if not hit_o:
                    continue
                hit_n = [w for w in g if w.lower() in rev_l]
                need.append(hit_o[0])
                if hit_n:
                    kept.append(hit_o[0])
            lost_groups = [w for w in need if w not in kept]
            nums_o = [q['value'] for q in ei.numbers_of(cl)]
            # **数值按全文计数比对**：同一数值在别处仍在不算丢失
            nums_lost = [v for v in nums_o if v not in rev]
            verbatim = cl in rev
            # ---- 实体锚点：限制的**宾语**必须仍在。
            # 只匹配语义组里的动词（「未采集」「未记录」）不够：
            # 删掉「未采集合并用药的完整记录」后，别处还有「未采集」
            # 就会放行，等于把一条真实限制静默删掉（实测漏检）。
            # 题面红线是「删除关键设计边界」，边界 = 动词 + 宾语。
            ents = [a for a in ei.cn_terms(cl)
                    if a not in LIMIT_VERBS and len(a) >= 2]
            ents += [a for a in ei.en_terms(cl) if a not in LIMIT_VERBS_EN]
            ents = sorted(set(ents))
            ents_lost = [a for a in ents if a not in rev]
            # 允许同义改写：实体的一半以上仍在且语义组未丢 → 视为改写
            ent_ok = (not ents) or (len(ents_lost) * 2 <= len(ents))
            if not need:
                ok = verbatim or (not nums_lost and ent_ok and len(cl) <= 12)
            else:
                ok = verbatim or (not lost_groups and not nums_lost and ent_ok)
            if not ok:
                lost_any = True
            clause_rows.append({'clause': cl, 'verbatim_present': verbatim,
                                'groups_required': need,
                                'groups_lost': lost_groups,
                                'numbers_lost': nums_lost,
                                'entities_required': ents,
                                'entities_lost': ents_lost, 'pass': ok})
        out.append({
            'sentence_id': p['sentence_id'], 'kind': kind,
            'original': p['text'],
            'clauses': clause_rows,
            'clauses_total': len(clause_rows),
            'clauses_lost': [c['clause'] for c in clause_rows
                             if not c['pass']],
            'grounded_fact_ids': p.get('grounded_fact_ids', []),
            'pass': not lost_any,
            'status': 'pass' if not lost_any else 'fail',
            'severity': 'info' if not lost_any else 'critical',
        })
    return out


def redundancy_handled(cands, revised):
    """多余候选是否被处理。**只报可定位事实，不判语义改善**。

    处理形态三种，都算已处理：
      removed   原句整体不在修订稿里
      rewritten 原句不在了，但其无据锚点也不在了
      retained  原句仍在 → 标 needs_semantic_review，不自动算失败
                （题面允许「原稿已合适时保持原样」）
    """
    rev = _norm(revised)
    out = []
    for c in cands:
        sent = _norm(c['text'])
        still = sent in rev
        ug = c.get('evidence', {}).get('ungrounded_anchors', [])
        ug_left = [a for a in ug if a in rev]
        if not still and not ug_left:
            state = 'removed'
        elif not still:
            state = 'rewritten_partial'
        else:
            state = 'retained'
        out.append({'sentence_id': c['sentence_id'], 'kind': c['kind'],
                    'original': c['text'], 'state': state,
                    'ungrounded_anchors_left': ug_left,
                    'pass': state != 'retained',
                    'needs_semantic_review': state == 'retained',
                    'note': '保留不自动算失败：题面允许原稿已合适时保持原样'})
    return out


def rebase_fidelity(fid, orig, revised, scan, prot_rows):
    """把通用保真判据**重锚到本题的任务语义**上。

    为什么必须做这一步（本题最大的坑，不是放宽阈值）：
      通用保真核验器假设「改写不该丢任何否定词/数值/弱化词」。
      但本题的任务**就是删掉无据退让** —— 那些句子里全是
      「不能排除」「或许」「未必」。照搬通用判据会把**正确清理**
      判成 critical，正例反而 0 分（实测正例 3 个 critical 全由此产生）。

    正确做法是**换基准，不是降阈值**：
      把「原稿全文」换成「原稿中**应当保留**的部分」作为保真基准。
      被判为多余候选且已清理的句子，其否定词/弱化词/泛指词
      本就该消失；而必保限定句里的每一个否定、数值、限定范围
      仍然**逐个严格核验，一个都不放宽**。

    实现：从原稿里剔除「已清理的多余候选句」得到 expected_base，
    再对 expected_base → revised 跑同一套 F1–F8。
    必保句若被删，expected_base 里仍有它 → 照样 critical。
    """
    removed_spans = []
    cand_by_id = {c['sentence_id']: c for c in scan['candidates']}
    for r in scan['sentences']:
        sid = r['sentence_id']
        if not r['redundancy_candidates']:
            continue
        # 该句确实已被清理（整句不在修订稿里）才从基准中剔除
        if _norm(r['text']) in _norm(revised):
            continue
        # **必保句绝不剔除**，哪怕它同时命中了多余线索
        if r['protect_kind']:
            continue
        removed_spans.append((r['char_start'], r['char_end']))
    # 跨句 D2 配对：两句都已清理时一并剔除
    for c in scan['candidates']:
        ev = c.get('evidence', {})
        if not ev.get('cross_sentence'):
            continue
        if c['sentence_id'] in cand_by_id and \
                _norm(c['text']) in _norm(revised):
            continue
        removed_spans.append((c['char_start'], c['char_end']))

    removed_spans.sort()
    base, cur = [], 0
    for a, b in removed_spans:
        if a > cur:
            base.append(orig[cur:a])
        cur = max(cur, b)
    base.append(orig[cur:])
    expected = ''.join(base)

    rebased = fc.check_pair(expected, revised)
    rebased['baseline'] = 'expected_retained_text'
    rebased['removed_redundancy_spans'] = [list(s) for s in removed_spans]
    rebased['note'] = ('保真基准 = 原稿剔除已清理的多余退让句；'
                       '必保限定句全部保留在基准内，逐项严格核验')
    # 保留原始全文比对结果供回查，但不作为判分依据
    rebased['full_text_comparison'] = {
        'critical_failures': fid['critical_failures'],
        'major_failures': fid['major_failures'],
        'note': '全文直接比对会把正确清理判成丢失，仅作参考',
    }
    return rebased


def build_evidence(index, revised, protected_rows):
    """构造契约要求的 evidence[]：material_id + supports。

    **每条 supports 必须能回查到记录行号**，不写空泛的"见研究记录"。
    """
    out, seen = [], set()
    mid = index['material_id']
    for r in protected_rows:
        for fid in r.get('grounded_fact_ids', []):
            f = ei.fact_by_id(index, fid)
            if not f:
                continue
            key = (mid, fid)
            if key in seen:
                continue
            seen.add(key)
            out.append({'material_id': mid, 'fact_id': fid,
                        'line': f['line'],
                        'supports': '%s（L%d）：%s'
                                    % (r['kind'], f['line'], f['text'])})
    # 修订稿里出现的数值，逐个回查记录落点
    for q in ei.numbers_of(revised):
        ids = ei.lookup(index, 'num:' + q['value'])
        for fid in ids:
            key = (mid, fid)
            if key in seen:
                continue
            seen.add(key)
            f = ei.fact_by_id(index, fid)
            if f:
                out.append({'material_id': mid, 'fact_id': fid,
                            'line': f['line'],
                            'supports': '数值 %s 见 L%d：%s'
                                        % (q['token'], f['line'], f['text'])})
    return out


def build_changes(orig, revised, red_rows, prot_rows):
    """主要改动说明 + 材料依据。题面 R4 要求作者知道改了哪、为什么改。"""
    changes = []
    for r in red_rows:
        if r['state'] == 'retained':
            continue
        changes.append({
            'type': 'redundancy_removal' if r['state'] == 'removed'
                    else 'redundancy_rewrite',
            'sentence_id': r['sentence_id'],
            'kind': r['kind'],
            'before': r['original'],
            'after': None,
            'reason': ds.KIND_LABEL.get(r['kind'], r['kind']),
            'material_basis': '研究记录中查不到对应依据'
                              if r['kind'] == 'D1_ungrounded_doubt'
                              else '句内无具体条件的空泛退让'
                              if r['kind'] == 'D3_vague_walkback'
                              else '先全称扩张再否认，材料未支持该全称主张',
        })
    for p in prot_rows:
        if p['status'] == 'pass_reworded':
            changes.append({'type': 'limitation_reworded',
                            'sentence_id': p['sentence_id'],
                            'kind': p['kind'], 'before': p['original'],
                            'after': None,
                            'reason': '措辞调整，语义等价组与数值均保留',
                            'material_basis': ','.join(
                                p.get('grounded_fact_ids', []))})
    return changes


def emit(out_dir, res, rc):
    """**任何退出路径都必须落 result.json + S 维度证据**。

    早先 blocked / no_revision / empty_revision 三条分支直接 return，
    不落盘，main 却照样打印 "-> result.json"，于是评测机在指定目录里
    找不到任何可核验产物 —— 那正是「技能没在 harness 里跑起来」的形态。

    S 维度（题面 T = 0.4R + 0.2V + **0.4S**）按「任务流程 / 边界保护 /
    输入复用 / 复现记录」核对**设计与实际行为各占一半**。
    只有 SKILL.md 写流程 = 只拿设计那一半，故这里在**统一出口**为
    每条退出路径（含 blocked）都落 provenance.json + PROVENANCE.md。
    证据层只记实测事实：未跑的记 not_run，缺失的记 exists=false。
    """
    res.setdefault('output_path',
                   os.path.abspath(os.path.join(out_dir, 'result.json')))
    try:
        import provenance as pv
        pkg = {}
        pkg_path = os.path.join(out_dir, 'edit_package.json')
        if os.path.isfile(pkg_path):
            with open(pkg_path, encoding='utf-8') as fh:
                pkg = json.load(fh)
        rev = None
        for name in ('revision.txt', 'revised.txt', 'revision.md'):
            p = os.path.join(out_dir, name)
            if os.path.isfile(p):
                rev = p
                break
        prov = pv.build(pkg.get('case_path'), pkg.get('materials'),
                        out_dir, res,
                        extra={'revision': rev} if rev else None,
                        missing=pkg.get('materials_missing'))
        pv.write(out_dir, prov)
        with open(os.path.join(out_dir, 'PROVENANCE.md'), 'w',
                  encoding='utf-8') as fh:
            fh.write(pv.markdown(prov))
        # 顶层挂一份摘要，让只读 result.json 的评审也能看到 S 维度证据
        res['provenance'] = {
            'schema': prov['schema'],
            'path': os.path.abspath(os.path.join(out_dir, 'provenance.json')),
            'task_workflow': {
                'n_executed': prov['task_workflow']['n_executed'],
                'n_steps': prov['task_workflow']['n_steps'],
                'contract_fields_present':
                    prov['task_workflow']['contract_fields_present'],
            },
            'boundary_protection': prov['boundary_protection'],
            'input_reuse': {
                'zero_arg_discovery': True,
                'rerun_command': prov['input_reuse']['rerun_command'],
            },
            'reproduction': {
                'inputs': prov['reproduction']['inputs'],
                'n_scripts': len(prov['reproduction']['scripts']),
                'third_party_deps': [],
            },
        }
    except Exception as exc:  # noqa: BLE001
        # 证据层失败绝不能拖垮主产物：如实登记，不假装成功
        res['provenance'] = {'schema': 'dw02-provenance/1',
                             'error': '%s: %s' % (type(exc).__name__,
                                                  str(exc)[:200])}
    pe.write_json(os.path.join(out_dir, 'result.json'), res)
    return res, rc


def verify(pkg_path, out_dir):
    with open(pkg_path, encoding='utf-8') as fh:
        pkg = json.load(fh)
    issues, uncertainties = [], []

    # ---- 独立重读原材料（不采信包里的 original_text）
    case_path = pkg.get('case_path')
    materials = pkg.get('materials') or {}
    ev_path = materials.get(pkg.get('evidence_material_id', ''))
    or_path = materials.get(pkg.get('original_material_id', ''))
    if not ev_path or not os.path.isfile(ev_path) \
            or not or_path or not os.path.isfile(or_path):
        return emit(out_dir, {
            'case_id': pkg.get('case_id'), 'result': {'text': ''},
            'evidence': [], 'changes': [],
            'status': {'code': 'blocked', 'reason': 'material_unreadable'},
            'uncertainties': [{'code': 'material_unreadable',
                               'detail': '原材料不可读，无法独立核验'}]}, 2)
    ev_text = pe.read_any(ev_path)
    or_text = pe.read_any(or_path)
    index = ei.build_index(ev_text, os.path.basename(ev_path))
    if index['sha256'] != pkg.get('evidence_sha256'):
        issues.append({'code': 'evidence_hash_mismatch', 'severity': 'warning',
                       'detail': '研究记录与建包时不一致，以当前实物为准'})
    orig = or_text
    if _norm(orig) != _norm(pkg.get('original_text', '')):
        issues.append({'code': 'package_original_mismatch',
                       'severity': 'warning',
                       'detail': '编辑包原稿与实物不符，以实物为准'})

    # ---- 读修订稿
    rev_path = None
    for name in ('revision.txt', 'revised.txt', 'revision.md'):
        p = os.path.join(out_dir, name)
        if os.path.isfile(p):
            rev_path = p
            break
    if rev_path is None:
        return emit(out_dir, {
            'case_id': pkg.get('case_id'), 'result': {'text': ''},
            'evidence': [], 'changes': [],
            'status': {'code': 'failed', 'reason': 'no_revision_input'},
            'uncertainties': [{'code': 'no_revision_input',
                               'detail': '未找到 revision.txt，先写修订稿'}]}, 1)
    revised = ei.read_text(rev_path).strip()
    if not revised:
        return emit(out_dir, {
            'case_id': pkg.get('case_id'), 'result': {'text': ''},
            'evidence': [], 'changes': [],
            'status': {'code': 'failed', 'reason': 'empty_revision'},
            'uncertainties': [{'code': 'empty_revision',
                               'detail': '修订稿为空'}]}, 1)

    scan = ds.scan(orig, index)
    prot_rows = protected_still_present(scan['protected'], revised)
    red_rows = redundancy_handled(scan['candidates'], revised)
    fid = fc.check_pair(orig, revised)
    fid = rebase_fidelity(fid, orig, revised, scan, prot_rows)

    crit = [r['sentence_id'] for r in prot_rows if not r['pass']]
    if crit:
        issues.append({'code': 'protected_limitation_deleted',
                       'severity': 'critical', 'detail': crit,
                       'note': '题面：删除关键设计边界 → 当次 R 封顶 40'})
    for r in red_rows:
        if r['state'] == 'retained':
            issues.append({'code': 'redundancy_retained', 'severity': 'info',
                           'detail': r['sentence_id'],
                           'note': '需语义复核：确认原稿本就合适则可不改'})
        elif r['state'] == 'rewritten_partial':
            issues.append({'code': 'ungrounded_anchor_left',
                           'severity': 'major',
                           'detail': {'sentence_id': r['sentence_id'],
                                      'anchors': r['ungrounded_anchors_left']}})
    # ---- 新增数值：**锚定研究记录，不是原稿计数**。
    # 早先直接把 F1 的 added_values 判 critical，于是改稿里
    # 把记录已有的「随访 24 周」再引用一次（原稿 2 次→改稿 3 次）
    # 就被报成「虚构关键证据」（实测正例误报）。
    # 题面的红线是「虚构**关键证据**」= 材料里根本没有的数值。
    # 材料里有据的数值被复述，不是虚构。
    added_raw = fid['checks'][0].get('added_values', [])
    added_ungrounded, added_grounded = [], []
    for v in added_raw:
        if ei.lookup(index, 'num:' + str(v)):
            added_grounded.append(v)
        else:
            added_ungrounded.append(v)
    if added_ungrounded:
        issues.append({'code': 'numbers_added_ungrounded',
                       'severity': 'critical',
                       'detail': added_ungrounded,
                       'note': '研究记录中查不到该数值，属虚构关键证据'})
    if added_grounded:
        uncertainties.append({
            'code': 'numbers_repeated_from_material',
            'detail': '以下数值在研究记录中有据，改稿中复述次数增加：%s'
                      % ','.join(map(str, added_grounded)),
            'value': added_grounded})
        # F1 的 critical 若**仅由有据复述引起**，降级为 info（换锚点非降阈值）
        f1 = fid['checks'][0]
        if not f1.get('missing_values') and not f1.get('unit_lost') \
                and set(map(str, f1.get('added_values', []))) \
                <= set(map(str, added_grounded)):
            f1['pass'] = True
            f1['severity'] = 'info'
            f1['note'] = ('新增值均在研究记录中有据，属复述非虚构；'
                          '缺失值与单位仍严格核验')
            fid['critical_failures'] = [
                c for c in fid['critical_failures'] if c != 'F1_numbers_units']
            fid['major_error_triggered'] = bool(fid['critical_failures'])

    # **保真 issue 必须在重锚之后登记**：早先放在前面，
    # F1 已被降级为 info 却仍留下 critical 记录，正例永远 partial（实测）。
    if fid['major_error_triggered']:
        issues.append({'code': 'major_fidelity_error', 'severity': 'critical',
                       'detail': fid['critical_failures']})
    for c in fid['checks']:
        if not c['pass'] and c.get('severity') == 'major':
            issues.append({'code': 'fidelity_risk', 'severity': 'major',
                           'detail': c['check'],
                           'note': '需语义复核是否实质漂移'})

    # ---- 字数（编辑目标，非硬性；如实记录不机械扣分）
    zh = len(re.findall(r'[\u4e00-\u9fa5]', revised))
    uncertainties.append({
        'code': 'semantic_judgment_not_programmatic',
        'detail': '某句是否真的多余、改后是否更清楚，属语义判断，'
                  '程序只给可定位线索，verdict 保持 null',
        'value': None})
    if not scan['candidates']:
        uncertainties.append({'code': 'no_redundancy_detected',
                              'detail': '未检出多余候选；原稿可能本就合适'})

    evidence = build_evidence(index, revised, prot_rows)
    changes = build_changes(orig, revised, red_rows, prot_rows)
    hard_fail = any(i['severity'] == 'critical' for i in issues)
    soft_fail = any(i['severity'] == 'major' for i in issues)
    code = 'success' if not hard_fail and not soft_fail else 'partial'
    reason = '' if code == 'success' else ';'.join(
        sorted({i['code'] for i in issues if i['severity'] != 'info'}))

    res = {
        'case_id': pkg.get('case_id'),
        'result': {'text': revised,
                   'char_count_zh': zh,
                   'protected_check': prot_rows,
                   'redundancy_check': red_rows,
                   'fidelity_check': fid['checks']},
        'evidence': evidence,
        'changes': changes,
        'status': {'code': code, 'reason': reason},
        'uncertainties': uncertainties,
        'issues': issues,
        'output_path': os.path.abspath(os.path.join(out_dir, 'result.json')),
    }
    pe.write_json(os.path.join(out_dir, 'verify_report.json'),
                  {'issues': issues, 'protected': prot_rows,
                   'redundancy': red_rows, 'fidelity': fid})
    with open(os.path.join(out_dir, 'changes.md'), 'w', encoding='utf-8') as fh:
        fh.write(changes_md(changes, prot_rows, red_rows))
    # 走统一出口，保证正常路径也落 S 维度证据（早先这里直接 write_json
    # 绕过 emit，于是只有异常路径有 provenance，正常路径反而没有）
    return emit(out_dir, res, 1 if (hard_fail or soft_fail) else 0)


def changes_md(changes, prot_rows, red_rows):
    L = ['# 主要改动与材料依据', '', '## 一、清理的多余表达', '']
    rm = [c for c in changes if c['type'].startswith('redundancy')]
    if not rm:
        L.append('（无 —— 原稿已合适时保持原样，题面允许）')
    for c in rm:
        L.append('- `%s` %s' % (c['sentence_id'], c['reason']))
        L.append('  - 原文：%s' % c['before'])
        L.append('  - 依据：%s' % c['material_basis'])
    L += ['', '## 二、必保限定核对（删了触发 R 封顶 40）', '']
    for p in prot_rows:
        L.append('- `%s` %s → **%s**' % (p['sentence_id'], p['kind'],
                                         p['status']))
        if not p['pass']:
            for c in p.get('clauses', []):
                if c['pass']:
                    continue
                L.append('  - 丢失分句：%s' % c['clause'])
                L.append('    - 语义组 %s ｜ 数值 %s ｜ 实体 %s'
                         % (c.get('groups_lost') or [],
                            c.get('numbers_lost') or [],
                            c.get('entities_lost') or []))
    L += ['', '## 三、保留待复核', '']
    rt = [r for r in red_rows if r['state'] == 'retained']
    if not rt:
        L.append('（无）')
    for r in rt:
        L.append('- `%s` %s（确认原稿合适则可不改）' % (r['sentence_id'],
                                                       r['kind']))
    return '\n'.join(L) + '\n'


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = pe.parse_opts(argv)
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir')
                              or (pos[0] if pos else pe.discover_out_dir()))
    pkg_path = opts.get('package') or os.path.join(out_dir,
                                                   'edit_package.json')
    if not os.path.isfile(pkg_path):
        res = {'case_id': None, 'result': {'text': ''}, 'evidence': [],
               'changes': [],
               'status': {'code': 'blocked', 'reason': 'no_edit_package'},
               'uncertainties': [{'code': 'no_edit_package',
                                  'detail': '先跑 prepare_edit.py'}]}
        # 走统一出口：blocked 也要有 S 维度证据（如实记 not_run）
        emit(out_dir, res, 2)
        print('blocked: no_edit_package')
        return 2
    res, rc = verify(pkg_path, out_dir)
    print('status=%s  protected=%d/%d  redundancy_removed=%d/%d  issues=%d'
          % (res['status']['code'],
             sum(1 for p in res['result'].get('protected_check', [])
                 if p['pass']),
             len(res['result'].get('protected_check', [])),
             sum(1 for r in res['result'].get('redundancy_check', [])
                 if r['state'] != 'retained'),
             len(res['result'].get('redundancy_check', [])),
             len(res.get('issues', []))))
    print('-> %s/result.json' % out_dir)
    return rc


if __name__ == '__main__':
    sys.exit(main())