#!/usr/bin/env python3
"""真实运行包内两份候选数值方法（本期「必须实际运行」的执行器）。

用法:
    python3 run_candidates.py <methodA入口> <methodB入口> [--repeat 2] [--timeout 120] \
        [--args "--seed 1"] [--labels method_A,method_B]

对每个入口用 subprocess 真实执行，捕获 stdout / stderr / 退出码 / 墙钟耗时。
指标提取顺序: (1) stdout 中的 JSON 对象里的数值键; (2) `metric=value` / `metric: value` 行。
失败如实记录完整 stderr 与退出码，指标置 null，绝不编造数值。

产物:
    runs.csv            method,repeat,entry,sha256,exit_code,wall_time_s,status,metrics_json
    run_log_<label>.txt 每次运行的完整命令/stdout/stderr（追加）
    metrics_raw.json    {label: {"runs":[{metric:value,...}], "spread":{metric:极差},
                                 "status":"ok|run_failed|timeout|no_metric_extracted"}}
所有方法均运行失败时退出码 1。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

NUMPAIR = re.compile(r'([A-Za-z_][A-Za-z_0-9.\-]*)\s*[:=]\s*(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)')


def sha256(path):
    try:
        h = hashlib.sha256()
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(65536), b''):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def extract_metrics(text):
    out = {}
    for m in re.finditer(r'\{[^{}]*\}', text, re.S):
        try:
            obj = json.loads(m.group())
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out[str(k)] = float(v)
    if not out:
        for k, v in NUMPAIR.findall(text):
            try:
                out[k] = float(v)
            except ValueError:
                pass
    return out


def run_one(entry, label, rep, extra, timeout, logf):
    cmd = [sys.executable, entry] + (extra.split() if extra else [])
    t0 = time.time()
    status, out, err, code = 'ok', '', '', None
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out, err, code = p.stdout, p.stderr, p.returncode
        if code != 0:
            status = 'run_failed'
    except subprocess.TimeoutExpired as e:
        status = 'timeout'
        out = (e.stdout or b'').decode('utf-8', 'replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        err = (e.stderr or b'').decode('utf-8', 'replace') if isinstance(e.stderr, bytes) else (e.stderr or '')
        err += '\n[TIMEOUT after %ss]' % timeout
    except OSError as e:
        status, err = 'run_failed', 'OSError: %s' % e
    wall = round(time.time() - t0, 4)
    metrics = extract_metrics(out) if status == 'ok' else {}
    if status == 'ok' and not metrics:
        status = 'no_metric_extracted'
    logf.write('\n===== %s repeat=%d =====\nCMD: %s\nEXIT: %s  WALL: %ss  STATUS: %s\n'
               '--- STDOUT ---\n%s\n--- STDERR ---\n%s\n'
               % (label, rep, ' '.join(cmd), code, wall, status, out, err))
    logf.flush()
    return {'method': label, 'repeat': rep, 'entry': entry, 'sha256': sha256(entry),
            'exit_code': code, 'wall_time_s': wall, 'status': status, 'metrics': metrics}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('entries', nargs='+')
    ap.add_argument('--repeat', type=int, default=2)
    ap.add_argument('--timeout', type=int, default=120)
    ap.add_argument('--args', default='')
    ap.add_argument('--labels', default='')
    a = ap.parse_args()
    labels = a.labels.split(',') if a.labels else ['method_%s' % chr(65 + i)
                                                  for i in range(len(a.entries))]
    import csv
    rows, raw, any_ok = [], {}, False
    for entry, label in zip(a.entries, labels):
        runs = []
        with open('run_log_%s.txt' % label, 'w', encoding='utf-8') as logf:
            for rep in range(1, a.repeat + 1):
                r = run_one(entry, label, rep, a.args, a.timeout, logf)
                runs.append(r)
                rows.append([r['method'], r['repeat'], r['entry'], r['sha256'],
                             r['exit_code'], r['wall_time_s'], r['status'],
                             json.dumps(r['metrics'], ensure_ascii=False)])
        ok_runs = [r for r in runs if r['status'] == 'ok']
        spread = {}
        if ok_runs:
            any_ok = True
            for k in ok_runs[0]['metrics']:
                vals = [r['metrics'][k] for r in ok_runs if k in r['metrics']]
                if len(vals) > 1:
                    spread[k] = round(max(vals) - min(vals), 12)
        statuses = [r['status'] for r in runs]
        st = 'ok' if ok_runs else statuses[0]
        raw[label] = {'entry': entry, 'sha256': sha256(entry), 'status': st,
                      'runs': [r['metrics'] for r in ok_runs],
                      'all_statuses': statuses, 'spread': spread,
                      'exit_codes': [r['exit_code'] for r in runs],
                      'wall_times': [r['wall_time_s'] for r in runs]}
    with open('runs.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['method', 'repeat', 'entry', 'sha256', 'exit_code',
                    'wall_time_s', 'status', 'metrics_json'])
        w.writerows(rows)
    json.dump(raw, open('metrics_raw.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for label, d in raw.items():
        print('%s: status=%s runs_ok=%d spread=%s'
              % (label, d['status'], len(d['runs']), d['spread']))
    print('runs.csv: %d executions; metrics_raw.json written' % len(rows))
    sys.exit(0 if any_ok else 1)


if __name__ == '__main__':
    main()