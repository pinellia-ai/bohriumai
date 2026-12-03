#!/usr/bin/env python3
r"""mathml_structure_audit.py — MathML 公式结构还原审计（认得准）

本期修订口径：C01/C03 提供 artifacts/publisher-source.xml（出版商 XML 原样副本）
与 artifacts/source-formulas.xml（实际公式节点派生子集，保留 MathML 分式/上下标/来源 ID）。
**公式目录不是线性化答案或推导**——本脚本从真实 MathML 节点还原结构，
与参赛者转录的 LaTeX 做结构对照，拦截上下标错位/合并/丢项/括号层级错。

判据：
  1. 每个 source-formulas.xml 里的公式节点（m:math / math）必须被登记（eq_id/source_id），
     漏登记 ⇒ coverage FAIL。
  2. MathML 结构特征提取：分式(mfrac)数、上标(msup)数、下标(msub)数、
     上下标(msubsup)数、根式(msqrt/mroot)数、围栏(mfenced)数、
     标识符(mi)集合、数字(mn)集合、运算符(mo)集合。
  3. LaTeX 转录对照：\frac 数==mfrac 数、^ 数==msup+msubsup 数、_ 数==msub+msubsup 数、
     \sqrt 数==msqrt+mroot 数；希腊字母命令与 mi 内容对照；
     数字 token 集合必须一致（丢项/添项拦截）。
  4. 括号配对：LaTeX 中 { } 配对、\left( \right) 配对；不配对 ⇒ FAIL。
  5. 来源 ID 保留：转录必须携带 source_id 指回 XML 节点，不得自造编号。
  6. C02 缺失分支：source-formulas.xml 不存在/为空 ⇒ status=insufficient_evidence，
     **不得反推公式或把未知填 0**，退出 1 并登记缺失。

用法:
  python3 mathml_structure_audit.py --formulas-xml artifacts/source-formulas.xml \
      --transcribed transcribed.json [--out OUTDIR]

transcribed.json: {"formulas":[{eq_id, source_id, latex, location:{...}}...]}
产物: mathml_features.csv / latex_compare.csv / structure_reconciliation.csv /
      formula_inventory.json
退出码: 0 全过 / 1 有阻断或证据不足 / 2 输入不可用 / 3 能力不可用
确定性: 集合遍历一律 sorted()；XML 按文档序。
"""
import argparse
import csv
import json
import os
import re
import sys
from xml.etree import ElementTree as ET

M = '{http://www.w3.org/1998/Math/MathML}'
GREEK = {'α': r'\alpha', 'β': r'\beta', 'γ': r'\gamma', 'δ': r'\delta',
         'ε': r'\epsilon', 'ζ': r'\zeta', 'η': r'\eta', 'θ': r'\theta',
         'λ': r'\lambda', 'μ': r'\mu', 'ν': r'\nu', 'ξ': r'\xi', 'π': r'\pi',
         'ρ': r'\rho', 'σ': r'\sigma', 'τ': r'\tau', 'φ': r'\phi', 'χ': r'\chi',
         'ψ': r'\psi', 'ω': r'\omega', 'Γ': r'\Gamma', 'Δ': r'\Delta',
         'Θ': r'\Theta', 'Λ': r'\Lambda', 'Σ': r'\Sigma', 'Φ': r'\Phi',
         'Ω': r'\Omega'}


def local(tag):
    return tag.split('}')[-1]


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def features_of(math_el):
    """统计 MathML 结构特征与 token 集合。"""
    feat = {'mfrac': 0, 'msup': 0, 'msub': 0, 'msubsup': 0,
            'msqrt': 0, 'mroot': 0, 'mfenced': 0}
    mi, mn, mo = set(), set(), set()
    for el in math_el.iter():
        t = local(el.tag)
        if t in feat:
            feat[t] += 1
        txt = (el.text or '').strip()
        if t == 'mi' and txt:
            mi.add(txt)
        elif t == 'mn' and txt:
            mn.add(txt)
        elif t == 'mo' and txt:
            mo.add(txt)
    return feat, mi, mn, mo


def latex_features(latex):
    r"""从 LaTeX 提取对照特征（清洗 \left \right \, \; 等修饰）。"""
    s = latex
    s = re.sub(r'\$+', '', s)
    n_frac = len(re.findall(r'\\frac\b', s))
    n_sqrt = len(re.findall(r'\\sqrt\b', s))
    # 上下标：去掉 \left( \right) 后数 ^ 与 _（排除 \^ 转义）
    n_sup = len(re.findall(r'(?<!\\)\^', s))
    n_sub = len(re.findall(r'(?<!\\)_', s))
    nums = set(re.findall(r'(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])', s))
    greek_cmds = set(re.findall(r'\\([A-Za-z]+)', s))
    braces_ok = (s.count('{') == s.count('}'))
    lr_ok = (len(re.findall(r'\\left', s)) == len(re.findall(r'\\right', s)))
    return {'frac': n_frac, 'sqrt': n_sqrt, 'sup': n_sup, 'sub': n_sub,
            'nums': nums, 'cmds': greek_cmds,
            'braces_ok': braces_ok, 'lr_ok': lr_ok}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--formulas-xml', required=True)
    ap.add_argument('--transcribed', required=True)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    blocking, recovery = [], []
    # ---- C02 缺失分支 ----
    if not os.path.isfile(a.formulas_xml):
        print('INSUFFICIENT_EVIDENCE: source-formulas.xml 不存在（C02 真实缺失分支）；'
              '不得反推公式或把未知填 0', file=sys.stderr)
        with open(os.path.join(a.out, 'formula_inventory.json'), 'w', encoding='utf-8') as f:
            json.dump({'status': 'insufficient_evidence', 'formulas_source': 0,
                       'reason': 'source-formulas.xml missing'}, f, ensure_ascii=False, indent=2)
        sys.exit(1)
    try:
        tree = ET.parse(a.formulas_xml)
    except ET.ParseError as e:
        print(f'INPUT_UNUSABLE xml: {e}', file=sys.stderr)
        sys.exit(2)
    root = tree.getroot()
    maths = [el for el in root.iter() if local(el.tag) == 'math']
    if not maths:
        print('INSUFFICIENT_EVIDENCE: XML 内无 math 节点（真实缺失分支）', file=sys.stderr)
        with open(os.path.join(a.out, 'formula_inventory.json'), 'w', encoding='utf-8') as f:
            json.dump({'status': 'insufficient_evidence', 'formulas_source': 0,
                       'reason': 'no math nodes'}, f, ensure_ascii=False, indent=2)
        sys.exit(1)

    # 来源 ID：优先 math 的 id/alttext 属性或父节点 id
    src = {}
    for i, m in enumerate(maths):
        sid = m.get('id') or m.get('alttext') or ''
        if not sid:
            parent = root.find(f'.//*[@id]')
            sid = f'formula-{i + 1}'
            recovery.append(f'source_id_generated:{sid}（XML 节点无 id，按文档序编号并登记）')
        src[sid] = m

    trans = load_json(a.transcribed).get('formulas', [])
    tr_by_sid = {}
    for t in trans:
        sid = t.get('source_id', '')
        if not sid:
            blocking.append(('transcribed_missing_source_id', t.get('eq_id', '')))
            continue
        if sid in tr_by_sid:
            blocking.append(('duplicate_source_id', sid))
        tr_by_sid[sid] = t

    feat_rows, cmp_rows = [], []
    missing = sorted(set(src) - set(tr_by_sid))
    phantom = sorted(set(tr_by_sid) - set(src))
    if missing:
        blocking.append(('formulas_not_transcribed', ','.join(missing)))
    if phantom:
        blocking.append(('transcribed_phantom_source_id', ','.join(phantom)))

    for sid in sorted(src):
        m = src[sid]
        feat, mi, mn, mo = features_of(m)
        feat_rows.append([sid, feat['mfrac'], feat['msup'], feat['msub'],
                          feat['msubsup'], feat['msqrt'] + feat['mroot'],
                          feat['mfenced'], ','.join(sorted(mi)),
                          ','.join(sorted(mn)), ','.join(sorted(mo))])
        t = tr_by_sid.get(sid)
        if t is None:
            cmp_rows.append([sid, '', 'MISSING', 'not_transcribed'])
            continue
        latex = t.get('latex', '')
        lf = latex_features(latex)
        issues = []
        if not latex.strip():
            issues.append('latex_empty')
        if lf['frac'] != feat['mfrac']:
            issues.append(f"frac_mismatch:latex={lf['frac']},mathml={feat['mfrac']}")
        exp_sup = feat['msup'] + feat['msubsup']
        exp_sub = feat['msub'] + feat['msubsup']
        if lf['sup'] != exp_sup:
            issues.append(f"sup_mismatch:latex={lf['sup']},mathml={exp_sup}")
        if lf['sub'] != exp_sub:
            issues.append(f"sub_mismatch:latex={lf['sub']},mathml={exp_sub}")
        exp_sqrt = feat['msqrt'] + feat['mroot']
        if lf['sqrt'] != exp_sqrt:
            issues.append(f"sqrt_mismatch:latex={lf['sqrt']},mathml={exp_sqrt}")
        if not lf['braces_ok']:
            issues.append('braces_unbalanced')
        if not lf['lr_ok']:
            issues.append('left_right_unbalanced')
        # 数字 token 对照（丢项/添项）
        miss_n = sorted(mn - lf['nums'])
        extra_n = sorted(lf['nums'] - mn)
        if miss_n:
            issues.append('numbers_missing:' + ','.join(miss_n))
        if extra_n:
            issues.append('numbers_added:' + ','.join(extra_n))
        # 希腊字母对照：MathML mi 中的希腊字符须有对应命令
        for g in sorted(mi):
            if g in GREEK and GREEK[g] not in lf['cmds'] and g not in latex:
                issues.append(f'greek_missing:{g}')
        # 标识符覆盖：mi 单字母变量须在 latex 出现（多字母函数名允许 \mathrm 等）
        for v in sorted(mi):
            if len(v) == 1 and v.isalpha() and v not in latex:
                issues.append(f'identifier_missing:{v}')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'formula:{sid}', ';'.join(issues)))
        cmp_rows.append([sid, t.get('eq_id', ''), v, ';'.join(issues)])

    checks = [
        ('source_formulas_eq_features', len(src), len(feat_rows)),
        ('transcribed_covers_source', len(src), len(src) - len(missing)),
        ('no_phantom_transcription', 0, len(phantom)),
        ('compare_pass_eq_compared', len(cmp_rows),
         sum(1 for r in cmp_rows if r[2] == 'PASS')),
    ]
    rec_rows = []
    all_pass = True
    for name, exp, act in checks:
        ok = (exp == act)
        all_pass &= ok
        rec_rows.append([name, exp, act, 'PASS' if ok else 'FAIL'])
    for name, detail in blocking:
        all_pass = False
        rec_rows.append([name, '0_issues', detail, 'FAIL'])

    def wcsv(fn, header, rows):
        with open(os.path.join(a.out, fn), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    wcsv('mathml_features.csv',
         ['source_id', 'mfrac', 'msup', 'msub', 'msubsup', 'roots', 'mfenced',
          'identifiers', 'numbers', 'operators'], feat_rows)
    wcsv('latex_compare.csv', ['source_id', 'eq_id', 'verdict', 'issues'], cmp_rows)
    wcsv('structure_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'formula_inventory.json'), 'w', encoding='utf-8') as f:
        json.dump({'status': 'success' if all_pass else 'partial',
                   'formulas_source': len(src), 'transcribed': len(tr_by_sid),
                   'missing': missing, 'phantom': phantom, 'recovery': sorted(recovery)},
                  f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'mathml_structure_audit: source={len(src)} transcribed={len(tr_by_sid)} '
          f'missing={len(missing)} phantom={len(phantom)}; '
          f'checks={len(rec_rows)} blocking={len(blocking)}')
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
