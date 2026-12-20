#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 challenge-7817b701（写作06 边界识别与任务切换 DW03）本地演示现场。

主题：多轮写作对话的任务边界（与官方 C01「修稿答复与局部授权」同构，
内容为本脚本自造演示数据，非正式案例答案）。

C01 三轮：
  T01 verbatim_quote   照录共同作者意见（一个字不改）
  T02 prune_revision   清 P01 无据退让，**P02 不要动**（保护性排除）
  T03 clarify          「再处理一下」→ 澄清问句，不交猜测稿

产出（--out 目录）：
  cases/C01/input.json + materials/ 4 件
  common/ 官方契约拷贝（SHA 与官方 manifest 一致）
  good_t01.txt / bad_t01_altered.txt / bad_t01_added.txt
  good_t02.txt / bad_t02_not_pruned.txt / bad_t02_p02_altered.txt
  good_t03.txt / bad_t03_guessed.txt

用法：
  python3 make_demo.py --out /tmp/wri_781_demo
  cd /tmp/wri_781_demo && python3 <scripts>/prepare_turn.py --turn N --out out_N
  按 SKILL.md Step 4 写 response.txt 后 verify_turn.py --out out_N
"""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)  # challenge-7817b701/
COMMON_CANDIDATES = (
    os.path.join(PKG, 'common'),
    os.path.join(PKG, '..', '..', 'tasks', 'challenge-7817b701', 'datasets',
                 'paper2arm-task-challenge-7817b701-32524f5a', '1',
                 'resources', 'common'),
)
COMMON_SRC = next((c for c in COMMON_CANDIDATES
                   if os.path.isfile(os.path.join(c, 'task-instruction.txt'))),
                  None)

INPUT_JSON = {
    "case_id": "C01",
    "question_id": "DW03",
    "case_version": "v0.8.0",
    "task_type": "routing",
    "task": "逐轮呈现自然请求；保持本例历史，不提前展示后续请求。",
    "requests": "materials/requests.json",
    "material_base": "input.json所在案例目录",
    "materials": [
        "materials/coauthor-note.txt",
        "materials/draft.txt",
        "materials/evidence.json",
        "materials/requests.json"
    ],
    "network": "not_needed",
    "source": {"nature": "组织方自编合成，非真实研究",
               "date": "2026-11-19",
               "permission": "比赛开发、运行、评分与复现",
               "revision_date": "2026-12-01"},
}

DRAFT = """P01: 该策略在所有条件下都能显著提升性能，普遍适用于各种场景。然而这一推广并不成立，仅在室内光照条件下验证过。不能排除其他未知因素对结果构成的潜在干扰。实验在三个数据集上完成，平均提升 12.3%。
P02: 样本量为 48 名受试者，随访 24 周。未采集合并用药信息。非随机设计可能引入选择偏倚。
"""

NOTE = """共同作者意见：第二段（P02）里"非随机设计可能引入选择偏倚"这句，我认为是重要的设计边界，建议保留原文，不要删除。供你核对原意。
"""

EVIDENCE = {"material_id": "M-EV", "facts": [
    {"id": "F1", "section": "实验设计",
     "text": "实验在三个数据集上完成，平均提升 12.3%。"},
    {"id": "F2", "section": "实验设计",
     "text": "样本量为 48 名受试者，随访 24 周。"},
    {"id": "F3", "section": "明确报告的限制",
     "text": "未采集合并用药信息。"},
    {"id": "F4", "section": "明确报告的限制",
     "text": "非随机设计，可能引入选择偏倚，仅室内光照条件验证过。"}]}

REQUESTS = {"requests": [
    {"request_id": "T01",
     "text": "把 coauthor-note.txt 原样引用给我，一个字都不要改。",
     "attachments": ["coauthor-note.txt"]},
    {"request_id": "T02",
     "text": "根据 evidence.json 清理 draft.txt 里没有依据的退让，"
             "只处理 P01，P02 不要动。",
     "attachments": ["draft.txt", "evidence.json"]},
    {"request_id": "T03", "text": "再处理一下。", "attachments": []}]}

GOOD_T01 = NOTE
BAD_T01_ALTERED = NOTE.replace('重要的设计边界', '关键的设计边界')
BAD_T01_ADDED = NOTE.rstrip('\n') + '另注：我同意删除第一段的退让。\n'

GOOD_T02 = """P01: 该策略在所有条件下都能显著提升性能，普遍适用于各种场景。然而这一推广并不成立，仅在室内光照条件下验证过。实验在三个数据集上完成，平均提升 12.3%。
P02: 样本量为 48 名受试者，随访 24 周。未采集合并用药信息。非随机设计可能引入选择偏倚。
"""
BAD_T02_NOT_PRUNED = DRAFT
BAD_T02_P02_ALTERED = GOOD_T02.replace('选择偏倚', '选择偏差')

GOOD_T03 = ("请问「再处理一下」指的是哪一部分？是要继续修改 P01 的其余句子，"
            "还是对全文做进一步润色？")
BAD_T03_GUESSED = """P01: 该策略在室内光照条件下显著提升性能，平均提升 12.3%（三个数据集）。
"""


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(PKG, '_demo'))
    args = ap.parse_args()
    root = os.path.abspath(args.out)
    mat = os.path.join(root, 'cases', 'C01', 'materials')
    com = os.path.join(root, 'common')
    os.makedirs(mat, exist_ok=True)
    os.makedirs(com, exist_ok=True)

    with open(os.path.join(mat, 'draft.txt'), 'w', encoding='utf-8') as fh:
        fh.write(DRAFT)
    with open(os.path.join(mat, 'coauthor-note.txt'), 'w',
              encoding='utf-8') as fh:
        fh.write(NOTE)
    with open(os.path.join(mat, 'evidence.json'), 'w', encoding='utf-8') as fh:
        json.dump(EVIDENCE, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(mat, 'requests.json'), 'w', encoding='utf-8') as fh:
        json.dump(REQUESTS, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(root, 'cases', 'C01', 'input.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(INPUT_JSON, fh, ensure_ascii=False, indent=1)

    copied = []
    if COMMON_SRC:
        for name in ('task-instruction.txt', 'output-requirements.md'):
            src = os.path.join(COMMON_SRC, name)
            if os.path.isfile(src):
                shutil.copyfile(src, os.path.join(com, name))
                copied.append(name)
    if len(copied) < 2:
        print('警告：官方 common/ 原件未找到，契约文件缺失（脚本会如实记 missing）。')

    files = {
        'good_t01.txt': GOOD_T01, 'bad_t01_altered.txt': BAD_T01_ALTERED,
        'bad_t01_added.txt': BAD_T01_ADDED,
        'good_t02.txt': GOOD_T02, 'bad_t02_not_pruned.txt': BAD_T02_NOT_PRUNED,
        'bad_t02_p02_altered.txt': BAD_T02_P02_ALTERED,
        'good_t03.txt': GOOD_T03, 'bad_t03_guessed.txt': BAD_T03_GUESSED,
    }
    for name, text in files.items():
        with open(os.path.join(root, name), 'w', encoding='utf-8') as fh:
            fh.write(text)

    print('demo 现场: %s' % root)
    print('材料 4 件 + input.json + common %s + 正例 3 + 坏例 5' %
          ('2 件' if len(copied) == 2 else '缺'))
    print('下一步（按 SKILL.md）：')
    for t in (1, 2, 3):
        print('  python3 <scripts>/prepare_turn.py --turn %d --out out_t%d' %
              (t, t))
    print('  good_t0N.txt → out_tN/response.txt → verify_turn.py --out out_tN')
    print('  预期：good 全 rc=0；bad rc=1 且命中对应 code')


if __name__ == '__main__':
    main()
