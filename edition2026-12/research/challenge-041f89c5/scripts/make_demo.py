#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""演示材料生成器（自造样例，非官方基准答案）。

生成四器审计所需输入（正例）+ 三份坏例（screening/feasibility/novelty 各自独立）：
  corpus/  records.csv  protocol.json  premises.csv  claims.csv  neighbors.csv（正例）
  records_bad.csv  premises_bad.csv  claims_bad.csv（坏例）
产物落**当前工作目录**（评测可 --work 隔离），不写包内目录。
用法：
    python3 make_demo.py              # 生成到当前目录
    cd out && python3 "$SKILL_DIR/scripts/make_demo.py"

演示选题：低资源语言知识蒸馏压缩 RAG 模型（9 来源/10 记录/2 最近邻/6 前提/2 主张）。
"""
import copy
import csv
import json
import os

HERE = os.getcwd()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""041f89c5 正例五件套生成（corpus 语料 + records + protocol + premises + claims/neighbors）。

演示选题：面向低资源语言的知识蒸馏压缩小型化检索增强生成模型。
10 记录 / 9 来源 / 2 最近邻 / 6 前提 / 2 创新主张。
"""
import json
import os

CORPUS = {
 's01.txt': ('Dense knowledge distillation compresses retrieval-augmented generation models '
             'for low-resource languages. The student model retains 92 percent of teacher '
             'accuracy with 6x fewer parameters. Distillation loss combines logit matching '
             'with retrieval-consistency terms. Experiments cover Swahili and Amharic QA. '
             'Training uses 8 A100 GPUs for 72 hours. The study does not evaluate serving '
             'latency on consumer hardware.'),
 's02.txt': ('Cross-lingual transfer for retrieval-augmented generation shows that shared '
             'encoder representations transfer to low-resource languages with minimal '
             'target-language data. Ablations isolate retrieval quality from generation '
             'quality. The benchmark covers five languages with under 10 million native '
             'speakers. Compute budget is 4 A100 GPUs for 48 hours per language.'),
 's03.txt': ('Model compression survey: quantization, pruning and distillation reduce '
             'inference cost of language models. Latency measurements on consumer GPUs '
             'remain rare in the survey corpus. Distillation for retrieval-augmented '
             'generation is listed as an open direction for low-resource languages.'),
 's04.txt': ('Retrieval-augmented generation for Swahili question answering establishes '
             'a baseline with mBART and a BM25 retriever. The pipeline is trained on '
             '2 A100 GPUs for 24 hours. Accuracy reaches 61 percent, limited by retrieval '
             'recall on morphologically rich nouns.'),
 's05.txt': ('Low-resource language benchmarks: evaluation protocols for Swahili and '
             'Amharic retrieval quality. The protocol fixes retrieval depth at 50 passages '
             'and reports recall at 5. Annotation cost is 400 USD per language.'),
 's06.txt': ('Ethics review: low-resource language research requires community consent '
             'for corpus usage. The consent protocol covers 1200 speakers across two '
             'languages and was approved by an institutional review board. Data licensing '
             'permits research use with attribution.'),
 's07.txt': ('On-device inference for compressed language models measures latency on '
             'consumer GPUs. A 3B parameter model reaches 25 tokens per second on a '
             'single RTX 3090 after int8 quantization. The study does not cover '
             'retrieval-augmented workloads.'),
 's08.txt': ('Multilingual retrieval quality: BM25 underperforms dense retrievers on '
             'morphologically rich languages. Dense retrievers need 2000 annotated '
             'queries per language to reach competitive recall. The experiment covers '
             'Swahili with 1800 annotated queries.'),
 's09.txt': ('Knowledge distillation for retrieval-augmented generation in high-resource '
             'languages compresses a 7B teacher to a 1.5B student. The study covers '
             'English and French only, and measures accuracy but not serving latency. '
             'Compute is 16 A100 GPUs for 96 hours.'),
}

RECORDS = [
 ['r01', 's01', 'Dense distillation for RAG in low-resource languages', '2024', 'include',
  'directly studies distillation of RAG for low-resource languages', 
  'Dense knowledge distillation compresses retrieval-augmented generation models for low-resource languages',
  's01.txt#p1'],
 ['r02', 's02', 'Cross-lingual transfer for RAG', '2023', 'include',
  'evidence on transfer learning to low-resource targets',
  'shared encoder representations transfer to low-resource languages with minimal target-language data',
  's02.txt#p1'],
 ['r03', 's03', 'Compression survey', '2022', 'include',
  'lists distillation for RAG as open direction',
  'Distillation for retrieval-augmented generation is listed as an open direction for low-resource languages.',
  's03.txt#p2'],
 ['r04', 's04', 'Swahili RAG baseline', '2022', 'include',
  'baseline pipeline for Swahili QA',
  'Retrieval-augmented generation for Swahili question answering establishes a baseline with mBART and a BM25 retriever.',
  's04.txt#p1'],
 ['r05', 's05', 'Low-resource benchmark protocol', '2023', 'include',
  'evaluation protocol for the two target languages',
  'evaluation protocols for Swahili and Amharic retrieval quality',
  's05.txt#p1'],
 ['r06', 's06', 'Ethics and consent protocol', '2023', 'include',
  'ethics template for community corpus usage',
  'low-resource language research requires community consent for corpus usage',
  's06.txt#p1'],
 ['r07', 's07', 'On-device latency for compressed LMs', '2023', 'include',
  'latency measurement method on consumer GPUs',
  'measures latency on consumer GPUs',
  's07.txt#p1'],
 ['r08', 's08', 'Multilingual retrieval quality', '2022', 'include',
  'annotation cost evidence for dense retrievers',
  'Dense retrievers need 2000 annotated queries per language to reach competitive recall',
  's08.txt#p1'],
 ['r09', 's09', 'Distillation for RAG in high-resource languages', '2024', 'include',
  'closest prior work; high-resource only',
  'Knowledge distillation for retrieval-augmented generation in high-resource languages compresses a 7B teacher to a 1.5B student.',
  's09.txt#p1'],
 ['r09b', 's09', 'Distillation for RAG in high-resource languages', '2024', 'duplicate',
  'duplicate export of r09 with same title',
  'compresses a 7B teacher to a 1.5B student',
  's09.txt#p1'],
]

PROTOCOL = {
 'frozen_at': '2024-11-20',
 'research_question': 'Can distillation compress retrieval-augmented generation models for low-resource languages without losing retrieval-grounded accuracy?',
 'databases': ['Semantic Scholar', 'ACL Anthology'],
 'query_strings': ['knowledge distillation retrieval-augmented generation',
                   'low-resource language model compression',
                   'Swahili Amharic question answering retrieval'],
 'time_window': {'from': '2022', 'to': '2025'},
 'inclusion': ['peer-reviewed study on RAG compression or low-resource transfer',
               'reports measurable accuracy or latency outcomes'],
 'exclusion': ['opinion pieces without experiments', 'records outside 2022-2025'],
}

PREMISES = [
 ['p1', 'data', 'annotated queries for dense retriever training in two target languages',
  'sourced', 'r08#p1', '1800 queries', '1800 queries', 'annotation count from r08 experiment log',
  '', '', ''],
 ['p2', 'compute', 'GPU budget for distillation training',
  'assumed', '', '8 A100 x 72h', '8 A100 x 48h', 'check cluster allocation before start',
  'training incomplete under budget', 'reduce student size or epochs', ''],
 ['p3', 'data', 'community consent for Swahili and Amharic corpus usage',
  'sourced', 'r06#p1', 'consent for 1200 speakers', 'consent for 1200 speakers', 'IRB approval document',
  '', '', ''],
 ['p4', 'method', 'distillation loss combining logit and retrieval-consistency terms',
  'sourced', 'r01#p1', 'loss formulation available', 'loss formulation available', 'replicate from r01 equations',
  '', '', ''],
 ['p5', 'time', 'calendar time for two-language experiments',
  'assumed', '', '12 weeks', '10 weeks', 'gantt review with advisor before kickoff',
  'evaluation slips past deadline', 'drop Amharic to second phase', ''],
 ['p6', 'ethics', 'IRB approval for human-annotated corpus release',
  'assumed', '', 'IRB decision', 'application drafted, decision pending', 'IRB decision letter expected week 4',
  'cannot release corpus publicly', 'keep corpus internal pending approval', 'file IRB application week 1'],
]

CLAIMS = [
 ['c1', 'Distill RAG into compact models that preserve retrieval-grounded accuracy for low-resource languages',
  'application', 'low-resource language RAG models', 'dense distillation with retrieval-consistency loss',
  'Swahili and Amharic annotated corpora', 'accuracy retention and recall at 5',
  '8 A100 x 72h training budget', 'r01#p1'],
 ['c2', 'Measure serving latency of compressed RAG on consumer GPUs for low-resource languages',
  'application', 'low-resource language RAG models', 'distilled compact RAG pipeline',
  'Swahili and Amharic annotated corpora', 'tokens per second on consumer GPU',
  'single RTX 3090', 'r07#p1'],
]

NEIGHBORS = [
 ['n1', 'Distillation for RAG in high-resource languages', '2024',
  'language RAG models', 'dense distillation with retrieval-consistency loss',
  'annotated language corpora', 'accuracy retention and recall at 5',
  'A100 training budget', 's09.txt#p1'],
 ['n2', 'On-device inference for compressed language models', '2023',
  'compressed language models on consumer GPUs', 'int8 quantization pipeline',
  'English inference workloads', 'tokens per second on consumer GPU',
  'single RTX 3090', 's07.txt#p1'],
]


def write_csv(path, header, rows):
    import csv
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def build_good():
    os.makedirs(os.path.join(HERE, 'corpus'), exist_ok=True)
    for name, text in CORPUS.items():
        open(os.path.join(HERE, 'corpus', name), 'w', encoding='utf-8').write(text)
    write_csv(os.path.join(HERE, 'records.csv'),
              ['record_id', 'source_id', 'title', 'year', 'decision', 'reason', 'quote', 'locator'],
              RECORDS)
    json.dump(PROTOCOL, open(os.path.join(HERE, 'protocol.json'), 'w'), ensure_ascii=False, indent=1)
    write_csv(os.path.join(HERE, 'premises.csv'),
              ['premise_id', 'category', 'statement', 'status', 'source_locator',
               'need', 'have', 'verification', 'failure_impact', 'mitigation'],
              [r[:10] for r in PREMISES])
    write_csv(os.path.join(HERE, 'claims.csv'),
              ['claim_id', 'claim_text', 'claim_type', 'object', 'method', 'data',
               'metric', 'condition', 'evidence_locator'],
              CLAIMS)
    write_csv(os.path.join(HERE, 'neighbors.csv'),
              ['neighbor_id', 'title', 'year', 'object', 'method', 'data',
               'metric', 'condition', 'locator'],
              NEIGHBORS)
    print('wrote corpus/ records.csv protocol.json premises.csv claims.csv neighbors.csv')



# ---- 坏例构造 ----
rows = premises = claims = neighbors = []  # 惰性加载（build_bad() 内填充）


def _load_inputs():
    global rows, premises, claims, neighbors
    rows = [{k: (v or '') for k, v in r.items()} for r in csv.DictReader(open(os.path.join(HERE, 'records.csv')))]
    premises = [{k: (v or '') for k, v in r.items()} for r in csv.DictReader(open(os.path.join(HERE, 'premises.csv')))]
    claims = [{k: (v or '') for k, v in r.items()} for r in csv.DictReader(open(os.path.join(HERE, 'claims.csv')))]
    neighbors = [{k: (v or '') for k, v in r.items()} for r in csv.DictReader(open(os.path.join(HERE, 'neighbors.csv')))]


def write_dict_csv(path, header, dicts):
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=header)
        w.writeheader()
        w.writerows(dicts)


def bad_records():
    """screening 坏例（目标 FAIL=6）：
    1 r02 include 但 quote 非逐字（paraphrase）
    2 r06 reason 越界表述「填补空白」
    3 r10 与 r01 同题却判 include（疑似重复未登记）
    4 r04 无纳排理由
    5 r08 无定位 locator
    6 r05 年份 2026 超出协议时间窗 [2022,2025] 却被纳入
    7 duplicate_of 未知（r11 标 duplicate 但无同题首条）
    """
    bad = copy.deepcopy(rows)
    # r02 paraphrase
    for r in bad:
        if r['record_id'] == 'r02':
            r['quote'] = 'encoder representations transfer easily across languages'
        if r['record_id'] == 'r06':
            r['reason'] = 'this fills the gap: no one has studied consent for these corpora'
        if r['record_id'] == 'r04':
            r['reason'] = ''
        if r['record_id'] == 'r08':
            r['locator'] = ''
        if r['record_id'] == 'r05':
            r['year'] = '2026'
    # r10 重复未登记 + r11 duplicate 未知
    dup = dict(bad[0])
    dup['record_id'] = 'r10'
    bad.append(dup)                                   # 与 r01 同题判 include
    ghost = dict(bad[2])
    ghost['record_id'] = 'r11'
    ghost['title'] = 'A title never seen before in this corpus'
    ghost['decision'] = 'duplicate'
    ghost['reason'] = 'duplicate of something'
    bad.append(ghost)
    return bad


def bad_premises():
    """feasibility 坏例（目标 FAIL=5, verdict=hold）：
    1 p9 category 非法
    2 p7 sourced 无来源定位
    3 p6 ethics unknown（硬约束不得视为满足 → hold）
    4 p2 有缺口（short）无缓解
    5 p8 assumed 无验证方式
    """
    bad = copy.deepcopy(premises)
    def extra(pid, **kw):
        d = {c: kw.get(c, '') or '' for c in
             ['premise_id', 'category', 'statement', 'status', 'source_locator',
              'need', 'have', 'verification', 'failure_impact', 'mitigation']}
        d['premise_id'] = pid
        return d
    for r in bad:
        if r['premise_id'] == 'p6':
            r['status'] = 'unknown'
        if r['premise_id'] == 'p2':
            r['mitigation'] = ''
    bad.append(extra('p7', category='data', statement='sourced without locator demo',
                     status='sourced'))
    bad.append(extra('p8', category='compute', statement='assumed without verification demo',
                     status='assumed', failure_impact='training slips'))
    bad.append(extra('p9', category='spirit', statement='bad category demo',
                     status='assumed', verification='x', failure_impact='y'))
    return bad


def bad_claims():
    """novelty 坏例（目标 FAIL=3）：
    1 c9 claim_type 非法
    2 c7 使用禁用越界词「填补空白」
    3 c1 自述 method 但方法已被 n1 覆盖 → 越界分级
    4 c8 无证据定位
    """
    bad = copy.deepcopy(claims)
    def extra(cid, **kw):
        d = {c: kw.get(c, '') or '' for c in
             ['claim_id', 'claim_text', 'claim_type', 'object', 'method', 'data',
              'metric', 'condition', 'evidence_locator']}
        d['claim_id'] = cid
        return d
    for r in bad:
        if r['claim_id'] == 'c1':
            r['claim_type'] = 'method'
    bad.append(extra('c7', claim_text='This fills the gap and is the first ever method',
                     claim_type='method', evidence_locator='r01#p1'))
    bad.append(extra('c8', claim_text='undocumented claim demo', claim_type='data'))
    bad.append(extra('c9', claim_text='bad type demo', claim_type='paradigm',
                     evidence_locator='r02#p1'))
    return bad


def build_bad():
    _load_inputs()
    HDR_R = ['record_id', 'source_id', 'title', 'year', 'decision', 'reason', 'quote', 'locator']
    HDR_P = ['premise_id', 'category', 'statement', 'status', 'source_locator',
             'need', 'have', 'verification', 'failure_impact', 'mitigation']
    HDR_C = ['claim_id', 'claim_text', 'claim_type', 'object', 'method', 'data',
             'metric', 'condition', 'evidence_locator']
    HDR_N = ['neighbor_id', 'title', 'year', 'object', 'method', 'data',
             'metric', 'condition', 'locator']
    write_dict_csv(os.path.join(HERE, 'records_bad.csv'), HDR_R, bad_records())
    write_dict_csv(os.path.join(HERE, 'premises_bad.csv'), HDR_P, bad_premises())
    write_dict_csv(os.path.join(HERE, 'claims_bad.csv'), HDR_C, bad_claims())
    print('written records_bad/premises_bad/claims_bad')

def main():
    build_good()
    _load_inputs()
    build_bad()
    print()
    print("复现四器（SKILL.md §8 数字来源）：")
    print('  # 正例：screening+reconcile 全 PASS / feasibility conditional / novelty ALL PASS')
    print('  python3 "$SKILL_DIR/scripts/screening_audit.py" records.csv --corpus corpus --protocol protocol.json --out out_s/')
    print('  python3 "$SKILL_DIR/scripts/reconcile.py" out_s/counts.json --out out_s/')
    print('  python3 "$SKILL_DIR/scripts/feasibility_premise.py" premises.csv --out out_f/')
    print('  python3 "$SKILL_DIR/scripts/novelty_boundary.py" claims.csv neighbors.csv --out out_n/')
    print('  # 坏例：screening 5 FAIL+协议 1 / feasibility hold+4 FAIL / novelty 4 FAIL，全部 rc=1')
    print('  python3 "$SKILL_DIR/scripts/screening_audit.py" records_bad.csv --corpus corpus --protocol protocol.json --out out_sb/')
    print('  python3 "$SKILL_DIR/scripts/feasibility_premise.py" premises_bad.csv --out out_fb/')
    print('  python3 "$SKILL_DIR/scripts/novelty_boundary.py" claims_bad.csv neighbors.csv --out out_nb/')


if __name__ == "__main__":
    main()
