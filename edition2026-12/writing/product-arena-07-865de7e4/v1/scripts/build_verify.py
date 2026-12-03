#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_verify.py — 真实编译闭环、日志根因解析与可复现构建验证（写作13）。

本题专属。四问中的「编译得通」与「复现得了」必须靠**真实运行**，不能靠描述。

行为：
  1. 探测 TeX 工具链（latexmk / pdflatex / xelatex / lualatex / bibtex / biber）。
  2. **有 TeX**：按建议轮次真实编译，逐轮解析 .log，把错误分类到根因（不停在第一条），
     记录每轮 undefined references 数量直到收敛；清理后**再编译一遍**验证可复现，
     比对两次 PDF 的页数与大小。
  3. **无 TeX**：不假装编译。输出 status=not_compiled，provenance 如实标注，
     并给出可复现构建清单（引擎/轮次/命令/依赖），退出码 3 区别于失败。

用法:
  python3 build_verify.py main.tex --out . [--engine auto|pdflatex|xelatex|lualatex]
      [--rounds 3] [--rebuild] [--timeout 120]

产出:
  build_log.csv     逐轮命令/退出码/错误数/未定义引用数/耗时
  errors.csv        编译错误根因分类（file:line:root_cause:category）
  warnings.csv      警告分类（overfull/underfull/字体/宏包）
  reproducibility.json  环境快照 + 两次构建比对
  counts.json       对账断言

退出码: 0 编译通过且收敛 / 1 编译失败或未收敛 / 2 输入不可用 / 3 无 TeX（未编译，非失败）
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter

# LaTeX 日志错误根因分类（按真实 log 文本特征）
ROOT_CAUSES = [
    (r'Undefined control sequence', 'undefined_command',
     '命令未定义：缺宏包或拼写错误', '核对命令拼写，加载提供该命令的宏包'),
    (r'Missing \$ inserted', 'math_mode',
     '数学符号用在文本模式', '把符号放进 $...$ 或改用 \\text{}'),
    (r'Extra \$|Display math should end', 'math_delimiter',
     '数学定界符配对错误', '检查 $ 与 \\[ \\] 配对'),
    (r'Runaway argument|File ended while scanning', 'unclosed_brace',
     '参数未闭合（花括号或环境）', '补齐缺失的 } 或 \\end{}'),
    (r'\\begin\{(\w+)\}.*ended by \\end\{(\w+)\}', 'env_mismatch',
     '环境嵌套错序', '按栈顺序闭合环境'),
    (r'Environment (\w+) undefined', 'undefined_env',
     '环境未定义：缺宏包', '加载提供该环境的宏包（如 amsmath）'),
    (r"File `([^']+)' not found|File (\S+) not found", 'missing_file',
     '依赖文件缺失', '补齐文件或修正路径'),
    (r'LaTeX Error: Unknown option', 'class_option',
     '文档类选项不认识', '核对模板文档类支持的选项'),
    (r'Package (\w+) Error', 'package_error',
     '宏包报错', '读该宏包文档核对用法与加载顺序'),
    (r'Font shape .* undefined|Font .* not loadable', 'font_missing',
     '字体缺失或形状未定义', '安装字体或改用可用字体；中文稿改用 xelatex+ctex'),
    (r'There were undefined references', 'undefined_refs',
     '交叉引用未解析', '增加编译轮次直到收敛（通常 2-3 轮）'),
    (r"Citation `([^']+)' .* undefined", 'undefined_citation',
     '引用键未解析', '核对 .bib 键名并运行 bibtex/biber 后重编译'),
    (r'Emergency stop|Fatal error', 'fatal',
     '致命错误导致中止', '先修复此前所有 error 再重编译'),
    (r'! LaTeX Error: (.*)', 'latex_error',
     'LaTeX 一般错误', '按错误文本定位具体行修复'),
]
WARN_PATS = [
    (r'Overfull \\hbox', 'overfull_hbox', '内容超出边界（可能被裁切）'),
    (r'Underfull \\hbox', 'underfull_hbox', '行内容不足（排版松散）'),
    (r'Overfull \\vbox', 'overfull_vbox', '纵向溢出'),
    (r'LaTeX Warning: Reference', 'ref_warning', '引用未解析警告'),
    (r'LaTeX Warning: Citation', 'cite_warning', '引用键未解析警告'),
    (r'Package .* Warning', 'package_warning', '宏包警告'),
    (r'Label\(s\) may have changed', 'rerun_needed', '需要再编译一轮'),
]
ERR_LINE = re.compile(r'^(!.*?)$', re.M)
LOC_LINE = re.compile(r'^l\.(\d+)\s*(.*)$', re.M)
FILE_STACK = re.compile(r'\(([\./\w\-]+\.(?:tex|sty|cls|bbl|aux))')


def which_tools():
    return {t: shutil.which(t) for t in
            ('latexmk', 'pdflatex', 'xelatex', 'lualatex', 'bibtex', 'biber')}


def sha256(path):
    if not os.path.isfile(path):
        return ''
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def pdf_pages(path):
    """从 PDF  trailer 粗读页数（/Type /Pages /Count N），无第三方依赖。"""
    if not os.path.isfile(path):
        return 0
    data = open(path, 'rb').read()
    counts = re.findall(rb'/Type\s*/Pages[^>]*?/Count\s+(\d+)', data, re.S)
    if not counts:
        counts = re.findall(rb'/Count\s+(\d+)', data)
    return max((int(c) for c in counts), default=0)


def parse_log(log_path):
    """解析 .log：错误根因分类 + 行号定位 + 警告统计 + 未定义引用数。"""
    if not os.path.isfile(log_path):
        return [], [], 0, 0
    txt = open(log_path, encoding='utf-8', errors='replace').read()
    errors, warns = [], []
    # 按 "! " 切段，每段找其后的 l.N 行号与最近打开的文件
    for m in ERR_LINE.finditer(txt):
        seg = txt[m.start():m.start() + 1200]
        head = m.group(1)
        cat, cause, fix = 'unclassified', head[:120], '按日志文本人工判读'
        # 只用**本条错误自身的头行**匹配，绝不跨段搜 seg：
        # 否则上一条错误的正文会串进下一条（实测曾把 Environment undefined 误判为 math_mode）。
        for pat, c, why, how in ROOT_CAUSES:
            if re.search(pat, head):
                cat, cause, fix = c, why, how
                break
        if cat == 'unclassified':
            # 头行信息不足时，才看紧邻的少量续行（且不得跨越下一个 "! "）
            nxt = seg.find('\n! ')
            local = seg[:nxt] if nxt > 0 else seg[:200]
            for pat, c, why, how in ROOT_CAUSES:
                if re.search(pat, local):
                    cat, cause, fix = c, why, how
                    break
        lm = LOC_LINE.search(seg)
        line_no = int(lm.group(1)) if lm else 0
        # 最近的文件栈条目作为归属文件
        prior = txt[:m.start()]
        fm = list(FILE_STACK.finditer(prior))
        f = fm[-1].group(1) if fm else ''
        errors.append([cat, f, line_no, cause, fix, head[:160]])
    for pat, cat, why in WARN_PATS:
        n = len(re.findall(pat, txt))
        if n:
            warns.append([cat, n, why])
    undef_refs = len(re.findall(r"Reference `[^'\"]+' on page", txt))
    undef_cites = len(re.findall(r"Citation `[^'\"]+' on page", txt))
    return errors, warns, undef_refs, undef_cites


def run(cmd, cwd, timeout):
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or '') + (r.stderr or ''), round(time.time() - t0, 2)
    except subprocess.TimeoutExpired:
        return 124, 'TIMEOUT', round(time.time() - t0, 2)
    except OSError as e:
        return 127, f'OSError: {e}', round(time.time() - t0, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('main')
    ap.add_argument('--out', default='.')
    ap.add_argument('--engine', default='auto')
    ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--rebuild', action='store_true')
    ap.add_argument('--timeout', type=int, default=120)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    if not os.path.isfile(a.main):
        print(f'[FATAL] 主文件不存在: {a.main}', file=sys.stderr)
        sys.exit(2)
    workdir = os.path.dirname(os.path.abspath(a.main))
    base = os.path.splitext(os.path.basename(a.main))[0]
    tools = which_tools()

    env_snapshot = {
        'tools': {k: (v or 'absent') for k, v in tools.items()},
        'python': sys.version.split()[0],
        'platform': sys.platform,
    }
    for t in ('pdflatex', 'xelatex', 'latexmk'):
        if tools[t]:
            rc, o, _ = run([t, '--version'], workdir, 20)
            env_snapshot[f'{t}_version'] = o.splitlines()[0] if o else ''

    if not any(tools[t] for t in ('pdflatex', 'xelatex', 'lualatex', 'latexmk')):
        # 无 TeX：诚实降级，绝不假装编译过
        repro = {
            'status': 'not_compiled',
            'provenance': 'no_tex_toolchain',
            'reason': '本机未安装 TeX 发行版，无法真实编译；本结论仅为静态判定',
            'environment': env_snapshot,
            'reproduction_recipe': {
                'engine': a.engine if a.engine != 'auto' else 'pdflatex',
                'rounds': a.rounds,
                'commands': [
                    f'pdflatex -interaction=nonstopmode -halt-on-error {base}.tex',
                    f'bibtex {base}',
                    f'pdflatex -interaction=nonstopmode -halt-on-error {base}.tex',
                    f'pdflatex -interaction=nonstopmode -halt-on-error {base}.tex',
                ],
                'note': '有 bib 时按 pdflatex→bibtex→pdflatex×2 顺序；中文稿改 xelatex',
            },
            'must_disclose': '交付时须在 result.json 标注 build.status=not_compiled，不得声称编译通过',
        }
        json.dump(repro, open(os.path.join(a.out, 'reproducibility.json'), 'w',
                              encoding='utf-8'), ensure_ascii=False, indent=2)
        counts = {
            'assertions': [{'name': 'tex_available', 'lhs': 0, 'rhs': 1}],
            'status': 'not_compiled', 'rounds_run': 0,
            'environment': env_snapshot,
            'scope_note': '无 TeX 工具链，未真实编译；静态预检结论不等于编译通过',
        }
        json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=2)
        print('[BUILD] status=not_compiled provenance=no_tex_toolchain')
        print('[DISCLOSE] 无 TeX 发行版，未真实编译；须在交付中如实标注，不得声称编译通过')
        sys.exit(3)

    engine = a.engine
    if engine == 'auto':
        src = open(a.main, encoding='utf-8', errors='replace').read()
        engine = 'xelatex' if re.search(r'\\usepackage\{(?:ctex|xeCJK)\}|\\fontspec', src) else 'pdflatex'
        if not tools.get(engine):
            engine = next((t for t in ('pdflatex', 'xelatex', 'lualatex') if tools[t]), 'latexmk')

    build_rows, all_errors, all_warns = [], [], []
    converged = False
    last_undef = None
    for i in range(1, a.rounds + 1):
        if tools['latexmk'] and i == 1:
            cmd = ['latexmk', f'-{engine}', '-interaction=nonstopmode', '-f', f'{base}.tex']
        else:
            cmd = [engine, '-interaction=nonstopmode', '-file-line-error', f'{base}.tex']
        rc, out, dt = run(cmd, workdir, a.timeout)
        # bib 轮：第一轮后若有 .aux 引用则跑 bibtex/biber
        if i == 1:
            aux = os.path.join(workdir, f'{base}.aux')
            if os.path.isfile(aux):
                atxt = open(aux, encoding='utf-8', errors='replace').read()
                if r'\citation' in atxt and tools['bibtex']:
                    brc, bout, bdt = run(['bibtex', base], workdir, a.timeout)
                    build_rows.append([i, 'bibtex ' + base, brc, 0, 0, bdt, 'bib pass'])
        errs, warns, ur, uc = parse_log(os.path.join(workdir, f'{base}.log'))
        build_rows.append([i, ' '.join(cmd), rc, len(errs), ur + uc, dt,
                           'converged' if (ur + uc) == 0 else 'unresolved'])
        all_errors = errs or all_errors
        all_warns = warns or all_warns
        if (ur + uc) == 0 and rc == 0:
            converged = True
            last_undef = 0
            break
        last_undef = ur + uc

    pdf = os.path.join(workdir, f'{base}.pdf')
    pages1, size1, hash1 = pdf_pages(pdf), (os.path.getsize(pdf) if os.path.isfile(pdf) else 0), sha256(pdf)

    rebuild_ok = None
    pages2 = size2 = 0
    if a.rebuild and os.path.isfile(pdf):
        for ext in ('.aux', '.log', '.out', '.toc', '.bbl', '.blg', '.pdf'):
            p = os.path.join(workdir, base + ext)
            if os.path.isfile(p):
                os.remove(p)
        for i in range(1, a.rounds + 1):
            rc2, _o2, _d2 = run([engine, '-interaction=nonstopmode', '-file-line-error',
                                 f'{base}.tex'], workdir, a.timeout)
        pages2 = pdf_pages(pdf)
        size2 = os.path.getsize(pdf) if os.path.isfile(pdf) else 0
        rebuild_ok = (pages2 == pages1 and size2 > 0)

    repro = {
        'status': 'compiled' if converged else 'compiled_with_errors',
        'provenance': f'real_{engine}',
        'environment': env_snapshot,
        'engine': engine, 'rounds_requested': a.rounds, 'rounds_run': len(build_rows),
        'converged': converged, 'undefined_at_end': last_undef,
        'pdf': {'path': pdf, 'pages': pages1, 'bytes': size1, 'sha256': hash1},
        'rebuild_verified': rebuild_ok,
        'rebuild_compare': {'pages_first': pages1, 'pages_rebuild': pages2,
                            'bytes_first': size1, 'bytes_rebuild': size2},
        'note': 'PDF 内容哈希可能因时间戳不同而变化，故以页数+非空判定可复现，不比对 sha256',
    }
    json.dump(repro, open(os.path.join(a.out, 'reproducibility.json'), 'w',
                          encoding='utf-8'), ensure_ascii=False, indent=2)

    def dump(name, header, rows):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    dump('build_log.csv', ['round', 'command', 'returncode', 'errors', 'undefined',
                           'seconds', 'state'], build_rows)
    dump('errors.csv', ['category', 'file', 'line', 'root_cause', 'fix', 'log_head'], all_errors)
    dump('warnings.csv', ['category', 'count', 'meaning'], all_warns)

    n_err = len(all_errors)
    counts = {
        'assertions': [
            {'name': 'compile_converged', 'lhs': 1 if converged else 0, 'rhs': 1},
            {'name': 'compile_errors = 0', 'lhs': n_err, 'rhs': 0},
            {'name': 'undefined_at_end = 0', 'lhs': last_undef or 0, 'rhs': 0},
            {'name': 'pdf_produced', 'lhs': 1 if size1 > 0 else 0, 'rhs': 1},
            {'name': 'rebuild_verified', 'lhs': 1 if rebuild_ok else 0,
             'rhs': 1 if a.rebuild else 0},
        ],
        'status': repro['status'], 'engine': engine,
        'rounds_run': len(build_rows), 'errors': n_err,
        'error_categories': dict(Counter(e[0] for e in all_errors)),
        'warning_categories': {w[0]: w[1] for w in all_warns},
        'pdf_pages': pages1, 'rebuild_verified': rebuild_ok,
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(f'[BUILD] engine={engine} rounds={len(build_rows)} converged={converged}')
    print(f'[ERRORS] {n_err} categories={dict(Counter(e[0] for e in all_errors))}')
    print(f'[PDF] pages={pages1} bytes={size1}')
    print(f'[REBUILD] verified={rebuild_ok} pages={pages2}')
    for e in all_errors[:8]:
        print(f'  [{e[0]}] {e[1]}:{e[2]} :: {e[3]}')
    sys.exit(0 if (converged and not n_err) else 1)


if __name__ == '__main__':
    main()
