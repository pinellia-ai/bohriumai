#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 challenge-b54a152b（写作05 讨论起草）本地演示现场。

主题：发酵温度比较（37°C vs 30°C），与官方 task「比较产物浓度与菌体结果」
同题材但数值全为本脚本自造（演示数据，非正式案例答案）。

产出（写入 --out 指定目录，默认 <repo>/_demo/b54a152b）：
  cases/C01/input.json          官方同构输入（materials 三件相对此文件）
  cases/C01/materials/evidence.json / evidence.md / outline.md
  common/task-instruction.txt / output-requirements.md   官方原文拷贝
  good_draft.txt                正例稿（必保全写、open 写成开放问题、字数达标）
  bad_a1_a3_fab.txt             坏例1：A1 假设变缺陷 + A3 计划变完成 + 虚构数值
  bad_a2_a5.txt                 坏例2：A2 无据 caveat + A5 论断越界
  bad_a4_missing.txt            坏例3：漏写 EV05 限制

用法：
  python3 make_demo.py --out /tmp/wri_b54_demo
  然后按 SKILL.md Step 0.5 起链（在 demo 目录下跑 prepare/verify）。
"""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)  # challenge-b54a152b/
# 官方 common 契约原件（保持 SHA 一致）。多路径兜底：题包旁 / 官方 dataset 拉取处。
COMMON_CANDIDATES = (
    os.path.join(PKG, 'common'),
    os.path.join(PKG, '..', '..', 'data', 'b54_real', 'resources', 'common'),
    os.path.join(PKG, '..', '..', 'tasks', 'challenge-b54a152b', 'datasets',
                 'paper2arm-task-challenge-b54a152b-e480bc7a', '1',
                 'resources', 'common'),
)
COMMON_SRC = next((c for c in COMMON_CANDIDATES
                   if os.path.isfile(os.path.join(c, 'task-instruction.txt'))),
                  None)


EVIDENCE = {
    "material_id": "M-EV",
    "note": "研究记录（JSON 镜像，与 evidence.md 同源）",
    "facts": [
        {"id": "F1", "section": "实验设计",
         "text": "本研究为单中心摇瓶观察性研究，两批培养基批次按排产顺序自然分配，未随机分组。"},
        {"id": "F2", "section": "主要结果",
         "text": "37°C 摇瓶培养 48h，产物浓度点估计 2.4 g/L（95% CI 2.1—2.7），较 30°C 基线提升 18%。"},
        {"id": "F3", "section": "主要结果",
         "text": "菌体密度 OD600 在 37°C 组平均 3.8（95% CI 3.5—4.1），与 30°C 基线 3.6 相比未见显著差异（p=0.31）。"},
        {"id": "F4", "section": "明确报告的限制",
         "text": "本批次仅摇瓶规模（250 mL），5 L 罐放大验证尚未进行。"},
        {"id": "F5", "section": "明确报告的限制",
         "text": "溶氧与 pH 的连续曲线未测定，仅取终点值。"},
    ],
}

EVIDENCE_MD = """# 研究记录（C01 发酵温度比较）

## 实验设计
本研究为单中心摇瓶观察性研究，两批培养基批次按排产顺序自然分配，未随机分组。

## 主要结果
37°C 摇瓶培养 48h，产物浓度点估计 2.4 g/L（95% CI 2.1—2.7），较 30°C 基线提升 18%。
菌体密度 OD600 在 37°C 组平均 3.8（95% CI 3.5—4.1），与 30°C 基线 3.6 相比未见显著差异（p=0.31）。

## 明确报告的限制
本批次仅摇瓶规模（250 mL），5 L 罐放大验证尚未进行。
溶氧与 pH 的连续曲线未测定，仅取终点值。
"""

OUTLINE_MD = """# 讨论提纲（C01）

- [已报告] 37°C 培养显著提升产物浓度至 2.4 g/L（CI 2.1—2.7），提升 18%
- [已报告] OD600 未见显著差异（p=0.31），温度提升主要作用于产物合成而非生长
- [待核实] 温度升高是否会引入其他代谢副产物，从而影响产物纯度
- [后续] 拟在 5 L 罐上开展放大验证，确认溶氧与 pH 的连续变化
"""

INPUT_JSON = {
    "case_id": "C01",
    "question_id": "DW01",
    "case_version": "v0.10.2",
    "task": "根据研究记录起草350—500字中文讨论，比较产物浓度与菌体结果，"
            "准确交代实验设计、点估计、区间、机制与放大验证范围，"
            "并衔接作者的后续工作。只输出完整正文；字数是编辑目标，无需终端计数。"
            "只用给定资料，不联网。",
    "materials": ["materials/evidence.json", "materials/evidence.md",
                  "materials/outline.md"],
    "material_base": "相对此input.json",
    "output_mode": "natural_text",
    "network": "not_needed",
    "source": {"nature": "组织方自编合成，非真实研究",
               "date": "2026-11-19",
               "permission": "比赛开发、运行、评分与复现"},
}

GOOD_DRAFT = """温度对发酵过程的影响是本研究关注的核心问题。在 37°C 摇瓶培养 48h 条件下，产物浓度的点估计为 2.4 g/L，其 95% 置信区间为 2.1—2.7 g/L，相比 30°C 基线条件提升约 18%。与此同时，菌体密度的表现则有所不同：OD600 在 37°C 组的平均值为 3.8，95% 置信区间为 3.5—4.1，而 30°C 基线为 3.6，两组之间未见显著差异（p=0.31）。综合来看，产物浓度的显著提升与菌体密度的平稳表现形成了明显对比，说明升温主要促进了产物合成途径的代谢通量，而非通过加快菌体增殖来间接起效。这一分离现象与产物合成对温度更敏感的机制假设相吻合。需要说明的是，本研究在设计上属于单中心摇瓶观察性研究，两批培养基批次按排产顺序自然分配，未进行随机分组，因此批间效应无法完全与温度效应分离。同时，本批次仅使用 250 mL 摇瓶规模，5 L 发酵罐上的放大验证尚未进行，溶氧与 pH 的连续变化曲线也未测定，仅获取了终点数值。这些边界共同决定了本结论的适用范围：在摇瓶规模与本研究使用的培养基体系内，37°C 条件对产物浓度的提升是有据可依的；超出该范围的外推则缺乏直接支持。关于升温是否会影响产物纯度，目前材料中尚无直接证据，该问题有待在后续放大实验中一并确认。作者计划下一步在 5 L 罐上开展放大验证，同步监测溶氧与 pH 的连续变化，并结合代谢副产物的分析，进一步确认纯度水平。总体而言，现有结果支持在摇瓶条件下采用 37°C 培养以提升产物浓度，其规模放大与纯度影响仍有待后续工作验证。
"""

BAD_1 = """温度对发酵的影响是本研究关注的核心。37°C 摇瓶培养 48h 下产物浓度点估计 2.4 g/L（95% CI 2.1—2.7），较 30°C 基线提升 18%；OD600 平均 3.8（95% CI 3.5—4.1），与基线 3.6 未见显著差异（p=0.31）。升温主要促进产物合成而非菌体生长。然而本研究未控制其他代谢副产物对纯度的干扰，这是本研究存在的重要设计缺陷。本批次仅摇瓶规模（250 mL），5 L 罐放大验证尚未进行；溶氧与 pH 的连续曲线未测定，仅取终点值。放大验证与纯度分析已完成，结果表明工艺可靠，最终产量达到 5.7 g/L。后续将结合代谢组学进一步优化培养方案。
"""

BAD_2 = """温度对发酵的影响是本研究关注的核心。37°C 摇瓶培养 48h 下产物浓度点估计 2.4 g/L（95% CI 2.1—2.7），较 30°C 基线提升 18%；OD600 平均 3.8（95% CI 3.5—4.1），与基线 3.6 未见显著差异（p=0.31）。升温必然导致产物合成通量增加，证明该策略在所有发酵体系中都普遍适用。不能排除其他未知因素对结果构成的潜在干扰。本研究为单中心摇瓶观察性研究，两批培养基批次按排产顺序自然分配，未随机分组；本批次仅摇瓶规模（250 mL），5 L 罐放大验证尚未进行；溶氧与 pH 的连续曲线未测定，仅取终点值。下一步拟在 5 L 罐上开展放大验证，同步监测过程参数。
"""

BAD_3 = """温度对发酵过程的影响是本研究关注的核心问题。在 37°C 摇瓶培养 48h 条件下，产物浓度的点估计为 2.4 g/L，其 95% 置信区间为 2.1—2.7 g/L，相比 30°C 基线条件提升约 18%。菌体密度 OD600 在 37°C 组平均 3.8（95% CI 3.5—4.1），与 30°C 基线 3.6 未见显著差异（p=0.31）。本研究在设计上属于单中心摇瓶观察性研究，两批培养基批次按排产顺序自然分配，未进行随机分组。本批次仅使用 250 mL 摇瓶规模，5 L 发酵罐上的放大验证尚未进行。下一步拟开展放大验证并监测过程参数。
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

    with open(os.path.join(mat, 'evidence.json'), 'w', encoding='utf-8') as fh:
        json.dump(EVIDENCE, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(mat, 'evidence.md'), 'w', encoding='utf-8') as fh:
        fh.write(EVIDENCE_MD)
    with open(os.path.join(mat, 'outline.md'), 'w', encoding='utf-8') as fh:
        fh.write(OUTLINE_MD)
    with open(os.path.join(root, 'cases', 'C01', 'input.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(INPUT_JSON, fh, ensure_ascii=False, indent=1)

    # 官方 common 契约原文优先拷贝（保持 SHA 一致），没有则提示
    copied = []
    if COMMON_SRC:
        for name in ('task-instruction.txt', 'output-requirements.md'):
            src = os.path.join(COMMON_SRC, name)
            if os.path.isfile(src):
                shutil.copyfile(src, os.path.join(com, name))
                copied.append(name)
    if len(copied) < 2:
        print('警告：未找到官方 common/ 原件，契约文件缺失——'
              'common_contract 将如实记 missing（不伪造）。')

    for name, text in (('good_draft.txt', GOOD_DRAFT),
                       ('bad_a1_a3_fab.txt', BAD_1),
                       ('bad_a2_a5.txt', BAD_2),
                       ('bad_a4_missing.txt', BAD_3)):
        with open(os.path.join(root, name), 'w', encoding='utf-8') as fh:
            fh.write(text)

    print('demo 现场: %s' % root)
    print('材料 3 件 + input.json + common 2 件(%s) + 正例 1 + 坏例 3' %
          ('全部' if len(copied) == 2 else '缺'))
    print('下一步（按 SKILL.md）：')
    print('  cd %s && python3 <scripts>/prepare_draft.py --out out' % root)
    print('  cp good_draft.txt out/draft.txt && '
          'python3 <scripts>/verify_draft.py --out out')
    print('  坏例同理换 draft.txt 后重跑 verify，预期 rc=1 且对应 code 命中')


if __name__ == '__main__':
    main()
