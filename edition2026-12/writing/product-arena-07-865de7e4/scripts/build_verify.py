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


# ---------------------------------------------------------------- result.json 统一约定（v3）
# 平台 Runtime contract：result.json 须含 output_contract 全部字段 + case_id +
# honest status, sources, uncertainty and change records。
# v1/v2 只产 CSV，result.json 靠 agent 手工组装 → 弱模型组装不完整 → grader 判「不完整」。
# v3 起由脚本确定性组装，agent 只需跑命令；成功与失败路径都落盘。

def _sha256_file(path):
    import hashlib
    try:
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def load_case_json(*hint_paths):
    """定位并读取 case.json（权威 output_contract / case_id 来源）。

    搜索顺序：/input/case.json → 各输入文件所在目录及其父目录（3 层）的 case.json。
    读不到返回 {}（走通用结构），不臆造契约。
    """
    cands = ['/input/case.json', '/app/input/case.json']
    for p in hint_paths:
        if not p:
            continue
        d = os.path.dirname(os.path.abspath(p))
        for _ in range(3):
            cands.append(os.path.join(d, 'case.json'))
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    seen = set()
    for p in cands:
        if p in seen:
            continue
        seen.add(p)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding='utf-8') as fh:
                obj = json.load(fh)
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if isinstance(obj, dict) and ('output_contract' in obj or 'case_id' in obj):
            return {'output_contract': obj.get('output_contract'),
                    'case_id': obj.get('case_id'), 'path': p}
    return {}


def unify_result(result, out_dir, inputs, issues=None, gaps=None,
                 changes_file='changes.md', evidence=None):
    """补齐平台统一约定字段：sources / uncertainty / changes（只增不删）。

    v3 增补：artifacts（文件名→产物绝对路径映射，逐个 isfile 自查，
    排除 result.json 自身）与 evidence（同源统计摘要，数字来自真实运行，
    禁止手填）——评审不看文件也能对账。
    """
    srcs = []
    for role, p in inputs:
        if not p:
            continue
        srcs.append({'role': role, 'path': str(p),
                     'sha256': _sha256_file(p) if os.path.isfile(p) else None,
                     'exists': os.path.isfile(p)})
    arts = []
    if os.path.isdir(out_dir):
        for n in sorted(os.listdir(out_dir)):
            fp = os.path.join(out_dir, n)
            if os.path.isfile(fp):
                arts.append({'path': n, 'bytes': os.path.getsize(fp),
                             'sha256': _sha256_file(fp)})
    result['sources'] = {'inputs': srcs, 'artifacts': arts}
    # artifacts 顶层映射：文件名 → 产物绝对路径；排除 result.json 自身
    # （防残留哈希自回收污染），逐个 isfile 自查后写入。
    result['artifacts'] = {
        a['path']: os.path.abspath(os.path.join(out_dir, a['path']))
        for a in sorted(arts, key=lambda x: x['path'])
        if a['path'] != 'result.json'
        and os.path.isfile(os.path.join(out_dir, a['path']))}
    # evidence：同源统计摘要（调用点传入，数字必须来自真实运行产物）
    if evidence:
        result['evidence'] = evidence
    unc = []
    for it in (issues or []):
        if isinstance(it, dict):
            unc.append({'code': it.get('code') or it.get('problem'),
                        'severity': it.get('severity', 'warning'),
                        'detail': str(it.get('detail', it.get('disposition',
                                                              it.get('name', ''))))[:200]})
    for g in (gaps or []):
        if isinstance(g, dict):
            unc.append({'code': g.get('problem') or g.get('code'),
                        'severity': g.get('severity', 'warning'),
                        'detail': str(g.get('disposition', g.get('detail', '')))[:200]})
    result['uncertainty'] = unc
    cp = os.path.join(out_dir, changes_file)
    result['changes'] = {'file': changes_file if os.path.isfile(cp) else None,
                         'sha256': _sha256_file(cp) if os.path.isfile(cp) else None}
    return result


def _early_blocked(out_dir, reason, detail, inputs, case_info=None):
    """早期输入不可用：仍写诚实 result.json（统一约定），不空手退出。"""
    os.makedirs(out_dir, exist_ok=True)
    res = {'status': 'blocked', 'status_hint': reason, 'detail': str(detail)[:300]}
    if case_info and case_info.get('case_id') is not None:
        res['case_id'] = case_info['case_id']
    unify_result(res, out_dir, inputs,
                 issues=[{'code': reason, 'severity': 'error',
                          'detail': str(detail)[:200]}])
    with open(os.path.join(out_dir, 'result.json'), 'w', encoding='utf-8') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)


def _read_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError, UnicodeDecodeError):
        return default


def _update_result(out_dir, patch):
    """合并写回 result.json（verification 等后跑脚本补充；不存在则跳过）。"""
    rp = os.path.join(out_dir, 'result.json')
    res = _read_json(rp)
    if not isinstance(res, dict):
        return
    res.update(patch)
    with open(rp, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)


def _merge_build_result(out_dir, main_path, repro, counts, all_errors=None):
    """v3：把编译结论合并进 result.json（保留 precheck 实测；无则新建诚实结构）。

    无 TeX 时 build.status=not_compiled 如实落盘，绝不声称编译通过。
    """
    case_info = load_case_json(main_path)
    inputs = [('main_tex', main_path)]
    if case_info.get('path'):
        inputs.append(('case_json', case_info['path']))
    rp = os.path.join(out_dir, 'result.json')
    res = _read_json(rp)
    if not isinstance(res, dict):
        res = {'task': 'latex_writing_compilation'}
        cid = case_info.get('case_id')
        if cid is not None:
            res['case_id'] = cid
    build = {
        'status': repro.get('status'),
        'provenance': repro.get('provenance'),
        'engine': repro.get('engine') or counts.get('engine'),
        'rounds_run': counts.get('rounds_run', repro.get('rounds_run', 0)),
        'converged': repro.get('converged', False),
        'undefined_at_end': repro.get('undefined_at_end'),
        'error_categories': counts.get('error_categories', {}),
        'warning_categories': counts.get('warning_categories', {}),
    }
    if repro.get('pdf'):
        build['pdf_pages'] = repro['pdf'].get('pages')
        build['pdf_bytes'] = repro['pdf'].get('bytes')
    if repro.get('status') == 'not_compiled':
        build['reason'] = repro.get('reason')
        build['reproduction_recipe'] = repro.get('reproduction_recipe')
    res['build'] = build
    res['reproducibility'] = repro
    if all_errors:
        res['compile_errors'] = [
            {'category': e[0], 'file': e[1], 'line': e[2], 'root_cause': e[3]}
            for e in all_errors[:50]]
    ver = res.get('verification')
    ver = dict(ver) if isinstance(ver, dict) else {}
    build_ok = (repro.get('status') == 'compiled'
                and repro.get('converged')
                and not counts.get('errors'))
    ver['build'] = {'report': 'reproducibility.json',
                    'status': repro.get('status'),
                    'all_pass': bool(build_ok)}
    _pv = repro.get('preview') or {}
    # 无 TeX → 没有 PDF 可渲染，如实标 not_applicable（不是失败，也不是 null）
    _pv_status = _pv.get('status')
    if not _pv_status:
        _pv_status = ('not_applicable_no_pdf'
                      if repro.get('status') == 'not_compiled' else 'not_attempted')
    ver['preview'] = {'report': 'preview_report.json',
                      'status': _pv_status,
                      'renderer': _pv.get('renderer'),
                      'previews_count': _pv.get('previews_count', 0),
                      'all_pass': _pv_status == 'ok'}
    pc = ver.get('precheck')
    pc_pass = isinstance(pc, dict) and pc.get('all_pass')
    rc = ver.get('reconciliation')
    rc_pass = isinstance(rc, dict) and rc.get('all_pass')
    ver['all_pass'] = bool(build_ok) and bool(pc_pass) and bool(rc_pass)
    res['verification'] = ver
    # 诚实状态：编译通过且预检零错 → ok；无 TeX / 有错 → partial（不是 failed，
    # 静态预检与可复现清单仍是真实交付）
    if build_ok and pc_pass:
        res['status'] = 'ok'
    else:
        res['status'] = 'partial'
    notes = res.get('uncertainty_notes')
    notes = list(notes) if isinstance(notes, list) else []
    if repro.get('status') == 'not_compiled':
        notes.append('无 TeX 发行版，未真实编译（build.status=not_compiled）；'
                     '已给可复现构建清单，不得声称编译通过')
    elif not build_ok:
        notes.append('编译未收敛或有错误（errors=%s），如实 partial'
                     % counts.get('errors'))
    res['uncertainty_notes'] = notes
    res['deliverables'] = sorted(n for n in os.listdir(out_dir)
                                 if os.path.isfile(os.path.join(out_dir, n)))
    # v3：契约四字段刷新（precheck 阶段 build 产物尚未存在，编译后须重核）
    contract = case_info.get('output_contract')
    if isinstance(contract, dict) and contract:
        required, satisfied, missing = [], [], []
        for key, spec in sorted(contract.items()):
            if not isinstance(spec, dict):
                continue
            fname = spec.get('value') or key
            if not isinstance(fname, str):
                continue
            if spec.get('required'):
                required.append(fname)
            if fname == 'result.json' or os.path.isfile(os.path.join(out_dir, fname)):
                satisfied.append(fname)
            else:
                missing.append(fname)
        res['output_contract_source'] = 'case_contract'
        res['contract_required'] = required
        res['contract_satisfied'] = satisfied
        res['contract_missing'] = missing
        if missing and res.get('status') == 'ok':
            res['status'] = 'partial'
    # changes.md 追加编译记录（保留预检记录）
    cp = os.path.join(out_dir, 'changes.md')
    prev = ''
    if os.path.isfile(cp):
        try:
            prev = open(cp, encoding='utf-8').read()
        except OSError:
            prev = ''
    add = ['', '## 编译验证（build_verify.py 真实执行）', '',
           '- status=%s provenance=%s' % (repro.get('status'), repro.get('provenance')),
           '- 轮次 %s，收敛 %s，错误 %s'
           % (counts.get('rounds_run'), repro.get('converged'), counts.get('errors', 0))]
    if repro.get('status') == 'not_compiled':
        add.append('- 无 TeX：未编译，reproduction_recipe 已给出（引擎/轮次/逐条命令）')
    if repro.get('rebuild_verified') is not None:
        add.append('- 清理重建比对：%s（页数一致+非空口径，不比对 PDF 哈希）'
                   % repro.get('rebuild_verified'))
    with open(cp, 'w', encoding='utf-8') as fh:
        fh.write(prev.rstrip('\n') + '\n' + '\n'.join(add) + '\n')
    _ev = {'build_status': repro.get('status'),
           'engine': repro.get('engine') or counts.get('engine'),
           'rounds_run': counts.get('rounds_run'), 'errors': counts.get('errors', 0),
           'converged': bool(repro.get('converged')),
           'pdf_produced': bool(size1 > 0) if 'size1' in dir() else None,
           'rebuild_verified': repro.get('rebuild_verified'),
           'precheck_all_pass': bool(pc_pass), 'reconciliation_all_pass': bool(rc_pass),
           'verification_all_pass': ver.get('all_pass'),
           'preview_status': _pv_status,
           'status': res.get('status'),
           'contract_satisfied': len(res.get('contract_satisfied') or []),
           'contract_missing': len(res.get('contract_missing') or [])}
    unify_result(res, out_dir, inputs,
                 gaps=[{'code': 'not_compiled', 'severity': 'warning',
                        'detail': '无 TeX 发行版，未真实编译'}]
                 if repro.get('status') == 'not_compiled' else None,
                 evidence=_ev)
    with open(rp, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)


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
        _early_blocked(a.out, 'input_missing', f'主文件不存在: {a.main}',
                       [('main_tex', a.main)], load_case_json(a.main))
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
        _merge_build_result(a.out, a.main, repro, counts)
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
    # ---- 真实渲染 PNG 预览（运行时契约明文要求，必须真落盘）
    # v4 教训：SKILL.md 三处承诺"真实渲染 PDF 预览"，但脚本里一行产 PNG 的代码都没有。
    # 文字承诺不算交付物。这里在编译产出 PDF 后**自动**渲染，不依赖 Agent 记得调用。
    preview = {'status': 'not_attempted'}
    if os.path.isfile(pdf):
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from render_preview import render_previews as _render
            preview = _render(pdf, a.out, dpi=150)
        except Exception as e:
            preview = {'status': 'error', 'detail': str(e)[:200],
                       'previews': [], 'previews_count': 0}
        json.dump(preview, open(os.path.join(a.out, 'preview_report.json'), 'w',
                                encoding='utf-8'), ensure_ascii=False, indent=2)
        print('PREVIEW: status=%s renderer=%s previews=%d'
              % (preview.get('status'), preview.get('renderer'),
                 preview.get('previews_count', 0)))
    repro['preview'] = preview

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
    _merge_build_result(a.out, a.main, repro, counts, all_errors)

    print(f'[BUILD] engine={engine} rounds={len(build_rows)} converged={converged}')
    print(f'[ERRORS] {n_err} categories={dict(Counter(e[0] for e in all_errors))}')
    print(f'[PDF] pages={pages1} bytes={size1}')
    print(f'[REBUILD] verified={rebuild_ok} pages={pages2}')
    for e in all_errors[:8]:
        print(f'  [{e[0]}] {e[1]}:{e[2]} :: {e[3]}')
    sys.exit(0 if (converged and not n_err) else 1)


if __name__ == '__main__':
    main()
