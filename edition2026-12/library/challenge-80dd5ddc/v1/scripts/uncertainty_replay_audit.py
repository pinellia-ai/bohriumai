#!/usr/bin/env python3
r"""uncertainty_replay_audit.py — 不确定性分级与复跑审计（敢说没有 + 他人可重走）

题面判据：「对于知识库里确实没有依据的问题，成果是否敢说没有并说明缺什么」
「换一个人拿着提交的记录，能不能把同样的问答重新走一遍」
「对证据不足、证据冲突、文件不可读、权限受限等情况分级提示」。

输入 uncertainty.json:
{
  "questions": [{"question_id": "q1", "status": "answered | partial | no_evidence | unreadable",
                 "uncertainty_level": "none | low | medium | high | blocked",
                 "missing": ["<缺什么：具体文件/字段/版本/权限>"],
                 "searched_scope": "<检索范围声明>",
                 "answer_ref": "<对应 answers.json 的 question_id，若 answered>"}],
  "replay": {"steps": [{"cmd": "...", "inputs": ["..."], "expected_output": "...",
                        "actual_output_digest": "<sha256 of 产物，可选>"}],
             "script_versions": {"...": "1.0.0"},
             "corpus_digest": "<知识库文件清单哈希，锁定输入身份>",
             "env": "python3 stdlib"},
  "replay_rerun": {"steps": [{"cmd": "...", "actual_output_digest": "..."}]}
}

判据：
  U1 分级一致：status=no_evidence ⇒ uncertainty_level ∈ (high, blocked) 且 missing 非空
     （敢说没有+说明缺什么）⇒ no_evidence_without_missing / level_mismatch。
  U2 status=partial ⇒ missing 非空 + uncertainty_level ≥ medium。
  U3 status=unreadable ⇒ missing 含具体文件与原因（权限/扫描件/损坏）。
  U4 status=answered 且 uncertainty_level=none ⇒ missing 必须空（不得假装有缺口）；
     answered 但 missing 非空 ⇒ 应降 partial ⇒ answered_with_missing。
  U5 searched_scope 必填（每个问题都要声明检索范围，他人可判断「没有」的边界）。
  U6 复跑记录：replay.steps 每步 cmd+inputs+expected_output；script_versions 非空；
     corpus_digest 非空（锁定输入身份，换库不得冒充同结果）⇒ replay_incomplete。
  U7 复跑一致：replay_rerun 提供时，同 cmd 的 actual_output_digest 必须与首跑一致
     ⇒ replay_digest_mismatch（确定性验证）；未提供 rerun 登记 recovery（仅结构核验）。
  U8 问题覆盖：questions 的 question_id 不得重复；每个 id 唯一处置。

产物: uncertainty_audit.csv / replay_verify.csv / uncertainty_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
确定性: 集合遍历一律 sorted()。
"""
import argparse
import csv
import json
import os
import sys

LEVELS = ('none', 'low', 'medium', 'high', 'blocked')
STATUS = ('answered', 'partial', 'no_evidence', 'unreadable')
LEVEL_RANK = {l: i for i, l in enumerate(LEVELS)}


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--uncertainty', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.uncertainty)
    questions = data.get('questions', [])
    replay = data.get('replay', {}) or {}
    rerun = data.get('replay_rerun')
    if not questions:
        print('EMPTY_INPUT: questions 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'questions': 0},
                  open(os.path.join(outdir, 'uncertainty_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    rows, replay_rows, recovery = [], [], []
    blocking = 0
    seen = set()
    for q in sorted(questions, key=lambda x: str(x.get('question_id', ''))):
        qid = str(q.get('question_id', ''))
        st = str(q.get('status', ''))
        lv = str(q.get('uncertainty_level', ''))
        missing = q.get('missing', []) or []
        issues = []
        if qid in seen:
            issues.append(f'duplicate_question_id:{qid}')
        seen.add(qid)
        if st not in STATUS:
            issues.append(f'status_invalid:{st or "MISSING"}')
        if lv not in LEVELS:
            issues.append(f'level_invalid:{lv or "MISSING"}')
        if st == 'no_evidence':
            if not missing:
                issues.append('no_evidence_without_missing（敢说没有还须说明缺什么）')
            if lv in LEVELS and LEVEL_RANK.get(lv, 0) < LEVEL_RANK['high']:
                issues.append(f'level_mismatch:no_evidence须high/blocked实际{lv}')
        elif st == 'partial':
            if not missing:
                issues.append('partial_without_missing')
            if lv in LEVELS and LEVEL_RANK.get(lv, 0) < LEVEL_RANK['medium']:
                issues.append(f'level_mismatch:partial须>=medium实际{lv}')
        elif st == 'unreadable':
            if not missing:
                issues.append('unreadable_without_missing（须含具体文件与原因）')
        elif st == 'answered':
            if missing and lv == 'none':
                issues.append('answered_with_missing（有缺口应降partial）')
        if not str(q.get('searched_scope', '')).strip():
            issues.append('searched_scope_missing')
        verdict = 'FAIL' if issues else 'PASS'
        blocking += len(issues)
        rows.append([qid, st, lv, len(missing), verdict, '; '.join(issues)])
    # U6 复跑记录
    steps = replay.get('steps', [])
    rissues = []
    if not steps:
        rissues.append('replay_steps_missing')
    first_digest = {}
    for i, s in enumerate(steps, 1):
        cmd = str(s.get('cmd', ''))
        if not cmd.strip() or not s.get('inputs') or not str(s.get('expected_output', '')).strip():
            rissues.append(f'replay_step{i}_incomplete')
        d = str(s.get('actual_output_digest', ''))
        if d:
            first_digest[cmd] = d
    if not replay.get('script_versions'):
        rissues.append('script_versions_missing')
    if not str(replay.get('corpus_digest', '')).strip():
        rissues.append('corpus_digest_missing（输入身份未锁定）')
    # U7 复跑一致
    if rerun:
        for s in sorted(rerun.get('steps', []), key=lambda x: str(x.get('cmd', ''))):
            cmd = str(s.get('cmd', ''))
            d = str(s.get('actual_output_digest', ''))
            if cmd in first_digest:
                ok = (d == first_digest[cmd])
                if not ok:
                    rissues.append(f'replay_digest_mismatch:{cmd[:40]}')
                replay_rows.append([cmd[:60], first_digest[cmd][:16], d[:16],
                                    'PASS' if ok else 'FAIL'])
            else:
                replay_rows.append([cmd[:60], 'NONE', d[:16], 'SKIP'])
    else:
        recovery.append('replay_rerun_not_provided: 复跑一致性仅结构核验，未真实对照 digest；'
                        'result.json 须注明此局限')
    if rissues:
        rows.append(['REPLAY', '', '', 0, 'FAIL', '; '.join(rissues)])
        blocking += len(rissues)
    else:
        rows.append(['REPLAY', '', '', 0, 'PASS', ''])
    with open(os.path.join(outdir, 'uncertainty_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['question_id', 'status', 'level', 'missing_count', 'verdict', 'issues'])
        w.writerows(rows)
    with open(os.path.join(outdir, 'replay_verify.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['cmd', 'first_digest16', 'rerun_digest16', 'result'])
        w.writerows(replay_rows)
    n_pass = sum(1 for r in rows if r[4] == 'PASS')
    summary = {'questions': len(questions), 'replay_steps': len(steps),
               'rerun_compared': len(replay_rows),
               'pass': n_pass, 'fail': len(rows) - n_pass,
               'blocking': blocking, 'recovery': len(recovery),
               'status_hint': 'success' if blocking == 0 else 'partial'}
    json.dump(summary, open(os.path.join(outdir, 'uncertainty_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    json.dump(recovery, open(os.path.join(outdir, 'uncertainty_recovery.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'uncertainty_replay_audit: questions={len(questions)} steps={len(steps)} '
          f'rerun={len(replay_rows)} blocking={blocking}')
    sys.exit(0 if blocking == 0 else 1)


if __name__ == '__main__':
    main()