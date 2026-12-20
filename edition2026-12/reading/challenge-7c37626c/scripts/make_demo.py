#!/usr/bin/env python3
"""make_demo.py — challenge-7c37626c 演示数据（示意，非正式案例答案）

公式解析与数学推理。C01/C03 分支：publisher-source.xml（出版商 XML 原样副本风格）
+ source-formulas.xml（MathML 公式节点派生子集，保留分式/上下标/来源 ID）。
C02 分支：无公式表示（真实缺失），不得反推公式或填 0。
领域：电化学阻抗与扩散（具体公式，非旧学科标签补写）。
"""
import json
import os
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_7c_demo_')
if os.path.isdir(OUT):
    shutil.rmtree(OUT)  # 仅本脚本自建演示目录
os.makedirs(os.path.join(OUT, 'artifacts'))

M = 'http://www.w3.org/1998/Math/MathML'

# 三个公式：
# f1: Randles 阻抗实部 R_s + R_ct / (1 + omega^2 R_ct^2 C_dl^2)  —— 分式+上下标
# f2: 扩散系数 D = L^2 / (2 tau)  —— 分式+上标
# f3: 特征频率 f_c = 1 / (2 pi R_ct C_dl)  —— 分式+希腊 pi
formulas_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<formula-set xmlns:m="{M}" source="publisher-source.xml" extraction="derived-subset">
  <m:math id="f1" display="block">
    <m:msub><m:mi>Z</m:mi><m:mi>re</m:mi></m:msub>
    <m:mo>=</m:mo>
    <m:msub><m:mi>R</m:mi><m:mi>s</m:mi></m:msub>
    <m:mo>+</m:mo>
    <m:mfrac>
      <m:msub><m:mi>R</m:mi><m:mi>ct</m:mi></m:msub>
      <m:mrow><m:mn>1</m:mn><m:mo>+</m:mo>
        <m:msup><m:mi>omega</m:mi><m:mn>2</m:mn></m:msup>
        <m:msup><m:msub><m:mi>R</m:mi><m:mi>ct</m:mi></m:msub><m:mn>2</m:mn></m:msup>
        <m:msup><m:msub><m:mi>C</m:mi><m:mi>dl</m:mi></m:msub><m:mn>2</m:mn></m:msup>
      </m:mrow>
    </m:mfrac>
  </m:math>
  <m:math id="f2" display="block">
    <m:mi>D</m:mi><m:mo>=</m:mo>
    <m:mfrac>
      <m:msup><m:mi>L</m:mi><m:mn>2</m:mn></m:msup>
      <m:mrow><m:mn>2</m:mn><m:mi>tau</m:mi></m:mrow>
    </m:mfrac>
  </m:math>
  <m:math id="f3" display="block">
    <m:msub><m:mi>f</m:mi><m:mi>c</m:mi></m:msub><m:mo>=</m:mo>
    <m:mfrac>
      <m:mn>1</m:mn>
      <m:mrow><m:mn>2</m:mn><m:mi>pi</m:mi>
        <m:msub><m:mi>R</m:mi><m:mi>ct</m:mi></m:msub>
        <m:msub><m:mi>C</m:mi><m:mi>dl</m:mi></m:msub>
      </m:mrow>
    </m:mfrac>
  </m:math>
</formula-set>
'''
open(os.path.join(OUT, 'artifacts', 'source-formulas.xml'), 'w', encoding='utf-8').write(formulas_xml)

publisher_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<article xmlns:m="{M}">
  <front><article-title>Impedance and diffusion analysis of porous electrodes</article-title></front>
  <body>
    <p id="p1">The real part of the impedance follows the Randles circuit.</p>
    <p id="p2">where R_s is the series resistance, R_ct is the charge transfer resistance,
    C_dl is the double layer capacitance, and omega is the angular frequency.</p>
    <p id="p3">The diffusion coefficient D is estimated from the penetration length L
    and the characteristic time tau.</p>
    <p id="p4">The characteristic frequency f_c marks the apex of the semicircle,
    with pi the circle constant.</p>
    <p id="p5">Measurements: R_s = 2.0 Ohm, R_ct = 50 Ohm, C_dl = 0.0001 F,
    omega = 1000 s^-1. The reported real impedance is 4.0 Ohm.</p>
    <p id="p6">For the diffusion cell, L = 0.002 m and tau = 4.0 s, giving D = 5e-7 m^2/s.</p>
  </body>
</article>
'''
open(os.path.join(OUT, 'artifacts', 'publisher-source.xml'), 'w', encoding='utf-8').write(publisher_xml)

# 真实原文文本（texts.json）
texts = {'artifacts/publisher-source.xml': publisher_xml}
json.dump(texts, open(os.path.join(OUT, 'texts.json'), 'w'), ensure_ascii=False, indent=2)

# 转录（正例）：与 MathML 结构对照
# f1: mfrac=1, msub=4(Z_re,R_s,R_ct,C_dl 其中 R_ct/C_dl 在 msup 内), msup=3, msubsup=0
# 注意 MathML 里 R_ct 出现 2 次（分子+分母 msup 内），C_dl 1 次 msup 内，Z_re/R_s 各 1
# msub 计数：Z_re, R_s, R_ct(分子), R_ct(分母内), C_dl(分母内) = 5
# LaTeX: Z_{re} = R_{s} + \frac{R_{ct}}{1 + omega^{2} R_{ct}^{2} C_{dl}^{2}}
# ^ 数=3, _ 数=5, frac=1, nums={1,2}
transcribed = {'formulas': [
    {'eq_id': '(1)', 'source_id': 'f1',
     'latex': 'Z_{re} = R_{s} + \\frac{R_{ct}}{1 + omega^{2} R_{ct}^{2} C_{dl}^{2}}',
     'location': {'file': 'artifacts/publisher-source.xml', 'node': 'f1'}},
    {'eq_id': '(2)', 'source_id': 'f2',
     'latex': 'D = \\frac{L^{2}}{2 tau}',
     'location': {'file': 'artifacts/publisher-source.xml', 'node': 'f2'}},
    {'eq_id': '(3)', 'source_id': 'f3',
     'latex': 'f_{c} = \\frac{1}{2 pi R_{ct} C_{dl}}',
     'location': {'file': 'artifacts/publisher-source.xml', 'node': 'f3'}},
]}
json.dump(transcribed, open(os.path.join(OUT, 'transcribed.json'), 'w'), ensure_ascii=False, indent=2)

# 坏例：丢项（f1 分母少 C_dl^2）+ 上标错位（f2 L^2 写成 L_2）+ 幻影 source_id
transcribed_bad = json.loads(json.dumps(transcribed))
transcribed_bad['formulas'][0]['latex'] = 'Z_{re} = R_{s} + \\frac{R_{ct}}{1 + omega^{2} R_{ct}^{2}}'
transcribed_bad['formulas'][1]['latex'] = 'D = \\frac{L_{2}}{2 tau}'
transcribed_bad['formulas'].append(
    {'eq_id': '(9)', 'source_id': 'f9', 'latex': 'x = y', 'location': {}})
json.dump(transcribed_bad, open(os.path.join(OUT, 'transcribed_bad.json'), 'w'), ensure_ascii=False, indent=2)

# 变量表（正例）
variables = {'variables': [
    {'symbol': 'Z', 'latex': 'Z_{re}', 'meaning': '阻抗实部', 'unit': 'Ohm',
     'range': None, 'range_missing_noted': True, 'source': 'original',
     'quote': 'The real part of the impedance follows the Randles circuit.',
     'defined_at': {'file': 'artifacts/publisher-source.xml', 'para': 'p1'}},
    {'symbol': 'R', 'latex': 'R_{s}', 'meaning': '串联电阻', 'unit': 'Ohm',
     'range': None, 'range_missing_noted': True, 'source': 'original',
     'quote': 'R_s is the series resistance',
     'defined_at': {'para': 'p2'}},
    {'symbol': 'C', 'latex': 'C_{dl}', 'meaning': '双电层电容', 'unit': 'F',
     'range': None, 'range_missing_noted': True, 'source': 'original',
     'quote': 'C_dl is the double layer capacitance',
     'defined_at': {'para': 'p2'}},
    {'symbol': 'omega', 'latex': 'omega', 'meaning': '角频率', 'unit': 's^-1',
     'range': '>0', 'source': 'original',
     'quote': 'omega is the angular frequency', 'defined_at': {'para': 'p2'}},
    {'symbol': 'D', 'latex': 'D', 'meaning': '扩散系数', 'unit': 'm^2/s',
     'range': '>0', 'source': 'original',
     'quote': 'The diffusion coefficient D is estimated from the penetration length L',
     'defined_at': {'para': 'p3'}},
    {'symbol': 'L', 'latex': 'L', 'meaning': '穿透长度', 'unit': 'm',
     'range': '>0', 'source': 'original',
     'quote': 'the penetration length L', 'defined_at': {'para': 'p3'}},
    {'symbol': 'tau', 'latex': 'tau', 'meaning': '特征时间', 'unit': 's',
     'range': '>0', 'source': 'original',
     'quote': 'the characteristic time tau', 'defined_at': {'para': 'p3'}},
    {'symbol': 'f', 'latex': 'f_{c}', 'meaning': '特征频率', 'unit': 'Hz',
     'range': '>0', 'source': 'original',
     'quote': 'The characteristic frequency f_c marks the apex of the semicircle',
     'defined_at': {'para': 'p4'}},
    {'symbol': 'pi', 'latex': 'pi', 'meaning': '圆周率', 'unit': '',
     'unit_missing_reason': '无量纲常数', 'range': '3.14159...',
     'source': 'original', 'quote': 'pi the circle constant', 'defined_at': {'para': 'p4'}},
]}
json.dump(variables, open(os.path.join(OUT, 'variables.json'), 'w'), ensure_ascii=False, indent=2)

# 坏例：常识冒充原文（quote 不命中）+ contextual 无依据 + 单位缺失无说明 + 漏符号
variables_bad = json.loads(json.dumps(variables))
variables_bad['variables'][0]['quote'] = 'Z is defined as the imaginary part'  # 原文无此句
variables_bad['variables'][4]['source'] = 'contextual'
variables_bad['variables'][4]['inference_basis'] = ''
variables_bad['variables'][5]['unit'] = ''
variables_bad['variables'][5]['unit_missing_reason'] = ''
variables_bad['variables'] = [v for v in variables_bad['variables'] if v['symbol'] != 'tau']
json.dump(variables_bad, open(os.path.join(OUT, 'variables_bad.json'), 'w'), ensure_ascii=False, indent=2)

# 数值核验（正例）
# f1: Z_re = R_s + R_ct/(1+omega^2 R_ct^2 C_dl^2)
# R_s=2, R_ct=50, C_dl=1e-4, omega=1000
# omega^2=1e6, R_ct^2=2500, C_dl^2=1e-8 => 1e6*2500*1e-8=25 => 分母 26
# R_ct/26 = 50/26 = 1.923076923; Z_re = 2+1.923077 = 3.923077
# 论文报告 4.0 => rel_dev = |3.923-4|/4 = 0.0192 < 0.05 => match True
# f2: D = L^2/(2 tau) = (0.002)^2/(2*4) = 4e-6/8 = 5e-7  论文 5e-7 => match
verification = {'checks': [
    {'check_id': 'v1', 'eq_id': '(1)',
     'expression': 'R_s + R_ct / (1 + omega**2 * R_ct**2 * C_dl**2)',
     'result_unit': 'Ohm',
     'inputs': {'R_s': {'value': 2.0, 'unit': 'Ohm'},
                'R_ct': {'value': 50.0, 'unit': 'Ohm'},
                'C_dl': {'value': 0.0001, 'unit': 'F'},
                'omega': {'value': 1000.0, 'unit': 's^-1'}},
     'computed': 3.923076923076923, 'paper_value': 4.0,
     'note': 'Randles 实部，量纲 Ohm = Ohm + Ohm/(无量纲)'},
    {'check_id': 'v2', 'eq_id': '(2)',
     'expression': 'L**2 / (2 * tau)', 'result_unit': 'm^2/s',
     'inputs': {'L': {'value': 0.002, 'unit': 'm'}, 'tau': {'value': 4.0, 'unit': 's'}},
     'computed': 5e-7, 'paper_value': 5e-7, 'note': '扩散系数'},
    {'check_id': 'v3', 'eq_id': '(3)',
     'expression': '1 / (2 * pi * R_ct * C_dl)', 'result_unit': 'Hz',
     'inputs': {'R_ct': {'value': 50.0, 'unit': 'Ohm'},
                'C_dl': {'value': 0.0001, 'unit': 'F'}, 'pi': {'value': 3.141592653589793, 'unit': ''}},
     'computed': 31.83098861837907, 'paper_value': None,
     'note': '论文未报告 f_c 数值，match=null 诚实标注'},
]}
json.dump(verification, open(os.path.join(OUT, 'verification.json'), 'w'), ensure_ascii=False, indent=2)

# 坏例：自报 computed 错（数量级）+ 单位错（result_unit 声称 J）+ 除零 + 符号错
verification_bad = {'checks': [
    {'check_id': 'vb1', 'eq_id': '(1)',
     'expression': 'R_s + R_ct / (1 + omega**2 * R_ct**2 * C_dl**2)',
     'result_unit': 'J',  # 量纲错
     'inputs': {'R_s': {'value': 2.0, 'unit': 'Ohm'}, 'R_ct': {'value': 50.0, 'unit': 'Ohm'},
                'C_dl': {'value': 0.0001, 'unit': 'F'}, 'omega': {'value': 1000.0, 'unit': 's^-1'}},
     'computed': 39.23, 'paper_value': 4.0},  # 自报错10倍 + 数量级
    {'check_id': 'vb2', 'eq_id': '(2)', 'expression': 'L**2 / (2 * tau)',
     'result_unit': 'm^2/s',
     'inputs': {'L': {'value': 0.002, 'unit': 'm'}, 'tau': {'value': 0.0, 'unit': 's'}},
     'computed': 0.0, 'paper_value': None},  # 除零却填 0
]}
json.dump(verification_bad, open(os.path.join(OUT, 'verification_bad.json'), 'w'), ensure_ascii=False, indent=2)

# 推导（正例）
derivations = {'derivations': [
    {'eq_id': '(3)', 'depends_on': ['(1)'],
     'steps': [
         {'n': 1, 'action': '取 Randles 阻抗虚部为零的条件求半圆顶点频率',
          'uses': ['(1)'], 'assumption': '理想 Randles 电路，忽略 Warburg 扩散尾',
          'boundary': 'omega > 0', 'result': '顶点处 omega_c R_ct C_dl = 1'},
         {'n': 2, 'action': '由 omega_c = 2 pi f_c 解出 f_c',
          'uses': ['(1)'], 'assumption': '角频率与频率换算 omega = 2 pi f',
          'boundary': 'f_c > 0', 'result': 'f_c = 1 / (2 pi R_ct C_dl)'},
     ]},
]}
json.dump(derivations, open(os.path.join(OUT, 'derivations.json'), 'w'), ensure_ascii=False, indent=2)

derivations_bad = {'derivations': [
    {'eq_id': '(3)', 'depends_on': ['(99)'],  # 依赖断裂
     'steps': [{'n': 1, 'action': '直接写出', 'uses': [], 'assumption': '', 'result': 'f_c'}]},
]}
json.dump(derivations_bad, open(os.path.join(OUT, 'derivations_bad.json'), 'w'), ensure_ascii=False, indent=2)

# C02 缺失分支：空公式目录
os.makedirs(os.path.join(OUT, 'c02_empty'), exist_ok=True)
open(os.path.join(OUT, 'c02_empty', 'source-formulas.xml'), 'w').write(
    '<?xml version="1.0"?><formula-set></formula-set>')
json.dump({'formulas': []}, open(os.path.join(OUT, 'transcribed_empty.json'), 'w'))
json.dump({'variables': []}, open(os.path.join(OUT, 'variables_empty.json'), 'w'))
json.dump({'checks': []}, open(os.path.join(OUT, 'verification_empty.json'), 'w'))

print('demo written:', OUT)
print('formulas: 3 (f1 Randles / f2 diffusion / f3 characteristic freq)')
