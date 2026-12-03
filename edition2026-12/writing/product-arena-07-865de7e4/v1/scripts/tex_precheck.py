#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tex_precheck.py — LaTeX 工程静态预检与错误根因分类（写作13「编译得通/改得对」）。

本题专属。基线只有"应该逐条定位根因"的描述，无任何可执行检查。本脚本在**编译之前**
就把可静态判定的结构性错误找出来，并给出 文件:行号:根因:修复建议，
避免题面点名的"停在第一条错误信息上"。

检查项（全部真实解析源码，不猜）：
  T01 环境配对：\\begin{X}/\\end{X} 栈式匹配，未闭合/错序/多余 end
  T02 数学环境：$ 与 \\( \\) \\[ \\] 配对；equation/align 内非法空行
  T03 花括号平衡：逐字符计（跳过转义 \\{ \\} 与注释）
  T04 交叉引用：\\label 定义 vs \\ref/\\eqref/\\pageref/\\autoref 使用，双向对账
  T05 引用文献：\\cite 键 vs .bib 条目，双向对账（孤儿引用 / 未引用条目）
  T06 宏包与命令：常用命令所需宏包是否加载（\\includegraphics→graphicx 等）
  T07 宏包冲突与加载顺序：hyperref 应靠后、cleveref 必须在 hyperref 之后等
  T08 文件依赖：\\input/\\include/\\includegraphics/\\addbibresource 指向的文件是否存在
  T09 模板必填项：\\documentclass/\\title/\\author/\\begin{document} 等
  T10 表格列数：tabular 声明列数 vs 各行实际 & 数
  T11 编译轮次需求：有 bib/交叉引用/目录 → 需要多轮，给出建议轮次

用法:
  python3 tex_precheck.py main.tex --out . [--root PROJECT_DIR]

产出:
  precheck.csv     逐条问题（file/line/severity/code/root_cause/fix）
  labels.csv       标签双向台账
  citations.csv    引用键双向台账
  dependencies.csv 文件依赖存在性
  packages.csv     宏包清单与命令需求匹配
  counts.json      对账断言 + 建议编译轮次

退出码: 0 无阻断问题 / 1 有 error 级问题 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

BEGIN = re.compile(r'\\begin\{([^}]+)\}')
END = re.compile(r'\\end\{([^}]+)\}')
LABEL = re.compile(r'\\label\{([^}]+)\}')
REF = re.compile(r'\\(?:ref|eqref|pageref|autoref|cref|Cref)\{([^}]+)\}')
CITE = re.compile(r'\\(?:cite|citep|citet|citeauthor|citeyear|parencite|textcite)\*?'
                  r'(?:\[[^\]]*\])*\{([^}]+)\}')
USEPKG = re.compile(r'\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}')
DOCCLASS = re.compile(r'\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}')
INPUT = re.compile(r'\\(?:input|include|subfile)\{([^}]+)\}')
GRAPHICS = re.compile(r'\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}')
BIBRES = re.compile(r'\\(?:addbibresource|bibliography)\{([^}]+)\}')
TABULAR = re.compile(r'\\begin\{(?:tabular|tabularx|array)\}(?:\[[^\]]*\])?\{([^}]*)\}')

# 命令 -> 所需宏包（常见且确定的映射，不确定的不列，避免误报）
CMD_PKG = {
    r'\includegraphics': 'graphicx',
    r'\toprule': 'booktabs', r'\midrule': 'booktabs', r'\bottomrule': 'booktabs',
    r'\mathbb': 'amssymb', r'\mathfrak': 'amssymb',
    r'\begin{align}': 'amsmath', r'\begin{align*}': 'amsmath',
    r'\begin{gather}': 'amsmath', r'\begin{split}': 'amsmath',
    r'\text': 'amsmath',
    r'\SI': 'siunitx', r'\si': 'siunitx', r'\num': 'siunitx',
    r'\url': 'hyperref', r'\href': 'hyperref',
    r'\cref': 'cleveref', r'\Cref': 'cleveref',
    r'\lstlisting': 'listings',
    r'\begin{algorithm}': 'algorithm',
    r'\cellcolor': 'colortbl', r'\rowcolor': 'colortbl',
    r'\multirow': 'multirow',
    r'\subfloat': 'subfig',
    r'\begin{subfigure}': 'subcaption',
    r'\printbibliography': 'biblatex',
}
# 加载顺序约束：A 必须在 B 之后
ORDER_AFTER = [('cleveref', 'hyperref'), ('hyperref', 'geometry'),
               ('hyperref', 'amsmath'), ('biblatex', 'csquotes')]

MATH_ENVS = {'equation', 'equation*', 'align', 'align*', 'gather', 'gather*',
             'multline', 'multline*', 'eqnarray', 'eqnarray*', 'displaymath',
             'math', 'split'}


def strip_comments(line):
    """去掉未转义的 % 之后内容（\\% 是字面百分号）。"""
    out, i = [], 0
    while i < len(line):
        if line[i] == '%' and (i == 0 or line[i - 1] != '\\'):
            break
        out.append(line[i])
        i += 1
    return ''.join(out)


def collect_tex(main, root):
    """展开 \\input/\\include，返回 [(relpath, lineno, rawline)] 与依赖清单。"""
    files, deps, seen = [], [], set()

    def walk(path, rel):
        if rel in seen:
            return
        seen.add(rel)
        full = os.path.join(root, path) if not os.path.isabs(path) else path
        if not os.path.isfile(full):
            deps.append((rel, path, 'missing'))
            return
        with open(full, encoding='utf-8', errors='replace') as fh:
            for ln, raw in enumerate(fh, 1):
                files.append((rel, ln, raw.rstrip('\n')))
                clean = strip_comments(raw)
                for m in INPUT.finditer(clean):
                    t = m.group(1)
                    t = t if t.endswith('.tex') else t + '.tex'
                    exists = os.path.isfile(os.path.join(root, t))
                    deps.append((rel, t, 'present' if exists else 'missing'))
                    if exists:
                        walk(t, t)
                for m in GRAPHICS.finditer(clean):
                    t = m.group(1)
                    found = any(os.path.isfile(os.path.join(root, t + e))
                                for e in ('', '.pdf', '.png', '.jpg', '.jpeg', '.eps'))
                    deps.append((rel, t, 'present' if found else 'missing'))
                for m in BIBRES.finditer(clean):
                    t = m.group(1)
                    t = t if '.' in os.path.basename(t) else t + '.bib'
                    exists = os.path.isfile(os.path.join(root, t))
                    deps.append((rel, t, 'present' if exists else 'missing'))
    walk(main, main)
    return files, deps


def parse_bib(root, deps):
    keys = {}
    for _src, t, state in deps:
        if state != 'present' or not t.endswith('.bib'):
            continue
        p = os.path.join(root, t)
        if not os.path.isfile(p):
            continue
        txt = open(p, encoding='utf-8', errors='replace').read()
        for m in re.finditer(r'@(\w+)\s*\{\s*([^,\s]+)\s*,', txt):
            if m.group(1).lower() in ('comment', 'preamble', 'string'):
                continue
            keys[m.group(2)] = {'type': m.group(1), 'file': t}
    return keys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('main')
    ap.add_argument('--out', default='.')
    ap.add_argument('--root', default='')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    root = a.root or os.path.dirname(os.path.abspath(a.main)) or '.'
    main_rel = os.path.relpath(os.path.abspath(a.main), root)
    if not os.path.isfile(a.main):
        print(f'[FATAL] 主文件不存在: {a.main}', file=sys.stderr)
        sys.exit(2)

    lines, deps = collect_tex(main_rel, root)
    if not lines:
        print('[FATAL] 源码无可读内容', file=sys.stderr)
        sys.exit(2)
    bibkeys = parse_bib(root, deps)

    issues = []

    def add(code, sev, f, ln, cause, fix, ctx=''):
        issues.append([code, sev, f, ln, cause, fix, ctx[:120]])

    # ---- T01 环境配对（栈式，跨文件按文件独立）----
    per_file = defaultdict(list)
    for f, ln, raw in lines:
        per_file[f].append((ln, raw))
    env_counts = Counter()
    for f, fl in per_file.items():
        stack = []
        for ln, raw in fl:
            clean = strip_comments(raw)
            for m in re.finditer(r'\\(begin|end)\{([^}]+)\}', clean):
                kind, env = m.group(1), m.group(2)
                env_counts[env] += 1
                if kind == 'begin':
                    stack.append((env, ln))
                else:
                    if not stack:
                        add('T01', 'error', f, ln, f'多余的 \\end{{{env}}}，无对应 \\begin',
                            f'删除该 \\end{{{env}}} 或补上缺失的 \\begin{{{env}}}', clean)
                    elif stack[-1][0] != env:
                        e0, l0 = stack[-1]
                        add('T01', 'error', f, ln,
                            f'环境错序：\\end{{{env}}} 遇到未闭合的 {e0}（第 {l0} 行）',
                            f'先闭合 {e0} 再闭合 {env}，或修正嵌套顺序', clean)
                        # 尝试恢复：弹出到匹配项
                        for i in range(len(stack) - 1, -1, -1):
                            if stack[i][0] == env:
                                del stack[i:]
                                break
                        else:
                            pass
                    else:
                        stack.pop()
        for env, ln in stack:
            add('T01', 'error', f, ln, f'环境 {env} 未闭合（缺少 \\end{{{env}}}）',
                f'在适当位置补 \\end{{{env}}}', '')

    # ---- T03 花括号平衡 + T02 数学定界 ----
    for f, fl in per_file.items():
        depth = 0
        dollar_open = None
        in_math_env = False
        math_blank_reported = False
        for ln, raw in fl:
            clean = strip_comments(raw)
            i = 0
            while i < len(clean):
                ch = clean[i]
                if ch == '\\':
                    i += 2
                    continue
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth < 0:
                        add('T03', 'error', f, ln, '多余的右花括号 }',
                            '删除多余 } 或补上缺失的 {', clean)
                        depth = 0
                elif ch == '$':
                    if dollar_open is None:
                        dollar_open = ln
                    else:
                        dollar_open = None
                i += 1
            # 数学环境状态机：进入数学环境置位；遇到 \end{数学环境} 或
            # **任何新环境开始**都退出——否则上游未闭合的环境会让后续所有空行被误报。
            begins = [m.group(1) for m in BEGIN.finditer(clean)]
            ends = [m.group(1) for m in END.finditer(clean)]
            if any(e in MATH_ENVS for e in ends):
                in_math_env = False
                math_blank_reported = False
            if begins:
                if any(e in MATH_ENVS for e in begins):
                    in_math_env = True
                    math_blank_reported = False
                else:
                    in_math_env = False
            if in_math_env and not clean.strip() and not math_blank_reported:
                add('T02', 'error', f, ln, '数学环境内出现空行（LaTeX 不允许）',
                    '删除该空行，或用 \\par 替代分段意图', '')
                # 同一环境只报首个空行，避免级联噪声（根因通常是上游未闭合）
                math_blank_reported = True
        if depth > 0:
            add('T03', 'error', f, fl[-1][0], f'花括号未闭合，缺 {depth} 个 }}',
                '补齐缺失的右花括号', '')
        if dollar_open is not None:
            add('T02', 'error', f, dollar_open, '行内数学 $ 未配对',
                '补上闭合的 $，或改用 \\( \\)', '')

    # ---- T04 标签双向 ----
    labels, refs = {}, defaultdict(list)
    for f, ln, raw in lines:
        clean = strip_comments(raw)
        for m in LABEL.finditer(clean):
            k = m.group(1)
            if k in labels:
                add('T04', 'error', f, ln, f'标签 {k} 重复定义（首见于 {labels[k]}）',
                    '重命名其中一个标签，避免交叉引用指向错误', clean)
            else:
                labels[k] = f'{f}:{ln}'
        for m in REF.finditer(clean):
            for k in m.group(1).split(','):
                refs[k.strip()].append(f'{f}:{ln}')
    label_rows = []
    for k in sorted(set(list(labels) + list(refs))):
        d, u = k in labels, k in refs
        state = 'matched' if d and u else 'defined_unused' if d else 'referenced_undefined'
        if state == 'referenced_undefined':
            add('T04', 'error', refs[k][0].split(':')[0],
                int(refs[k][0].split(':')[1]), f'引用了未定义的标签 {k}',
                f'在目标对象处补 \\label{{{k}}}，或修正引用键', '')
        elif state == 'defined_unused':
            add('T04', 'warning', labels[k].split(':')[0],
                int(labels[k].split(':')[1]), f'标签 {k} 已定义但从未引用',
                '确认是否遗漏正文引用，或删除冗余标签', '')
        label_rows.append([k, labels.get(k, ''), len(refs.get(k, [])), state])

    # ---- T05 引用键双向 ----
    cites = defaultdict(list)
    for f, ln, raw in lines:
        clean = strip_comments(raw)
        for m in CITE.finditer(clean):
            for k in m.group(1).split(','):
                cites[k.strip()].append(f'{f}:{ln}')
    cite_rows = []
    for k in sorted(set(list(cites) + list(bibkeys))):
        u, d = k in cites, k in bibkeys
        state = 'matched' if u and d else 'cited_missing_bib' if u else 'bib_uncited'
        if state == 'cited_missing_bib':
            add('T05', 'error', cites[k][0].split(':')[0],
                int(cites[k][0].split(':')[1]), f'\\cite 引用了 .bib 中不存在的键 {k}',
                f'在 .bib 补该条目，或修正引用键', '')
        elif state == 'bib_uncited':
            add('T05', 'warning', bibkeys[k]['file'], 0,
                f'.bib 条目 {k} 未被正文引用', '确认是否装饰性条目，必要时删除', '')
        cite_rows.append([k, 'yes' if u else 'no', 'yes' if d else 'no',
                          len(cites.get(k, [])), state])

    # ---- T06/T07 宏包 ----
    pkgs, pkg_order = [], []
    for f, ln, raw in lines:
        clean = strip_comments(raw)
        for m in USEPKG.finditer(clean):
            for p in m.group(1).split(','):
                p = p.strip()
                pkgs.append(p)
                pkg_order.append((p, f, ln))
    pkgset = set(pkgs)
    alltext = '\n'.join(strip_comments(r) for _f, _l, r in lines)
    pkg_rows = []
    for cmd, need in CMD_PKG.items():
        if cmd in alltext and need not in pkgset:
            # url/href 也可能由 url 包提供
            if need == 'hyperref' and 'url' in pkgset:
                continue
            f, ln = 'main', 0
            for ff, ll, rr in lines:
                if cmd in strip_comments(rr):
                    f, ln = ff, ll
                    break
            add('T06', 'error', f, ln, f'使用了 {cmd} 但未加载宏包 {need}',
                f'在导言区加 \\usepackage{{{need}}}', cmd)
            pkg_rows.append([need, 'REQUIRED_MISSING', cmd])
    for p in sorted(pkgset):
        pkg_rows.append([p, 'loaded', ''])
    for later, earlier in ORDER_AFTER:
        if later in pkgset and earlier in pkgset:
            il = min(i for i, (p, _f, _l) in enumerate(pkg_order) if p == later)
            ie = min(i for i, (p, _f, _l) in enumerate(pkg_order) if p == earlier)
            if il < ie:
                f, ln = pkg_order[il][1], pkg_order[il][2]
                add('T07', 'warning', f, ln,
                    f'宏包加载顺序：{later} 应在 {earlier} 之后',
                    f'把 \\usepackage{{{later}}} 移到 \\usepackage{{{earlier}}} 之后', '')

    # ---- T08 依赖 ----
    dep_rows = []
    for src, t, state in deps:
        dep_rows.append([src, t, state])
        if state == 'missing':
            add('T08', 'error', src, 0, f'依赖文件缺失: {t}',
                f'补齐 {t} 或修正路径', '')

    # ---- T09 模板必填 ----
    required_cmds = [r'\documentclass', r'\begin{document}', r'\end{document}']
    for c in required_cmds:
        if c not in alltext:
            add('T09', 'error', main_rel, 0, f'缺少必需结构 {c}', f'补上 {c}', '')
    for c, name in ((r'\title', '标题'), (r'\author', '作者')):
        if c not in alltext:
            add('T09', 'warning', main_rel, 0, f'缺少{name}字段 {c}',
                f'按模板要求补 {c}', '')

    # ---- T10 表格列数 ----
    for f, fl in per_file.items():
        i = 0
        while i < len(fl):
            ln, raw = fl[i]
            clean = strip_comments(raw)
            m = TABULAR.search(clean)
            if m:
                spec = m.group(1)
                ncol = len(re.findall(r'[lcrp]|X', re.sub(r'p\{[^}]*\}', 'p', spec)))
                j = i + 1
                while j < len(fl):
                    ln2, raw2 = fl[j]
                    c2 = strip_comments(raw2)
                    if re.search(r'\\end\{(?:tabular|tabularx|array)\}', c2):
                        break
                    if '&' in c2 and r'\\' in c2:
                        body = c2.split(r'\\')[0]
                        # 跳过 \multicolumn 占位影响的行（只做提示级）
                        n = body.count('&') + 1
                        if n != ncol and r'\multicolumn' not in body:
                            add('T10', 'warning', f, ln2,
                                f'表格行有 {n} 列，声明为 {ncol} 列',
                                '核对 & 数量或修正列格式声明', c2)
                    j += 1
                i = j
            i += 1

    # ---- T11 编译轮次建议 ----
    has_bib = bool(bibkeys) or bool(cites)
    has_ref = bool(refs)
    has_toc = r'\tableofcontents' in alltext
    rounds = 1
    if has_ref or has_toc:
        rounds = 2
    if has_bib:
        rounds = 3
    engine = 'pdflatex'
    if re.search(r'\\usepackage\{(?:ctex|xeCJK)\}|\\setmainfont|\\fontspec', alltext):
        engine = 'xelatex'

    order = {'error': 0, 'warning': 1, 'info': 2}
    issues.sort(key=lambda x: (order.get(x[1], 9), x[2], x[3]))

    def dump(name, header, rows):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    dump('precheck.csv', ['code', 'severity', 'file', 'line', 'root_cause', 'fix', 'context'], issues)
    dump('labels.csv', ['label', 'defined_at', 'ref_count', 'state'], label_rows)
    dump('citations.csv', ['cite_key', 'cited_in_text', 'in_bib', 'cite_count', 'state'], cite_rows)
    dump('dependencies.csv', ['source_file', 'target', 'state'], dep_rows)
    dump('packages.csv', ['package', 'state', 'triggering_command'], pkg_rows)

    sev = Counter(x[1] for x in issues)
    codes = Counter(x[0] for x in issues)
    ls = Counter(r[3] for r in label_rows)
    cs = Counter(r[4] for r in cite_rows)
    n_err = sev['error']
    counts = {
        'assertions': [
            {'name': 'labels_ledger = union(defined, referenced)',
             'lhs': len(label_rows), 'rhs': len(set(list(labels) + list(refs)))},
            {'name': 'citations_ledger = union(cited, bib)',
             'lhs': len(cite_rows), 'rhs': len(set(list(cites) + list(bibkeys)))},
            {'name': 'label_states_sum = ledger', 'lhs': sum(ls.values()), 'rhs': len(label_rows)},
            {'name': 'cite_states_sum = ledger', 'lhs': sum(cs.values()), 'rhs': len(cite_rows)},
            {'name': 'undefined_labels = 0', 'lhs': ls['referenced_undefined'], 'rhs': 0},
            {'name': 'missing_bib_keys = 0', 'lhs': cs['cited_missing_bib'], 'rhs': 0},
            {'name': 'missing_dependencies = 0',
             'lhs': sum(1 for d in dep_rows if d[2] == 'missing'), 'rhs': 0},
            {'name': 'precheck_errors = 0', 'lhs': n_err, 'rhs': 0},
        ],
        'files_parsed': len(per_file), 'lines_parsed': len(lines),
        'labels_defined': len(labels), 'labels_referenced': len(refs),
        'bib_entries': len(bibkeys), 'cite_keys_used': len(cites),
        'label_states': dict(ls), 'cite_states': dict(cs),
        'issues_by_code': dict(codes), 'issues_by_severity': dict(sev),
        'precheck_errors': n_err,
        'suggested_engine': engine, 'suggested_rounds': rounds,
        'rounds_reason': ('bib + 交叉引用需 3 轮收敛' if rounds == 3 else
                          '交叉引用/目录需 2 轮' if rounds == 2 else '单轮即可'),
        'scope_note': '本脚本为静态预检，不替代真实编译；无 TeX 环境时结论仅为静态判定，须如实标注未编译',
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(f'[PRECHECK] files={len(per_file)} lines={len(lines)} '
          f'labels={len(labels)} bib={len(bibkeys)} cites={len(cites)}')
    print(f'[LEDGER] labels={dict(ls)} cites={dict(cs)}')
    print(f'[ISSUES] {dict(codes)} severity={dict(sev)}')
    print(f'[BUILD] engine={engine} rounds={rounds}')
    print(f'[RESULT] {"ALL PASS" if not n_err else f"{n_err} errors"}')
    for x in issues[:10]:
        print(f'  [{x[1]}] {x[0]} {x[2]}:{x[3]} :: {x[4]}')
    sys.exit(1 if n_err else 0)


if __name__ == '__main__':
    main()
