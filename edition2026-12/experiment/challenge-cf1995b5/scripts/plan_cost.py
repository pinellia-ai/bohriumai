#!/usr/bin/env python3
"""方案成本与关键路径排期（真实算术，不口算）。

用法:
    python3 plan_cost.py contracts.json plan_P1.json [plan_P2.json ...]

contracts.json（组织方给定的资源/单价/排期合同，只读不改）:
    {"currency":"CNY",
     "prices":{"r3":{"name":"酶液","unit":"mL","unit_price":12.5,"source_ref":"price#r3"}},
     "booking":{"设备A":[{"start_h":0,"end_h":8}], ...}}

plan_*.json: SKILL.md §3 Step3 结构。试剂 unit_price_ref 指向 prices 的键
（支持 "price#r3" 或 "r3"）；steps 带 duration_h / depends / parallel_group。

输出:
    cost_sheet.csv  逐行明细 + 每版本小计 + 总计（line_cost = qty * unit_price）
    schedule.csv    拓扑排序后的 start_h/end_h/on_critical_path
    counts.json     供 reconcile.py 做「总计 = 明细之和」断言
排期总时长取关键路径长度（含依赖），不是各步时长简单相加。
依赖成环或引用未知单价时打印告警并以非零码退出。
"""
import csv
import json
import sys
from collections import defaultdict


def steps_action(plan, n):
    for s in plan.get('steps', []):
        if s.get('n') == n:
            return s.get('action', '')
    return ''


def price_of(contracts, ref):
    if ref is None:
        return None
    return contracts.get('prices', {}).get(str(ref).split('#')[-1])


def schedule(plan):
    steps = {s['n']: s for s in plan.get('steps', [])}
    start, end, order = {}, {}, []
    visiting, done = set(), set()
    errors = []

    def visit(n):
        if n in done:
            return
        if n in visiting:
            errors.append('cycle_at_step_%s' % n)
            return
        visiting.add(n)
        deps = steps[n].get('depends', []) or []
        s = 0.0
        for d in deps:
            if d not in steps:
                errors.append('unknown_dep_%s_in_%s' % (d, n))
                continue
            visit(d)
            s = max(s, end.get(d, 0.0))
        start[n] = s
        end[n] = s + float(steps[n].get('duration_h', 0) or 0)
        visiting.discard(n)
        done.add(n)
        order.append(n)

    for n in steps:
        visit(n)
    total = max(end.values()) if end else 0.0
    # 关键路径：从最晚结束步回溯，选结束时间等于当前步开始时间的依赖
    crit = set()
    if end:
        cur = max(end, key=lambda k: end[k])
        crit.add(cur)
        while True:
            deps = [d for d in (steps[cur].get('depends') or []) if d in end]
            if not deps:
                break
            nxt = max(deps, key=lambda d: end[d])
            if abs(end[nxt] - start[cur]) > 1e-9:
                break
            crit.add(nxt)
            cur = nxt
    return order, start, end, total, crit, errors


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    contracts = json.load(open(sys.argv[1], encoding='utf-8'))
    cur = contracts.get('currency', '')
    cost_rows, sched_rows, problems = [], [], []
    parts, grand = {}, 0.0
    for path in sys.argv[2:]:
        plan = json.load(open(path, encoding='utf-8'))
        ver = plan.get('version') or path
        sub = 0.0
        for st in plan.get('steps', []):
            for rg in st.get('reagents', []) or []:
                pr = price_of(contracts, rg.get('unit_price_ref'))
                qty = float(rg.get('amount', 0) or 0)
                if pr is None:
                    problems.append('%s step%s %s: no_unit_price' % (ver, st.get('n'), rg.get('name')))
                    cost_rows.append([ver, st.get('n'), rg.get('name'), qty,
                                      rg.get('unit', ''), '', '', '', 'MISSING_PRICE'])
                    continue
                up = float(pr['unit_price'])
                lc = round(qty * up, 6)
                sub += lc
                cost_rows.append([ver, st.get('n'), rg.get('name'), qty,
                                  pr.get('unit', rg.get('unit', '')), up,
                                  pr.get('source_ref', ''), lc, 'OK'])
        cost_rows.append([ver, '', 'SUBTOTAL', '', '', '', '', round(sub, 6), 'subtotal'])
        parts[ver] = round(sub, 6)
        grand += sub
        order, start, end, total, crit, errs = schedule(plan)
        problems += ['%s: %s' % (ver, e) for e in errs]
        for n in order:
            sched_rows.append([ver, n, steps_action(plan, n),
                               start[n], end[n], 'YES' if n in crit else 'NO'])
        sched_rows.append([ver, '', 'TOTAL_DURATION_H', '', total, 'critical_path'])
    cost_rows.append(['ALL', '', 'GRAND_TOTAL', '', '', '', '', round(grand, 6), 'total'])
    with open('cost_sheet.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['version', 'step', 'item', 'qty', 'unit', 'unit_price',
                    'source_ref', 'line_cost', 'status'])
        w.writerows(cost_rows)
    with open('schedule.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['version', 'step', 'action', 'start_h', 'end_h', 'on_critical_path'])
        w.writerows(sched_rows)
    json.dump({'currency': cur, 'total': round(grand, 6), 'parts': parts},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('cost_sheet.csv: grand_total=%s %s across %d versions; schedule.csv written'
          % (round(grand, 6), cur, len(parts)))
    for p in problems:
        print('WARN ' + p)
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()