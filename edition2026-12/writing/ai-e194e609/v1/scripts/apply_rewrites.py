#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Agent 写好的改写稿**确定性写回**编辑包，供 verify_rewrite.py 核验。

为什么必须有这一步（不是可有可无的糖）：
  没有它时，SKILL.md 只能写「把 rewrite 字段填成成稿」，
  Agent 就得自己写一段 JSON 读写代码去改 rewrite_package.json。
  那既烧预算（64 请求 / 900 秒），又容易出错：
  写错键名、覆盖整包、把 out_of_scope_paras 一起改掉、
  JSON 里的中文引号导致解析失败 —— 任何一种都会让本题拿不到可核验产物。
  这一步把「填字段」变成一条命令，Agent 只需产出纯文本。

三种输入形态（自动识别，零参数也能跑）：
  1) 分隔文本 rewrites.txt —— **最省 token，推荐**：
         === E01 ===
         （改写正文，可多行）
         === E02 ===
         ...
     也接受 `## E01` / `E01:` / `[E01]` 作为分隔头。
  2) JSON 映射 {"E01": "...", ...}
  3) JSON 数组 [{"target_id": "E01", "rewrite": "..."}, ...]
     或直接是完整编辑包（含 targets[].rewrite）。

安全约束（都实测过）：
  - **只写 targets[].rewrite**，包内其他字段一律不动（原文/锁定串/范围）。
  - 未知编号 → 显式报错，不静默丢弃、不新建目标（防止改到作者要求表）。
  - 目标缺改写 → 如实登记 missing，**不编造内容**、不拿原文冒充改写。
  - 空正文（只有空白）视为未提供，不写入空串假装完成。
  - 原包先备份 rewrite_package.orig.json，可回退。

退出码：0 全部目标已填 / 1 有 issue（仍写回已提供的部分）/ 2 blocked
"""
import json
import os
import re
import sys

EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2
DEFAULT_OUT_DIRS = ('/app/output', '/output', './output')
SKIP_DIRS = ('__pycache__', '.git', 'node_modules', 'selftest',
             '_seed1', '_seed999')
# 分隔头：=== E01 === / ## E01 / E01: / [E01] / --- E01 ---
HEAD_RE = re.compile(
    r'^\s*(?:={2,}|-{2,}|#{1,6}\s*|\[)?\s*(E\d{2})\s*'
    r'(?:={2,}|-{2,}|\]|[:：])?\s*$')
INLINE_HEAD_RE = re.compile(r'^\s*(E\d{2})\s*[:：]\s*(.*)$')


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
    """只在本次输出目录里找（含直接子目录）。

    **不扫当前目录整棵树**：那会捡到别的工作区的同名文件，
    于是"本轮没有产物"被误判成"有产物"（这个坑在 verify 里踩过）。
    """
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
    res = {'stage': 'apply_rewrites', 'status': 'blocked',
           'reason': reason, 'detail': detail,
           'output_dir': os.path.abspath(out_dir)}
    p = os.path.join(out_dir, 'apply_report.json')
    jdump(p, res)
    print('BLOCKED %s: %s' % (reason, detail))
    return EXIT_BLOCKED


def parse_delimited(text):
    """解析分隔文本 → {编号: 正文}。

    正文允许跨多行（改写稿常常是多句），遇到下一个分隔头才结束。
    行内形式 `E01: 正文` 也支持，但若后面还有非分隔行，一并追加。
    """
    out, cur, buf = {}, None, []
    for line in text.splitlines():
        m = HEAD_RE.match(line)
        if m:
            if cur is not None:
                out[cur] = '\n'.join(buf).strip()
            cur, buf = m.group(1), []
            continue
        m2 = INLINE_HEAD_RE.match(line)
        if m2:
            # **行内头 `E02: 正文` 在任何位置都要开启新段**。
            # 早先加了 `cur is None` 条件，于是只有第一段被识别，
            # 后面 E02…E08 全被当成 E01 的正文追加进去（实测 8 段只填 1 段）。
            # 独占一行且行首就是编号+冒号，是分隔头而不是正文。
            if cur is not None:
                out[cur] = '\n'.join(buf).strip()
            cur, buf = m2.group(1), [m2.group(2)]
            continue
        if cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = '\n'.join(buf).strip()
    return {k: v for k, v in out.items() if v.strip()}


def parse_rewrites(path):
    """返回 (mapping, form, err)。识别不了就如实报错，不猜。"""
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
        if isinstance(obj, dict):
            if 'targets' in obj and isinstance(obj['targets'], list):
                m = {t.get('target_id'): t.get('rewrite')
                     for t in obj['targets']
                     if t.get('target_id') and t.get('rewrite')}
                return {k: str(v).strip() for k, v in m.items()
                        if str(v).strip()}, 'package_json', None
            m = {k: str(v).strip() for k, v in obj.items()
                 if re.fullmatch(r'E\d{2}', str(k)) and str(v).strip()}
            if m:
                return m, 'map_json', None
        if isinstance(obj, list):
            m = {}
            for it in obj:
                if isinstance(it, dict):
                    tid = it.get('target_id') or it.get('id')
                    rw = it.get('rewrite') or it.get('text')
                    if tid and rw and str(rw).strip():
                        m[str(tid)] = str(rw).strip()
            if m:
                return m, 'list_json', None
        # JSON 看着像但没解析出编号 → 落到分隔文本再试一次
    m = parse_delimited(raw)
    if m:
        return m, 'delimited_text', None
    return None, None, '无法从该文件识别出任何 E0X 改写稿'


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
    # 与 extract_targets.py / verify_rewrite.py 接口一致：--out / --out-dir。
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir') or
                              discover_out_dir())
    os.makedirs(out_dir, exist_ok=True)

    pkg_path = opts.get('package') or find_in(out_dir, 'rewrite_package.json')
    if not pkg_path or not os.path.isfile(pkg_path):
        return blocked(out_dir, 'no_rewrite_package',
                       '未找到 rewrite_package.json，请先运行 extract_targets.py')
    try:
        pkg = json.load(open(pkg_path, encoding='utf-8'))
    except Exception as e:
        return blocked(out_dir, 'package_unreadable', str(e)[:200])
    targets = pkg.get('targets') or []
    if not targets:
        return blocked(out_dir, 'no_targets_in_package', '编辑包里没有目标段落')

    # 改写稿来源：显式 --rewrites > 位置参数 > 输出目录内常见文件名
    src = opts.get('rewrites') or (pos[0] if pos else None)
    form = None
    if not src:
        for name in ('rewrites.txt', 'rewrites.md', 'rewrites.json',
                     'rewrite_drafts.txt', 'rewrites_draft.json'):
            src = find_in(out_dir, name)
            if src:
                break
    mapping = {}
    issues = []
    if src and os.path.isfile(src):
        mapping, form, err = parse_rewrites(src)
        if err:
            issues.append({'code': 'rewrites_unparsable', 'severity': 'error',
                           'detail': '%s: %s' % (src, err)})
            mapping = {}
    else:
        # 也允许包内已填好（Agent 直接改了包）——此时无需外部文件
        prefilled = {t['target_id']: t['rewrite'] for t in targets
                     if t.get('rewrite') and str(t['rewrite']).strip()}
        if prefilled:
            mapping, form = prefilled, 'prefilled_in_package'
        else:
            issues.append({'code': 'no_rewrites_input', 'severity': 'error',
                           'detail': '未找到改写稿文件（rewrites.txt / '
                                     'rewrites.json），包内 rewrite 也都为空。'
                                     '请先把逐段成稿写入 rewrites.txt。'})

    known = {t['target_id'] for t in targets}
    unknown = sorted(set(mapping) - known)
    if unknown:
        # **不静默丢弃、不新建目标**：未知编号可能指向作者要求表，
        # 悄悄写进去就等于改了不该改的对象。
        issues.append({'code': 'unknown_target_id', 'severity': 'error',
                       'detail': '改写稿含编辑包中不存在的编号 %s；'
                                 '已拒绝写入，请核对目标编号' % unknown})

    # 备份原包（可回退），只在首次备份，避免二次运行覆盖真正的原始包
    bak = os.path.join(os.path.dirname(pkg_path), 'rewrite_package.orig.json')
    if not os.path.isfile(bak):
        jdump(bak, pkg)

    filled, missing = [], []
    for t in targets:
        tid = t['target_id']
        rw = mapping.get(tid)
        if rw and str(rw).strip():
            # **只动 rewrite / rewrite_status 两个键**，其余字段原样保留
            t['rewrite'] = str(rw).strip()
            t['rewrite_status'] = 'provided'
            filled.append(tid)
        else:
            if not (t.get('rewrite') and str(t['rewrite']).strip()):
                t['rewrite'] = None
                t['rewrite_status'] = 'pending'
                missing.append(tid)
                issues.append({'code': 'rewrite_missing', 'severity': 'error',
                               'target': tid,
                               'detail': '该目标未提供改写稿；如实登记缺失，'
                                         '不编造、不拿原文冒充改写'})
            else:
                t['rewrite_status'] = 'provided'
                filled.append(tid)

    pkg['apply'] = {'form': form, 'source': os.path.abspath(src) if src else None,
                    'filled': filled, 'missing': missing,
                    'unknown_rejected': unknown}
    jdump(pkg_path, pkg)

    status = 'success' if not issues else 'partial'
    rep = {'stage': 'apply_rewrites', 'status': status,
           'package_path': os.path.abspath(pkg_path),
           'backup_path': os.path.abspath(bak),
           'rewrites_source': os.path.abspath(src) if src else None,
           'input_form': form, 'target_count': len(targets),
           'filled': filled, 'missing': missing,
           'unknown_rejected': unknown, 'issues': issues,
           'next': 'python3 verify_rewrite.py'}
    jdump(os.path.join(out_dir, 'apply_report.json'), rep)
    print('APPLY %s | targets=%d filled=%d missing=%s unknown=%s form=%s'
          % (status, len(targets), len(filled), missing or 'none',
             unknown or 'none', form))
    print('package -> %s' % os.path.abspath(pkg_path))
    return EXIT_OK if not issues else EXIT_ISSUES


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))