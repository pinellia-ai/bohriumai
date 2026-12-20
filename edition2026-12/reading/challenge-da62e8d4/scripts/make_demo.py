#!/usr/bin/env python3
"""构造 reproduction-checklist-report 演示输入（示意数据，非任何正式案例答案）。

场景：一篇合成论文「梯度下降拟合正弦回归」+ 包内两份候选数值方法
（method_A 闭式解 / method_B 迭代梯度下降），方法脚本是真实可运行的
Python（输出 JSON 指标，被 run_candidates.py 真实执行）。

产物（全部写 SELFTEST_OUT/临时目录，包内零二进制）：
  paper.txt            合成论文（含方法/参数/结果段，供清单抽取演示）
  method_A.py          候选方法 A：正规方程闭式解
  method_B.py          候选方法 B：梯度下降迭代解
  paper_values.json    论文报告值（rmse/r2）
  case.json            含 output_contract 与 case_id（模拟评测输入布局）

生成后打印全链路冒烟命令（env_snapshot → run_candidates → compare_metrics）。
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

PAPER = """Synthetic Demo Paper: Closed-Form vs Iterative Solver for Sine Regression
(合成演示论文，非任何真实文献；正式案例材料仅评测期提供)

1. Methods
We fit y = a*sin(b*x) on 40 grid points in [0, pi] with additive noise 0.05.
Method A solves the normal equations of the linearized basis (sin, cos) in closed form.
Method B performs full-batch gradient descent for 2000 iterations, learning rate 0.01.

2. Parameters
learning rate: 0.01 (paper-stated, Section 2); grid points: 40 (paper-stated);
noise sigma: 0.05 (paper-stated); random seed: 7 (self-set, not stated in paper).

3. Results
The paper reports rmse = 0.049 and r2 = 0.981 for the reference implementation.
Both methods were evaluated on the same synthetic test set; metric definitions are
identical (RMSE in y-units, R^2 on held-out noise draw with seed 7).

4. Artifacts
Code: demo repository snapshot commit 7c9d2e1 (registered, synthetic).
Data: generated in-memory at runtime; no external dataset required.
License: MIT (synthetic declaration).
"""

METHOD_COMMON = r'''
import json, math, random, sys

def dataset(seed=7, n=40, noise=0.05):
    rnd = random.Random(seed)
    xs = [math.pi * i / (n - 1) for i in range(n)]
    ys = [1.8 * math.sin(2.2 * x) + 0.3 + rnd.gauss(0.0, noise) for x in xs]
    return xs, ys

def rmse_r2(xs, ys, f):
    n = len(xs)
    se = sum((f(x) - y) ** 2 for x, y in zip(xs, ys))
    rmse = math.sqrt(se / n)
    my = sum(ys) / n
    sst = sum((y - my) ** 2 for y in ys)
    r2 = 1.0 - se / sst if sst else float('nan')
    return rmse, r2
'''

METHOD_A = METHOD_COMMON + r'''

def main():
    xs, ys = dataset()
    # 线性化基 sin/cos 正规方程闭式解
    n = len(xs)
    Sss = sum(math.sin(2.2 * x) ** 2 for x in xs)
    Scc = sum(math.cos(2.2 * x) ** 2 for x in xs)
    Ssc = sum(math.sin(2.2 * x) * math.cos(2.2 * x) for x in xs)
    Ss0 = sum(math.sin(2.2 * x) for x in xs)
    Sc0 = sum(math.cos(2.2 * x) for x in xs)
    Sy_s = sum(y * math.sin(2.2 * x) for x, y in zip(xs, ys))
    Sy_c = sum(y * math.cos(2.2 * x) for x, y in zip(xs, ys))
    Sy0 = sum(ys)
    det = n * (Sss * Scc - Ssc * Ssc) - Ss0 * (Scc * Ss0 - Ssc * Sc0) \
        + Sc0 * (Ssc * Ss0 - Sss * Sc0)
    rhs = [Sy_s, Sy_c, Sy0]
    m11, m12, m13 = Sss, Ssc, Ss0
    m21, m22, m23 = Ssc, Scc, Sc0
    m31, m32, m33 = Ss0, Sc0, n
    def solve3(A, b):
        import copy
        M = [row[:] + [bv] for row, bv in zip(A, b)]
        for i in range(3):
            p = max(range(i, 3), key=lambda r: abs(M[r][i]))
            M[i], M[p] = M[p], M[i]
            for r in range(3):
                if r == i:
                    continue
                fac = M[r][i] / M[i][i]
                for c in range(i, 4):
                    M[r][c] -= fac * M[i][c]
        return [M[i][3] / M[i][i] for i in range(3)]
    A1, A2, b0 = solve3([[m11, m12, m13], [m21, m22, m23], [m31, m32, m33]], rhs)
    rmse, r2 = rmse_r2(xs, ys, lambda x: A1 * math.sin(2.2 * x) + A2 * math.cos(2.2 * x) + b0)
    print(json.dumps({'rmse': round(rmse, 6), 'r2': round(r2, 6)}))

if __name__ == '__main__':
    main()
'''

METHOD_B = METHOD_COMMON + r'''

def main():
    xs, ys = dataset()
    # 梯度下降迭代解（全批 2000 步，lr=0.01，初值 0）
    w1 = w2 = b = 0.0
    lr = 0.01
    n = len(xs)
    for _ in range(2000):
        g1 = g2 = gb = 0.0
        for x, y in zip(xs, ys):
            s, c = math.sin(2.2 * x), math.cos(2.2 * x)
            e = w1 * s + w2 * c + b - y
            g1 += 2.0 * e * s / n
            g2 += 2.0 * e * c / n
            gb += 2.0 * e / n
        w1 -= lr * g1
        w2 -= lr * g2
        b -= lr * gb
    rmse, r2 = rmse_r2(xs, ys, lambda x: w1 * math.sin(2.2 * x) + w2 * math.cos(2.2 * x) + b)
    print(json.dumps({'rmse': round(rmse, 6), 'r2': round(r2, 6)}))

if __name__ == '__main__':
    main()
'''

CASE = {
    'case_id': 'demo-repro-001',
    'task': 'reproduction_verification',
    'output_contract': {
        'result.json': ['case_id', 'task', 'status', 'paper', 'checklist',
                        'environment', 'parameters', 'scenario_type',
                        'scope_disclaimer', 'tolerance_declared_file',
                        'tolerance_sha256', 'env_snapshot_file',
                        'candidate_runs', 'comparison', 'verdict',
                        'attribution', 'gaps', 'uncertainty_notes', 'changes'],
    },
}


def main():
    outd = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_da62_demo_')
    os.makedirs(outd, exist_ok=True)
    open(os.path.join(outd, 'paper.txt'), 'w', encoding='utf-8').write(PAPER)
    a_path = os.path.join(outd, 'method_A.py')
    b_path = os.path.join(outd, 'method_B.py')
    open(a_path, 'w', encoding='utf-8').write(METHOD_A)
    open(b_path, 'w', encoding='utf-8').write(METHOD_B)
    json.dump({'rmse': 0.049, 'r2': 0.981},
              open(os.path.join(outd, 'paper_values.json'), 'w', encoding='utf-8'),
              indent=1)
    json.dump(CASE, open(os.path.join(outd, 'case.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('demo input ready: %s' % outd)
    print()
    print('# 全链路冒烟（与 SKILL §3 Step 2.5/3/4 一致，均应在 demo 目录内执行）：')
    print('python3 "%s/scripts/env_snapshot.py" %s   # 产物落 CWD'
          % (os.path.dirname(HERE), outd))
    print("""python3 - <<'PY'   # 事前容差落盘（必须在 run 之前）
import json
json.dump({'declared_at': 'pre-run', 'tolerances': [
    {'metric': 'rmse', 'tolerance': 0.02, 'type': 'abs',
     'basis': 'noise sigma 0.05, 3-sigma bound'},
    {'metric': 'r2', 'tolerance': 0.05, 'type': 'abs',
     'basis': 'synthetic reference spread'}]},
    open('%s/tolerance_declared.json', 'w'), indent=1)
PY""" % outd)
    print('python3 "%s/scripts/run_candidates.py" %s/method_A.py %s/method_B.py '
          '--repeat 2 --labels method_A,method_B   # 在 demo 目录内执行（产物落 CWD）'
          % (os.path.dirname(HERE), outd, outd))
    print('python3 "%s/scripts/compare_metrics.py" %s/metrics_raw.json '
          '%s/tolerance_declared.json --paper %s/paper_values.json'
          % (os.path.dirname(HERE), outd, outd, outd))
    print()
    print('# 预期（两法同数据，闭式解 vs 梯度下降，差异真实可复算）：')
    print('  method_A/method_B status=ok，metrics_raw 含 rmse/r2 真实数值；')
    print('  comparison.csv dev_AB 为真实方法差；verdict 判 A/B within 情形；')
    print('  运行失败时 run_failed + 完整 stderr，绝不编造数值。')
    print('  （示意数据，非任何正式案例答案）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
