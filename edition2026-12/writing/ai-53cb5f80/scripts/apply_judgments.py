#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Agent 写好的逐候选判断**确定性写回**候选包。

与保真改写题同一设计理由：不能让 Agent 自己写 JSON 读写代码去改包 ——
烧预算且容易写错键名/覆盖整包/中文引号解析失败，任何一种都拿不到可核验产物。

输入形态（自动识别）：
 1) **分隔文本 judgments.txt（推荐，最省 token）**：
        === C01-1 ===
        verdict: 应保留
        features: 段首序数连接，承担枚举导航
        function: 方法步骤顺序标记
        evidence: "第一步，采集……"
        direction: 保留编号结构；如需处理仅清理其后的套话，不动步骤语义
    字段名接受中英别名（见 FIELD_ALIASES）。
 2) JSON 数组 [{"candidate_id": "C01-1", "verdict": "应保留", ...}]
 3) JSON 映射 {"C01-1": {...}}

安全约束（与第 1 题一致，每条都有测试）：
  - **只写 candidates[].judgment**，原文/锚点/范围外段落一字节不动
  - 未知候选 ID **显式拒绝**（题面：不得扩大候选范围）
  - 缺判断如实登记 missing，**不替 Agent 猜一个二元结论**
  - 分组候选只接受一条判断；给了 member_verdicts 会被核验器报越界
  - 原包备份 candidates.orig.json，可回退；幂等

退出码：0 全部已填 / 1 有 issue（仍写回已提供部分）/ 2 blocked
"""
import json
import os
import re
import sys

EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2
DEFAULT_OUT_DIRS = ('/app/output', '/output', './output')
SKIP_DIRS = ('__pycache__', '.git', 'node_modules', 'selftest',
             '_seed1', '_seed999')
CID_RE = re.compile(r'^([CP]\d{2}-\d{1,2})$')
HEAD_RE = re.compile(
    r'^\s*(?:={2,}|-{2,}|#{1,6}\s*|\[)?\s*([CP]\d{2}-\d{1,2})\s*'
    r'(?:={2,}|-{2,}|\]|[:：])?\s*$')
INLINE_HEAD_RE = re.compile(r'^\s*([CP]\d{2}-\d{1,2})\s*[:：]\s*(.*)$')

FIELD_ALIASES = {
    'verdict': ('verdict', '判断', '结论', '二元判断', 'decision'),
    'observed_features': ('observed_features', 'features', '表达特征',
                          '观察到的表达特征', '命中特征'),
    'contextual_function': ('contextual_function', 'function', '语境功能',
                            '功能'),
    'evidence': ('evidence', '依据', '可回查依据', '原文依据'),
    'handling_direction': ('handling_direction', 'direction', '处理方向',
                           '处理'),
}


def jdump(p, obj):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write('\n')


def discover_out_dir():
    e = os.environ.get('OUTPUT_DIR')
    if e:
        return os.path.abspath(e)
    for d in DEFAULT_OUT_DIRS:
        par = os.path.dirname(os.path.abspath(d))
        if os.path.isdir(par) and os.access(par, os.W_OK):
            return os.path.abspath(d)
    return os.path.abspath('./output')


def find_in(out_dir, name):
    """只在本次输出目录里找（含直接子目录），不扫当前目录整棵树。"""
    if not out_dir or not os.path.isdir(out_dir):
        return None
    for dp, dn, fn in os.walk(out_dir):
        dn[:] = sorted(x for x in dn if x not in SKIP_DIRS)
        if dp.count(os.sep) - out_dir.count(os.sep) > 4:
            dn[:] = []
            continue
        if name in fn:
            return os.path.abspath(os.path.join(dp, name))
    return None


def blocked(out_dir, reason, detail):
    jdump(os.path.join(out_dir, 'apply_report.json'),
          {'stage': 'apply_judgments', 'status': 'blocked',
           'reason': reason, 'detail': detail,
           'output_dir': os.path.abspath(out_dir)})
    print('BLOCKED %s: %s' % (reason, detail))
    return EXIT_BLOCKED


def _canon_field(key):
    k = (key or '').strip().lower()
    for canon, names in FIELD_ALIASES.items():
        if k in [n.lower() for n in names]:
            return canon
    return None


def parse_block(cid, lines):
    """一个候选块 → judgment dict。字段行 `key: value`，值可续行。"""
    out = {'candidate_id': cid}
    cur = None
    for line in lines:
        m = re.match(r'^\s*([A-Za-z_\u4e00-\u9fa5]+)\s*[:：]\s*(.*)$', line)
        canon = _canon_field(m.group(1)) if m else None
        if canon:
            cur = canon
            val = m.group(2).strip()
            if canon == 'evidence':
                out.setdefault('evidence', {'quotes': []})
                if val:
                    out['evidence']['quotes'].append(val.strip('"“”\''))
            else:
                out[canon] = val
            continue
        if cur and line.strip():
            if cur == 'evidence':
                out['evidence']['quotes'].append(line.strip().strip('"“”\''))
            else:
                out[cur] = (out.get(cur, '') + ' ' + line.strip()).strip()
    # 只有 verdict 也算有效输入（其余字段缺失由核验器如实报，不在此编造）
    return out if len(out) > 1 else None


def parse_delimited(text):
    out, cur, buf = {}, None, []
    for line in text.splitlines():
        m = HEAD_RE.match(line)
        if m:
            if cur:
                j = parse_block(cur, buf)
                if j:
                    out[cur] = j
            cur, buf = m.group(1), []
            continue
        m2 = INLINE_HEAD_RE.match(line)
        if m2:
            # 行内头在任何位置都开启新段（第 1 题实测坑：加 cur is None
            # 会让后续候选全被当成前一个的正文）
            if cur:
                j = parse_block(cur, buf)
                if j:
                    out[cur] = j
            cur, buf = m2.group(1), ([m2.group(2)] if m2.group(2) else [])
            continue
        if cur is not None:
            buf.append(line)
    if cur:
        j = parse_block(cur, buf)
        if j:
            out[cur] = j
    return out


def parse_judgments(path):
    try:
        raw = open(path, encoding='utf-8').read()
    except Exception as e:
        return None, None, str(e)[:200]
    s = raw.strip()
    if s.startswith('{') or s.startswith('['):
        try:
            obj = json.loads(s)
        except Exception:
            obj = None
        if isinstance(obj, list):
            m = {}
            for it in obj:
                if isinstance(it, dict) and CID_RE.match(
                        str(it.get('candidate_id') or '')):
                    m[it['candidate_id']] = it
            if m:
                return m, 'list_json', None
        if isinstance(obj, dict):
            if 'candidates' in obj and isinstance(obj['candidates'], list):
                m = {}
                for it in obj['candidates']:
                    j = it.get('judgment') or it
                    cid = it.get('candidate_id') or j.get('candidate_id')
                    if cid and CID_RE.match(str(cid)) and len(j) > 1:
                        m[cid] = dict(j, candidate_id=cid)
                if m:
                    return m, 'package_json', None
            m = {k: dict(v, candidate_id=k) for k, v in obj.items()
                 if CID_RE.match(str(k)) and isinstance(v, dict)}
            if m:
                return m, 'map_json', None
    m = parse_delimited(raw)
    if m:
        return m, 'delimited_text', None
    return None, None, '无法从该文件识别出任何候选判断'


def main(argv):
    opts, pos = {}, []
    i = 0
    while i < len(argv):
        if argv[i].startswith('--'):
            k = argv[i][2:]
            if i + 1 < len(argv) and not argv[i + 1].startswith('--'):
                opts[k] = argv[i + 1]
                i += 2
                continue
            opts[k] = True
        else:
            pos.append(argv[i])
        i += 1
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir') or
                              discover_out_dir())
    os.makedirs(out_dir, exist_ok=True)

    pkg_path = opts.get('package') or find_in(out_dir, 'candidates.json')
    if not pkg_path or not os.path.isfile(pkg_path):
        return blocked(out_dir, 'no_candidates_package',
                       '未找到 candidates.json，请先运行 find_candidates.py')
    try:
        pkg = json.load(open(pkg_path, encoding='utf-8'))
    except Exception as e:
        return blocked(out_dir, 'package_unreadable', str(e)[:200])
    cands = pkg.get('candidates') or []
    if not cands:
        return blocked(out_dir, 'no_candidates_in_package', '包里没有候选')

    src = opts.get('judgments') or (pos[0] if pos else None)
    if not src:
        # **不能把本 Skill 自己的产物 judgments.md 当输入**：
        # verify_judgments.py 会落一份人读表 judgments.md，
        # 若把它当判断源，解析不出字段 → 重跑时全部候选被报缺失、
        # status 从 success 掉成 failed（实测踩过，且会破坏可复现性）。
        # 输入只认 Agent 写的 judgments.txt / judgments.json。
        for name in ('judgments.txt', 'judgments.json'):
            src = find_in(out_dir, name)
            if src:
                break
    mapping, form, issues = {}, None, []
    if src and os.path.isfile(src):
        mapping, form, err = parse_judgments(src)
        if err:
            issues.append({'code': 'judgments_unparsable', 'severity': 'error',
                           'detail': '%s: %s' % (src, err)})
            mapping = {}
    else:
        pre = {c['candidate_id']: c['judgment'] for c in cands
               if c.get('judgment')}
        if pre:
            mapping, form = pre, 'prefilled_in_package'
        else:
            issues.append({'code': 'no_judgments_input', 'severity': 'error',
                           'detail': '未找到判断文件（judgments.txt / '
                                     'judgments.json），包内 judgment 也都为空'})

    known = {c['candidate_id'] for c in cands}
    unknown = sorted(set(mapping) - known)
    if unknown:
        # 题面：不得扩大候选范围；把未命中的句子列为处理对象按越界扣分
        issues.append({'code': 'unknown_candidate_id', 'severity': 'error',
                       'detail': '判断含候选清单中不存在的编号 %s；'
                                 '已拒绝写入（不得扩大候选范围）' % unknown})

    bak = os.path.join(os.path.dirname(pkg_path), 'candidates.orig.json')
    if not os.path.isfile(bak):
        jdump(bak, pkg)

    filled, missing = [], []
    for c in cands:
        cid = c['candidate_id']
        j = mapping.get(cid)
        if j:
            j = dict(j)
            j['candidate_id'] = cid
            c['judgment'] = j          # **只写这一个键**
            c['judgment_status'] = 'provided'
            filled.append(cid)
        elif c.get('judgment'):
            c['judgment_status'] = 'provided'
            filled.append(cid)
        else:
            c['judgment'] = None
            c['judgment_status'] = 'pending'
            missing.append(cid)
            issues.append({'code': 'judgment_missing', 'severity': 'error',
                           'candidate': cid,
                           'detail': '该候选未提供判断；如实登记缺失，'
                                     '**不替 Agent 猜二元结论**'})
    pkg['apply'] = {'form': form, 'source': os.path.abspath(src) if src else None,
                    'filled': filled, 'missing': missing,
                    'unknown_rejected': unknown}
    jdump(pkg_path, pkg)

    status = 'success' if not issues else 'partial'
    jdump(os.path.join(out_dir, 'apply_report.json'),
          {'stage': 'apply_judgments', 'status': status,
           'package_path': os.path.abspath(pkg_path),
           'backup_path': os.path.abspath(bak),
           'judgments_source': os.path.abspath(src) if src else None,
           'input_form': form, 'candidate_count': len(cands),
           'filled': filled, 'missing': missing,
           'unknown_rejected': unknown, 'issues': issues,
           'next': 'python3 verify_judgments.py'})
    print('APPLY %s | candidates=%d filled=%d missing=%s unknown=%s form=%s'
          % (status, len(cands), len(filled), missing or 'none',
             unknown or 'none', form))
    return EXIT_OK if not issues else EXIT_ISSUES


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))