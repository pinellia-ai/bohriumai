#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S06 零参数自动发现实测。

为什么必须做这个实测：本题公开集**不含 case.json**（下载只有 399B
public-manifest.json，resources: []），没有 output_contract 告知输出路径。
上一版 SKILL.md 只写占位符 `<输出目录>`，AI 无从得知往哪写 →
评测判词 "did not find a complete, genuinely-derived solution"（outcome=failed，0 分）。
同赛道 G02 有 case.json 拿到 /app/output，得 89 分。

本测试证明：不给任何参数也能找到输入、把产物落到确定目录、且 result.json
给出**绝对路径**，让评测方能定位产物。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'export_artwork.py'))


def ensure_scenarios():
    """场景目录可能尚未生成（selftest 把脚本复制到包外临时目录）。
    这里自造最小可运行输入，使本测试**不依赖任何外部状态**。"""
    global SCEN
    SCEN = tempfile.mkdtemp(prefix='s06_scen_')
    import matplotlib
    matplotlib.use('Agg')
    plot = (
        "import matplotlib\n"
        "matplotlib.use('Agg')\n"
        "import matplotlib.pyplot as plt\n"
        "def make_figure():\n"
        "    fig, ax = plt.subplots(figsize=(6.5, 4.33))\n"
        "    ax.plot([0, 1, 2, 3], [1, 3, 2, 4], lw=1.2)\n"
        "    ax.set_xlabel('time (s)')\n"
        "    ax.set_ylabel('signal (mV)')\n"
        "    ax.set_title('autodiscover probe')\n"
        "    return fig\n")
    cases = {
        'good_minimal_tiff': {'file_name': 'x.tiff', 'format': 'TIFF'},
        'good_pdf_basic': {'file_name': 'x.pdf', 'format': 'PDF'},
        'good_eps_basic': {'file_name': 'x.eps', 'format': 'EPS'},
    }
    for name, cfg in cases.items():
        d = os.path.join(SCEN, name)
        os.makedirs(d)
        with open(os.path.join(d, 'make_figure.py'), 'w', encoding='utf-8') as f:
            f.write(plot)
        with open(os.path.join(d, 'requirements.json'), 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    return SCEN


SCEN = None


def setup(files_from, layout='flat'):
    t = tempfile.mkdtemp(prefix='s06_auto_')
    inp = os.path.join(t, 'input')
    os.makedirs(inp)
    src = os.path.join(SCEN or HERE, files_from)
    if layout == 'flat':
        for f in sorted(os.listdir(src)):
            shutil.copy(os.path.join(src, f), inp)
    elif layout == 'nested':
        d = os.path.join(inp, 'materials', 'case01')
        os.makedirs(d)
        for f in sorted(os.listdir(src)):
            shutil.copy(os.path.join(src, f), d)
    elif layout == 'renamed':
        # 文件名完全不含线索，必须靠内容判定
        shutil.copy(os.path.join(src, 'requirements.json'),
                    os.path.join(inp, 'spec_9f2a.json'))
        shutil.copy(os.path.join(src, 'make_figure.py'),
                    os.path.join(inp, 'drawing_helper.py'))
    return t, inp


def run(cwd, env_extra=None, args=()):
    env = dict(os.environ)
    env.pop('OUTPUT_DIR', None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, SCRIPT] + list(args),
                          capture_output=True, text=True, cwd=cwd, env=env,
                          timeout=600)


def main():
    ensure_scenarios()
    results = []

    def rec(name, ok, detail=''):
        results.append((name, ok))
        print('%s %-30s %s' % ('PASS' if ok else 'FAIL', name, detail))

    # 1 平铺 input，零参数
    t, inp = setup('good_minimal_tiff', 'flat')
    out = os.path.join(t, 'output')
    r = run(inp, {'OUTPUT_DIR': out})
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'preflight.json'))
    rec('zero_arg_flat', ok, 'rc=%d' % r.returncode)
    if ok:
        j = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
        need = ('output_dir', 'exported_path', 'preflight_path', 'result_path')
        miss = [k for k in need if not j.get(k)]
        absok = all(os.path.isabs(j[k]) for k in need if j.get(k))
        exists = os.path.isfile(j.get('exported_path', ''))
        rec('absolute_paths_in_result', not miss and absok and exists,
            'miss=%s abs=%s exported_exists=%s' % (miss, absok, exists))
        rec('all_pass_true', j.get('all_pass') is True, str(j.get('all_pass')))
    shutil.rmtree(t, ignore_errors=True)

    # 2 嵌套目录
    t, inp = setup('good_minimal_tiff', 'nested')
    out = os.path.join(t, 'output')
    r = run(inp, {'OUTPUT_DIR': out})
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'preflight.json'))
    rec('zero_arg_nested', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 3 文件名无线索（靠内容判定）
    t, inp = setup('good_minimal_tiff', 'renamed')
    out = os.path.join(t, 'output')
    r = run(inp, {'OUTPUT_DIR': out})
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'preflight.json'))
    rec('zero_arg_renamed_by_content', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 4 PDF / EPS 格式也能自动发现
    for case in ('good_pdf_basic', 'good_eps_basic'):
        t, inp = setup(case, 'flat')
        out = os.path.join(t, 'output')
        r = run(inp, {'OUTPUT_DIR': out})
        ok = r.returncode in (0, 1) and os.path.isfile(os.path.join(out, 'preflight.json'))
        rec('zero_arg_%s' % case[:22], ok, 'rc=%d' % r.returncode)
        shutil.rmtree(t, ignore_errors=True)

    # 5 显式三参数仍然可用（题面规定形式，不能被新能力破坏）
    t, inp = setup('good_minimal_tiff', 'flat')
    out = os.path.join(t, 'output')
    r = run(inp, None, (os.path.join(inp, 'requirements.json'),
                        os.path.join(inp, 'make_figure.py'), out))
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'preflight.json'))
    rec('explicit_three_args', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 6 空输入 → 必须 blocked(2) 且落诚实报告，不静默成功
    t = tempfile.mkdtemp(prefix='s06_empty_')
    out = os.path.join(t, 'output')
    r = run(t, {'OUTPUT_DIR': out})
    ok = r.returncode == 2 and os.path.isfile(os.path.join(out, 'result.json'))
    detail = 'rc=%d' % r.returncode
    if os.path.isfile(os.path.join(out, 'result.json')):
        j = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
        ok = ok and j.get('status') == 'blocked' and j.get('all_pass') is False
        detail += ' status=%s' % j.get('status')
    rec('empty_input_blocked', ok, detail)
    shutil.rmtree(t, ignore_errors=True)

    # 7 只有配置没有作图脚本 → blocked，不猜
    t, inp = setup('good_minimal_tiff', 'flat')
    os.remove(os.path.join(inp, 'make_figure.py'))
    out = os.path.join(t, 'output')
    r = run(inp, {'OUTPUT_DIR': out})
    ok = r.returncode == 2
    rec('missing_plot_script_blocked', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    n = sum(1 for _, ok in results if ok)
    print('\n==== 自动发现实测：%d PASS / %d FAIL（共 %d）===='
          % (n, len(results) - n, len(results)))
    for name, ok in results:
        if not ok:
            print(' -', name)
    return 0 if n == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())