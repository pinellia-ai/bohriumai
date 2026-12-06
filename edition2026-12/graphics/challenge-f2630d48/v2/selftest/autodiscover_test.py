#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G04 零参数自动发现实测（自包含，不依赖外部场景目录）。

为什么必须做：若运行环境没有 case.json，就没有 output_contract 告知输出路径。
上一版只写占位符 `<输出目录>`，AI 无从得知往哪写 → "脚本跑了但评测找不到产物"
（平台判词 did not find a complete, genuinely-derived solution，outcome=failed）。
同赛道有 case.json 的题得 89 分，差别只在产物能否被定位。

本测试证明：零参数也能靠**文件内容**找到输入、落到确定目录、
result.json 给绝对路径，且空输入如实 blocked。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'fix_labels.py'))


def make_original(path):
    """造一张含文字与连接箭头的真实风格图（与主流程判据相关）。"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrow
    w, h = 1100, 760
    fig = plt.figure(figsize=(w / 100.0, h / 100.0), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis('off')
    for i, (x, t) in enumerate([(90, 'MAPs'), (420, 'ECM degradation')]):
        ax.add_patch(FancyBboxPatch((x, 150), 210, 78,
                                    boxstyle='round,pad=0,rounding_size=9',
                                    facecolor='#2f6fb0', alpha=0.16,
                                    edgecolor='#2f6fb0', lw=2.0))
        ax.text(x + 105, 189, t, ha='center', va='center', fontsize=15)
    ax.add_patch(FancyArrow(300, 189, 118, 0, width=1.8, head_width=14,
                            head_length=12, length_includes_head=True,
                            color='#333333'))
    fig.savefig(path, dpi=100)
    plt.close(fig)


def setup(layout='flat', with_case=True, lang='en'):
    t = tempfile.mkdtemp(prefix='g04_auto_')
    inp = os.path.join(t, 'input')
    d = inp if layout == 'flat' else os.path.join(inp, 'materials', 'c01')
    os.makedirs(d, exist_ok=True)
    make_original(os.path.join(d, 'original.png'))
    edits = {'lang': lang, 'edits': [{'old': 'MAPs', 'new': 'MMPs',
                                      'bbox': [160, 172, 232, 200]}]}
    en = 'edits.json' if layout != 'renamed' else 'spec_a91.json'
    with open(os.path.join(d, en), 'w', encoding='utf-8') as f:
        json.dump(edits, f, ensure_ascii=False)
    with open(os.path.join(d, 'font_rules.json'), 'w', encoding='utf-8') as f:
        json.dump({'font_family': 'DejaVu Sans', 'min_font_size': 11}, f)
    if with_case:
        with open(os.path.join(d, 'case.json'), 'w', encoding='utf-8') as f:
            json.dump({'case_id': 'AUTO-PROBE', 'output_root': '/app/output',
                       'output_contract': {
                           'figure': {'type': 'path', 'required': True,
                                      'value': 'figure.png'},
                           'labels_check': {'type': 'path', 'required': True,
                                            'value': 'labels_check.json'}}}, f)
    return t, inp, d


def run(cwd, out=None, args=()):
    env = dict(os.environ)
    env.pop('OUTPUT_DIR', None)
    if out:
        env['OUTPUT_DIR'] = out
    return subprocess.run([sys.executable, SCRIPT] + list(args),
                          capture_output=True, text=True, cwd=cwd, env=env,
                          timeout=600)


def main():
    results = []

    def rec(name, ok, detail=''):
        results.append((name, ok))
        print('%s %-32s %s' % ('PASS' if ok else 'FAIL', name, detail))

    # 1 平铺零参数
    t, inp, d = setup('flat')
    out = os.path.join(t, 'output')
    r = run(inp, out)
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'figure.png'))
    rec('zero_arg_flat', ok, 'rc=%d' % r.returncode)
    if ok:
        j = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
        need = ('output_dir', 'figure_path', 'labels_check_path', 'result_path')
        miss = [k for k in need if not j.get(k)]
        absok = all(os.path.isabs(j[k]) for k in need if j.get(k))
        ex = os.path.isfile(j.get('figure_path', ''))
        rec('absolute_paths_in_result', not miss and absok and ex,
            'miss=%s abs=%s figure_exists=%s' % (miss, absok, ex))
        rec('all_pass_true', j.get('all_pass') is True, str(j.get('all_pass')))
    shutil.rmtree(t, ignore_errors=True)

    # 2 无 case.json（本题真实风险场景）
    t, inp, d = setup('flat', with_case=False)
    out = os.path.join(t, 'output')
    r = run(inp, out)
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'labels_check.json'))
    rec('zero_arg_no_case_json', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 3 嵌套目录
    t, inp, d = setup('nested')
    out = os.path.join(t, 'output')
    r = run(inp, out)
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'figure.png'))
    rec('zero_arg_nested', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 4 文件名无线索（靠内容判定）
    t, inp, d = setup('renamed')
    out = os.path.join(t, 'output')
    r = run(inp, out)
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'figure.png'))
    rec('zero_arg_renamed_by_content', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 5 显式三参数仍可用（题面规定形式）
    t, inp, d = setup('flat')
    out = os.path.join(t, 'output')
    r = run(inp, None, (os.path.join(d, 'edits.json'),
                        os.path.join(d, 'original.png'), out))
    ok = r.returncode == 0 and os.path.isfile(os.path.join(out, 'figure.png'))
    rec('explicit_three_args', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 6 显式参数 + --font-rules 不被位置参数解析吃掉
    t, inp, d = setup('flat')
    out = os.path.join(t, 'output')
    r = run(inp, None, (os.path.join(d, 'edits.json'),
                        os.path.join(d, 'original.png'), out,
                        '--font-rules', os.path.join(d, 'font_rules.json')))
    ok = r.returncode == 0
    if ok:
        lc = json.load(open(os.path.join(out, 'labels_check.json'), encoding='utf-8'))
        ok = bool(lc.get('font_rules', {}).get('min_size_px'))
    rec('explicit_with_flags', ok, 'rc=%d' % r.returncode)
    shutil.rmtree(t, ignore_errors=True)

    # 7 空输入 → blocked(2) + 诚实报告
    t = tempfile.mkdtemp(prefix='g04_empty_')
    out = os.path.join(t, 'output')
    r = run(t, out)
    ok = r.returncode == 2
    detail = 'rc=%d' % r.returncode
    p = os.path.join(out, 'result.json')
    if os.path.isfile(p):
        j = json.load(open(p, encoding='utf-8'))
        ok = ok and j.get('status') == 'blocked' and j.get('all_pass') is False
        detail += ' status=%s' % j.get('status')
    rec('empty_input_blocked', ok, detail)
    shutil.rmtree(t, ignore_errors=True)

    # 8 只有原图没有 edits → blocked，不猜
    t, inp, d = setup('flat')
    os.remove(os.path.join(d, 'edits.json'))
    os.remove(os.path.join(d, 'case.json'))
    out = os.path.join(t, 'output')
    r = run(inp, out)
    rec('missing_edits_blocked', r.returncode == 2, 'rc=%d' % r.returncode)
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