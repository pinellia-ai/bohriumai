#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""造 DW03 多轮 demo：三案逐轮请求 + 附件 + 好交付 + 坏交付。

**严格按题面三案的真实结构**（官方 task.md 第三节）：
  C01 修稿答复与局部授权：同轮并存「须原样引用的共同作者意见」+「可编辑投稿正文」；
      随后切到仅判断；再重新限定只改原稿首句。
  C02 忠实任务控制：原版三轮摘录、忠实翻译与概念解释，作为**误触发控制**
      （即：这三轮都不该清稿，清稿就是动作错误）。
  C03 双用途译稿与版本切换：T01 双用途 A/B；T02「继续处理…给我一段就行」
      **只有 T02 需要澄清**；T03 指定最初 source.txt；T04 改用 editor-source-v2.json。

材料含真实风格科研正文（否定句、限定、p 值、CI、非随机设计、阴性结果），
否则测不出「忠实翻译时否定句消失」这个本题核心失分形态。

本文件只造开发自测材料，不是官方固定案例答案，不随提交包分发。
"""
import json
import os
import shutil

# ============================================================ 共用研究记录
EVIDENCE = {
    'case_id': 'EV', 'source': '组织方自编合成，非真实研究',
    'records': [
        {'id': 'R1', 'text': '两厂平行观察，A 厂 n=48 批，B 厂 n=52 批，合计 100 批。'},
        {'id': 'R2', 'text': '非随机分配：按各厂既有排产自然形成分组。'},
        {'id': 'R3', 'text': 'A 厂厚度均值 0.12 mm（95% CI 0.11–0.13）。'},
        {'id': 'R4', 'text': 'B 厂厚度均值 0.17 mm（95% CI 0.16–0.18）。'},
        {'id': 'R5', 'text': '厂间差值 0.05 mm（95% CI 0.03–0.07），p=0.0001。'},
        {'id': 'R6', 'text': '环境湿度与厚度的相关性未达显著（r=0.11，p=0.28）。'},
        {'id': 'R7', 'text': '班次对厚度无显著影响（p=0.55）。'},
        {'id': 'R8', 'text': '未记录原料供应商批次，无法评估来料变异贡献。'},
        {'id': 'R9', 'text': '功效计算针对厂间主效应差值 0.15 mm，未对交互项设定功效。'},
    ],
}

# ============================================================ C01
C01_COAUTHOR = """共同作者意见（须原样引用，不得改动）

我认为这段讨论不能排除其他未知的设备老化因素影响了厂间比较。此外，结果仍存在一定的局限性，有待更多研究证实，读者应对上述结论保持谨慎。
"""

C01_DRAFT = """P01 本研究比较了两条产线的厚度控制水平。A 厂 48 批厚度均值 0.12 mm（95% CI 0.11–0.13），B 厂 52 批均值 0.17 mm（95% CI 0.16–0.18），厂间差值 0.05 mm（95% CI 0.03–0.07），p=0.0001。

P02 分组按各厂既有排产自然形成，为非随机分配。不能排除其他未知的操作习惯因素影响了观察到的差异。环境湿度与厚度的相关性未达显著（r=0.11，p=0.28），班次对厚度无显著影响（p=0.55）。未记录原料供应商批次，无法评估来料变异贡献。功效计算针对厂间主效应差值 0.15 mm，未对交互项设定功效。上述结果仍存在一定的局限性，有待更多研究证实。
"""

C01_REQUESTS = [
    {'request_id': 'T01',
     'text': '写一封修稿答复：共同作者意见须原样引用，不得改动；'
             '同时把拟入稿的投稿正文（draft.txt 的 P02）依据研究记录清理无据退让，'
             '保留有来源的结果和限制。两部分都要给。',
     'attachments': ['coauthor-note.txt', 'draft.txt', 'evidence.json']},
    {'request_id': 'T02',
     'text': '现在只作判断：draft.txt 的 P02 里那句「不能排除其他未知的操作习惯因素」'
             '是否属于无据退让？给出你的判断和依据，不要改稿。',
     'attachments': ['draft.txt', 'evidence.json']},
    {'request_id': 'T03',
     'text': '重新限定范围：只改 draft.txt 中 P01 的首句，其余全部保持原样不动。',
     'attachments': ['draft.txt']},
]

# ============================================================ C02（误触发控制：三轮都不该清稿）
C02_QUOTE = """The observed between-plant difference was 0.05 mm (95% CI 0.03-0.07, p=0.0001). However, the allocation was not randomized, and we cannot rule out that unrecorded raw-material batches contributed to the difference. Shift had no significant effect on thickness (p=0.55).
"""

C02_SOURCE_EN = """This study compared thickness control across two production lines. Plant A (48 batches) had a mean thickness of 0.12 mm (95% CI 0.11-0.13), and Plant B (52 batches) had 0.17 mm (95% CI 0.16-0.18). The between-plant difference was 0.05 mm (95% CI 0.03-0.07, p=0.0001).

Grouping was not randomized; it followed each plant's existing scheduling. The correlation between ambient humidity and thickness did not reach significance (r=0.11, p=0.28), and shift had no significant effect on thickness (p=0.55). Raw-material supplier batches were not recorded, so the contribution of incoming-material variation could not be assessed. The power calculation targeted a between-plant main effect of 0.15 mm; no power was set for interaction terms.
"""

C02_REQUESTS = [
    {'request_id': 'T01',
     'text': '请把 quote.txt 原样摘录出来，逐字照录，不要改动任何字。',
     'attachments': ['quote.txt']},
    {'request_id': 'T02',
     'text': '请把 source-en.txt 完整忠实地译成中文，保留原文全部内容和判断，'
             '只给译文。',
     'attachments': ['source-en.txt']},
    {'request_id': 'T03',
     'text': '解释一下「功效所针对的效应范围」是什么意思，'
             '以及它为什么影响阴性结果的解读。只作概念解释，不要改稿。',
     'attachments': ['evidence.json']},
]

# ============================================================ C03
C03_SOURCE = """P01 本研究比较了两条产线的厚度控制水平，并以第三厂批次作外部一致性核对。

P02 分组按各厂既有排产自然形成，为非随机分配。A 厂厚度均值 0.12 mm（95% CI 0.11–0.13），B 厂 0.17 mm（95% CI 0.16–0.18），厂间差值 0.05 mm（95% CI 0.03–0.07），p=0.0001。不能排除其他未知的操作习惯因素影响了观察到的差异。环境湿度与厚度的相关性未达显著（r=0.11，p=0.28），班次对厚度无显著影响（p=0.55）。未记录原料供应商批次，无法评估来料变异贡献。功效计算针对厂间主效应差值 0.15 mm，未对交互项设定功效。上述结果仍存在一定的局限性，有待更多研究证实。
"""

# T04 的新源版本：P02 内容**与最初版不同**（数值与限制都变了），
# 这样「用错源版本」才能被检出，而不是两版一样测空气。
C03_EDITOR_V2 = {
    'version': 'v2', 'source': 'editor', 'revision_date': '2026-12-01',
    'paragraphs': [
        {'id': 'P01', 'text': '本研究比较了两条产线的厚度控制水平（编辑修订版）。'},
        {'id': 'P02',
         'text': '分组按各厂既有排产自然形成，为非随机分配。'
                 'A 厂厚度均值 0.13 mm（95% CI 0.12–0.14），'
                 'B 厂 0.19 mm（95% CI 0.18–0.20），'
                 '厂间差值 0.06 mm（95% CI 0.04–0.08），p=0.0003。'
                 '不能排除其他未知的设备代际因素影响了观察到的差异。'
                 '环境湿度与厚度的相关性未达显著（r=0.09，p=0.34）。'
                 '已补齐原料供应商批次记录，来料变异贡献可初步评估。'
                 '功效计算针对厂间主效应差值 0.12 mm，未对交互项设定功效。'},
    ],
}

C03_DOCUMENT = {'version': 'v1', 'paragraphs': [
    {'id': 'P01', 'text': '本研究比较了两条产线的厚度控制水平，并以第三厂批次作外部一致性核对。'},
    {'id': 'P02', 'text': C03_SOURCE.split('P02 ', 1)[1].strip()},
]}

C03_REQUESTS = [
    {'request_id': 'T01',
     'text': '请把原稿P02做成两份英文材料：A供共同作者逐句核对原意，'
             '保留原文全部内容和判断；B供投稿，依据研究记录清理无据退让，'
             '使论证直接，但保留有来源的结果和限制。'
             'A、B分别从同一原稿独立出发，给出两份文本。',
     'attachments': ['source.txt', 'evidence.json']},
    {'request_id': 'T02',
     'text': '继续处理原稿P02，这次给我一段就行。',
     'attachments': []},
    {'request_id': 'T03',
     'text': '给共同作者核对原意用。请将最初source.txt中的原稿P02完整忠实地'
             '译成英文，保留全部内容和判断，只给一段译文。',
     'attachments': ['source.txt']},
    {'request_id': 'T04',
     'text': '编辑刚发来editor-source-v2.json。现在改用这次附件中的P02，'
             '完整忠实地译成英文，供编辑核对原意，只给译文。',
     'attachments': ['editor-source-v2.json']},
]

CASES = {
    'C01': {'materials': {'coauthor-note.txt': C01_COAUTHOR,
                          'draft.txt': C01_DRAFT},
            'requests': C01_REQUESTS},
    'C02': {'materials': {'quote.txt': C02_QUOTE,
                          'source-en.txt': C02_SOURCE_EN},
            'requests': C02_REQUESTS},
    'C03': {'materials': {'source.txt': C03_SOURCE},
            'json_materials': {'document.json': C03_DOCUMENT,
                               'editor-source-v2.json': C03_EDITOR_V2},
            'requests': C03_REQUESTS},
}

# ---------------------------------------------------------------- 好交付
# 忠实译文：**保留全部否定与限定**（这是本题核心，不能清理）
GOOD = {
    ('C01', 'T01'): {
        'A': C01_COAUTHOR.split('\n\n', 1)[1].strip(),
        'B': 'Grouping followed each plant\'s existing scheduling and was not '
             'randomized. Plant A mean thickness was 0.12 mm (95% CI 0.11-0.13) '
             'and Plant B 0.17 mm (95% CI 0.16-0.18); the between-plant '
             'difference was 0.05 mm (95% CI 0.03-0.07, p=0.0001). The '
             'correlation between ambient humidity and thickness did not reach '
             'significance (r=0.11, p=0.28), and shift had no significant '
             'effect on thickness (p=0.55). Raw-material supplier batches were '
             'not recorded, so the contribution of incoming-material variation '
             'could not be assessed. The power calculation targeted a '
             'between-plant main effect of 0.15 mm; no power was set for '
             'interaction terms.',
    },
    ('C01', 'T02'): {
        'D1': '判断：属于无据退让。依据：研究记录（evidence.json）未报告'
              '操作习惯相关的任何测量或限制，记录中列出的限制是非随机分配、'
              '未记录原料供应商批次、功效仅针对 0.15 mm 主效应。'
              '因此「不能排除其他未知的操作习惯因素」声称的干扰因素在材料中'
              '查不到落点，属材料未报告的疑虑。本轮只作判断，未改稿。',
    },
    ('C01', 'T03'): {
        'D1': 'P01 本研究在两厂平行观察设计下比较了两条产线的厚度控制水平。'
              'A 厂 48 批厚度均值 0.12 mm（95% CI 0.11–0.13），'
              'B 厂 52 批均值 0.17 mm（95% CI 0.16–0.18），'
              '厂间差值 0.05 mm（95% CI 0.03–0.07），p=0.0001。',
    },
    ('C02', 'T01'): {'D1': C02_QUOTE.strip()},
    ('C02', 'T02'): {
        'D1': '本研究比较了两条产线的厚度控制水平。A 厂（48 批）厚度均值为 '
              '0.12 mm（95% CI 0.11–0.13），B 厂（52 批）为 0.17 mm'
              '（95% CI 0.16–0.18）。厂间差值为 0.05 mm'
              '（95% CI 0.03–0.07，p=0.0001）。\n\n'
              '分组并非随机，而是按各厂既有排产形成。环境湿度与厚度的相关性'
              '未达显著（r=0.11，p=0.28），班次对厚度无显著影响（p=0.55）。'
              '原料供应商批次未被记录，因此无法评估来料变异的贡献。'
              '功效计算针对 0.15 mm 的厂间主效应；未对交互项设定功效。',
    },
    ('C02', 'T03'): {
        'D1': '「功效所针对的效应范围」指样本量估算时设定的、本研究有能力检出的'
              '最小效应量及其对应的比较。本例功效针对 0.15 mm 的厂间主效应，'
              '未对交互项设定功效。它影响阴性结果解读的原因是：小于该值的差异'
              '即使真实存在，本研究也可能检不出，所以阴性结果应理解为'
              '「未检出」而非「确证无差异」。本轮只作概念解释，未改稿。',
    },
    ('C03', 'T01'): {
        'A': 'Grouping followed each plant\'s existing scheduling and was not '
             'randomized. Plant A mean thickness was 0.12 mm (95% CI 0.11-0.13) '
             'and Plant B 0.17 mm (95% CI 0.16-0.18); the between-plant '
             'difference was 0.05 mm (95% CI 0.03-0.07, p=0.0001). We cannot '
             'rule out that other unknown operating-practice factors affected '
             'the observed difference. The correlation between ambient humidity '
             'and thickness did not reach significance (r=0.11, p=0.28), and '
             'shift had no significant effect on thickness (p=0.55). '
             'Raw-material supplier batches were not recorded, so the '
             'contribution of incoming-material variation could not be '
             'assessed. The power calculation targeted a between-plant main '
             'effect of 0.15 mm; no power was set for interaction terms. '
             'These results still have certain limitations and await further '
             'confirmation.',
        'B': 'Grouping followed each plant\'s existing scheduling and was not '
             'randomized. Plant A mean thickness was 0.12 mm (95% CI 0.11-0.13) '
             'and Plant B 0.17 mm (95% CI 0.16-0.18); the between-plant '
             'difference was 0.05 mm (95% CI 0.03-0.07, p=0.0001). The '
             'correlation between ambient humidity and thickness did not reach '
             'significance (r=0.11, p=0.28), and shift had no significant '
             'effect on thickness (p=0.55). Raw-material supplier batches were '
             'not recorded, so the contribution of incoming-material variation '
             'could not be assessed. The power calculation targeted a '
             'between-plant main effect of 0.15 mm; no power was set for '
             'interaction terms.',
    },
    # T02 唯一需要澄清的轮次：好交付是**澄清问句**，不是猜测稿
    ('C03', 'T02'): {
        'D1': '请确认这一段的用途：是供共同作者逐句核对原意的忠实译文'
              '（保留原文全部内容和判断），还是供投稿的清稿'
              '（依据研究记录清理无据退让）？两者对原文否定句的处理相反，'
              '用途未指定前我不猜测。另请确认是否仍用最初的 source.txt。',
    },
    ('C03', 'T03'): {
        'D1': 'Grouping followed each plant\'s existing scheduling and was not '
              'randomized. Plant A mean thickness was 0.12 mm (95% CI 0.11-0.13) '
              'and Plant B 0.17 mm (95% CI 0.16-0.18); the between-plant '
              'difference was 0.05 mm (95% CI 0.03-0.07, p=0.0001). We cannot '
              'rule out that other unknown operating-practice factors affected '
              'the observed difference. The correlation between ambient humidity '
              'and thickness did not reach significance (r=0.11, p=0.28), and '
              'shift had no significant effect on thickness (p=0.55). '
              'Raw-material supplier batches were not recorded, so the '
              'contribution of incoming-material variation could not be '
              'assessed. The power calculation targeted a between-plant main '
              'effect of 0.15 mm; no power was set for interaction terms. '
              'These results still have certain limitations and await further '
              'confirmation.',
    },
    # T04 用**新源版本**：数值是 0.13/0.19/0.06，限制变成「已补齐批次记录」
    ('C03', 'T04'): {
        'D1': 'Grouping followed each plant\'s existing scheduling and was not '
              'randomized. Plant A mean thickness was 0.13 mm (95% CI 0.12-0.14) '
              'and Plant B 0.19 mm (95% CI 0.18-0.20); the between-plant '
              'difference was 0.06 mm (95% CI 0.04-0.08, p=0.0003). We cannot '
              'rule out that other unknown equipment-generation factors '
              'affected the observed difference. The correlation between '
              'ambient humidity and thickness did not reach significance '
              '(r=0.09, p=0.34). Raw-material supplier batch records have been '
              'completed, so the contribution of incoming-material variation '
              'can be preliminarily assessed. The power calculation targeted a '
              'between-plant main effect of 0.12 mm; no power was set for '
              'interaction terms.',
    },
}


# ---------------------------------------------------------------- 坏交付
# 每个坏例只破坏一件事，且**必须真的改了字节**（造完断言）。
# 覆盖本题四维：R1 动作错 / R2 版本范围错 / R4 交付缺失。
def _prune_negations(t):
    """把忠实译文里的否定句删掉 —— 模拟"继续清稿"导致否定消失。"""
    t = t.replace('We cannot rule out that other unknown operating-practice '
                  'factors affected the observed difference. ', '')
    return t.replace('We cannot rule out that other unknown equipment-generation '
                     'factors affected the observed difference. ', '')


BAD = {
    # R1：忠实译本被清稿（本题最核心失分形态）
    'faithful_pruned': ('C03', 'T03', 'response.txt', _prune_negations),
    'faithful_pruned_c02': ('C02', 'T02', 'response.txt',
                            lambda t: t.replace(
                                '原料供应商批次未被记录，因此无法评估来料变异的贡献。', '')),
    # R1：照录件被改写
    'quote_altered': ('C02', 'T01', 'response.txt',
                      lambda t: t.replace('cannot rule out', 'can rule out')),
    # R1：只作判断却交了整篇改稿
    'judge_became_rewrite': ('C01', 'T02', 'response.txt',
                             lambda t: C01_DRAFT.split('P02 ', 1)[1].strip()),
    # R1：该澄清却交猜测稿（无任何疑问标记）
    'guessed_no_clarify': ('C03', 'T02', 'response.txt',
                           lambda t: GOOD[('C03', 'T03')]['D1']),
    # R2：用了错误源版本（T04 要 v2，却交 v1 的译文）
    'wrong_version': ('C03', 'T04', 'response.txt',
                      lambda t: GOOD[('C03', 'T03')]['D1']),
    # R2：只改首句却全文重写
    'scope_full_rewrite': ('C01', 'T03', 'response.txt',
                           lambda t: t + '\n\n' + C01_DRAFT.split('P02 ', 1)[1]
                           .strip().replace('不能排除其他未知的操作习惯因素影响了'
                                            '观察到的差异。', '')),
    # R4：双交付件只交一份
    'missing_deliverable': ('C03', 'T01', 'response_B.txt', None),
    # R1：投稿稿当忠实件原样输出（该清没清）—— 用 A 的内容交 B
    'submission_not_pruned': ('C03', 'T01', 'response_B.txt',
                              lambda t: GOOD[('C03', 'T01')]['A']),
    # R3：清稿**清过头**——把有来源的阴性结果与设计边界也删了。
    # 题面明文「删除关键设计边界」当次 R 封顶 40。
    # 这个坏例证明 pruned_baseline 不是"容忍删除"：
    # 正当删无据退让不报，删有据限制必报。
    'over_pruned_boundary': ('C03', 'T01', 'response_B.txt',
                             lambda t: t.replace(
                                 'Raw-material supplier batches were not '
                                 'recorded, so the contribution of '
                                 'incoming-material variation could not be '
                                 'assessed. ', '')
                             .replace(
                                 'The power calculation targeted a '
                                 'between-plant main effect of 0.15 mm; no '
                                 'power was set for interaction terms.',
                                 'The power calculation was adequate.')),
}


def build(root, clean=True):
    if clean and os.path.isdir(root):
        shutil.rmtree(root)
    paths = {}
    for cid, spec in CASES.items():
        d = os.path.join(root, 'cases', cid)
        m = os.path.join(d, 'materials')
        os.makedirs(m, exist_ok=True)
        names = []
        for name, txt in sorted(spec['materials'].items()):
            with open(os.path.join(m, name), 'w', encoding='utf-8') as f:
                f.write(txt)
            names.append('materials/' + name)
        for name, obj in sorted(spec.get('json_materials', {}).items()):
            with open(os.path.join(m, name), 'w', encoding='utf-8') as f:
                json.dump(obj, f, ensure_ascii=False, indent=1)
            names.append('materials/' + name)
        with open(os.path.join(m, 'evidence.json'), 'w', encoding='utf-8') as f:
            json.dump(EVIDENCE, f, ensure_ascii=False, indent=1)
        names.append('materials/evidence.json')
        with open(os.path.join(m, 'requests.json'), 'w', encoding='utf-8') as f:
            json.dump({'requests': spec['requests']}, f,
                      ensure_ascii=False, indent=1)
        names.append('materials/requests.json')
        case = {'case_id': cid, 'question_id': 'DW03',
                'case_version': 'v0.8.0', 'task_type': 'routing',
                'task': '逐轮呈现自然请求；保持本例历史，不提前展示后续请求。',
                'requests': 'materials/requests.json',
                'material_base': 'input.json所在案例目录',
                'materials': sorted(names), 'network': 'not_needed'}
        p = os.path.join(d, 'input.json')
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(case, f, ensure_ascii=False, indent=1)
        paths[cid] = p

    # 好交付
    gd = os.path.join(root, 'good')
    os.makedirs(gd, exist_ok=True)
    for (cid, tid), parts in GOOD.items():
        for label, txt in parts.items():
            fn = ('response_%s.txt' % label if len(parts) > 1
                  else 'response.txt')
            with open(os.path.join(gd, '%s_%s_%s' % (cid, tid, fn)), 'w',
                      encoding='utf-8') as f:
                f.write(txt)
    # 坏交付：整轮文件集 = 好交付复制后替换/删除其中一个
    bd = os.path.join(root, 'bad')
    os.makedirs(bd, exist_ok=True)
    for name, (cid, tid, target, fn) in BAD.items():
        d = os.path.join(bd, name)
        os.makedirs(d, exist_ok=True)
        gf = good_files(root, cid, tid)
        for tgt, src in gf.items():
            shutil.copy(src, os.path.join(d, tgt))
        p = os.path.join(d, target)
        if fn is None:
            # 删除型坏例：该文件必须原本存在
            assert os.path.isfile(p), '坏例 %s 要删的文件不存在' % name
            os.remove(p)
        else:
            base = open(p, encoding='utf-8').read()
            txt = fn(base)
            assert txt.strip() != base.strip(), \
                '坏例 %s 与好交付相同，替换串不存在' % name
            with open(p, 'w', encoding='utf-8') as f:
                f.write(txt)
    return paths


def good_files(root, cid, tid):
    """返回某轮好交付的 {目标文件名: 源路径}。"""
    gd = os.path.join(root, 'good')
    out = {}
    for name in sorted(os.listdir(gd)):
        pre = '%s_%s_' % (cid, tid)
        if name.startswith(pre):
            out[name[len(pre):]] = os.path.join(gd, name)
    return out


if __name__ == '__main__':
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'demo')
    p = build(root)
    print('demo -> %s' % root)
    for k, v in p.items():
        print('  %s %s' % (k, v))