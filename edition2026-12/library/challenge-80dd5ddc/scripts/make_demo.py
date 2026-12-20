#!/usr/bin/env python3
"""make_demo.py — 科研知识库问答（challenge-80dd5ddc）演示数据生成器
仅本地实测，非正式案例答案。random.seed(42) 固定；跨哈希种子可复现。

生成：9 文档知识库（含 v1/v2 版本、重复副本、扫描件不可读、无权限不可读）、
5 个问题（可答/版本语境/零召回/部分/冲突）、正例 answers/uncertainty、
坏例 3 组 + 空输入。
"""
import hashlib
import json
import os
import random
import shutil

random.seed(42)
BASE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(BASE, 'demo')
if os.path.exists(DEMO):
    shutil.rmtree(DEMO)  # 仅重建本脚本自建的演示目录
os.makedirs(DEMO)


def sha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


# ---- 9 文档知识库 ----
D1_V1 = ("Protocol for sodium layered oxide cathode synthesis. "
         "The annealing temperature was 850 degrees Celsius for 12 hours. "
         "Authors: Wang Fang; Liu Qiang. Year: 2022. Project PRJ-2023-014.")
D1_V2 = ("Protocol for sodium layered oxide cathode synthesis. "
         "The annealing temperature was 900 degrees Celsius for 10 hours. "
         "Authors: Wang Fang; Liu Qiang. Year: 2023. Project PRJ-2023-014. "
         "Admin note 2023-05-02: administrative re-filing, not a publisher revision.")
D2 = ("Binder-free electrodes report 92% capacity retention after 500 cycles. "
      "Authors: Chen Yu. Year: 2023. arXiv:2305.00001v1.")
D3 = ("Solid electrolyte interphase abstract. The SEI thickness was 12 nm. "
      "Authors: Zhao Lei. Year: 2021. DemoConf 2021.")
D4 = ("Thesis: Perovskite stability under humidity. "
      "The passivated device retained 89% efficiency after 500 hours at 65% humidity. "
      "Author: Sun Mei. Year: 2020.")
D5 = ("Supplementary cycling data tables. Cycle 1 capacity 120.5 mAh. "
      "Authors: Wang Fang. Year: 2023. Instrument DemoCycler-9000.")
D6 = ("Cycling dataset. cycle,capacity_mAh,retention. 1,120.5,1.00. 2,119.8,0.994. "
      "Title: Cycling dataset. Authors: Wang Fang. Year: 2023. Project PRJ-2023-014.")
D7 = ""  # 扫描件无文本层
D8 = ""  # 无权限
D9 = ("Deep archive note about instrument calibration in 2019. "
      "Authors: Li Si. Year: 2019. Project PRJ-2019-002.")

TEXTS = {
    'papers/na_protocol_v1.pdf': (D1_V1, 'v1', True, ''),
    'papers/na_protocol_v2.pdf': (D1_V2, 'v2', True, ''),
    'preprints/binder_free.md': (D2, 'v1', True, ''),
    'meetings/sei_abstract.txt': (D3, 'v1', True, ''),
    'theses/perovskite_thesis.docx': (D4, 'v1', True, ''),
    'supplements/cycling_tables.docx': (D5, 'v1', True, ''),
    'data/cycling_2023.csv': (D6, 'v1', True, ''),
    'scans/instrument_log_scan.pdf': (D7, 'v1', False, '扫描件无文本层，OCR 待人工'),
    'restricted/salary_notes.pdf': (D8, 'v1', False, 'permission_denied 权限不足'),
    'archive/2019/calibration_note.txt': (D9, 'v1', True, ''),
}
# 重复下载副本（与 binder_free 同内容同哈希）
TEXTS['inbox/binder_free (1).md'] = (D2, 'v1', True, '')

FILES = []
for p in sorted(TEXTS):
    text, ver, readable, reason = TEXTS[p]
    FILES.append({'path': p, 'version': ver, 'sha256': sha(text) if text else sha(p),
                  'readable': readable, 'text': text, 'unreadable_reason': reason})

QUESTIONS = [
    {'question_id': 'q1', 'text': 'What annealing temperature does the latest protocol use?',
     'version_context': '最新', 'terms': ['annealing', 'temperature', 'protocol']},
    {'question_id': 'q2', 'text': 'What retention did binder-free electrodes report?',
     'version_context': '', 'terms': ['binder-free', 'retention', 'electrodes']},
    {'question_id': 'q3', 'text': 'What is the outdoor field degradation rate?',
     'version_context': '', 'terms': ['outdoor', 'field', 'degradation']},
    {'question_id': 'q4', 'text': 'What was the SEI thickness and who measured it?',
     'version_context': '', 'terms': ['SEI', 'thickness']},
    {'question_id': 'q5', 'text': 'What annealing temperature did the 2022 v1 protocol use?',
     'version_context': 'v1', 'terms': ['annealing', 'temperature', 'protocol']},
]
json.dump({'files': FILES, 'questions': QUESTIONS},
          open(os.path.join(DEMO, 'kb_corpus.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 正例 answers（论断拆条+引用回链）----
def locator(fpath, quote):
    text = TEXTS[fpath][0]
    cs = text.index(quote)
    paras = [s.strip() for s in text.split('. ') if s.strip()]
    pi = None
    for i, para in enumerate(paras, 1):
        if quote in para or quote.rstrip('.') in para:
            pi = i
            break
    return {'paragraph': pi, 'page': None, 'char_start': cs, 'char_end': cs + len(quote)}, paras

CORPUS = [{'path': f['path'], 'version': f['version'], 'sha256': f['sha256'],
           'readable': f['readable'], 'text': f['text'],
           'paragraphs': [s.strip() for s in f['text'].split('. ') if s.strip()]}
          for f in FILES]

q1_quote = 'The annealing temperature was 900 degrees Celsius for 10 hours'
q1_loc, _ = locator('papers/na_protocol_v2.pdf', q1_quote)
q2_quote = 'Binder-free electrodes report 92% capacity retention after 500 cycles'
q2_loc, _ = locator('preprints/binder_free.md', q2_quote)
q4_quote = 'The SEI thickness was 12 nm'
q4_loc, _ = locator('meetings/sei_abstract.txt', q4_quote)
q5_quote = 'The annealing temperature was 850 degrees Celsius for 12 hours'
q5_loc, _ = locator('papers/na_protocol_v1.pdf', q5_quote)

ANSWERS = {
    'corpus': CORPUS,
    'answers': [
        {'question_id': 'q1', 'answer_text': 'The latest protocol (v2) uses 900 degrees Celsius for 10 hours.',
         'claims': [{'claim_id': 'q1c1', 'text': 'The latest protocol anneals at 900 degrees Celsius for 10 hours.',
                     'citations': [{'file': 'papers/na_protocol_v2.pdf', 'version': 'v2',
                                    'locator': q1_loc, 'quote': q1_quote,
                                    'supports': 'v2 正文直接陈述退火温度与时长；最新语境匹配链末端 v2'}]}],
         'confidence': 'high', 'confidence_basis': '单文件直接证据，quote 逐字+char 定位可复算'},
        {'question_id': 'q2', 'answer_text': 'Binder-free electrodes reported 92% retention after 500 cycles.',
         'claims': [{'claim_id': 'q2c1', 'text': 'Binder-free electrodes reported 92% capacity retention after 500 cycles.',
                     'citations': [{'file': 'preprints/binder_free.md', 'version': 'v1',
                                    'locator': q2_loc, 'quote': q2_quote,
                                    'supports': '预印本正文直接陈述；重复副本 inbox/binder_free (1).md 同哈希已归并不重复计数'}]}],
         'confidence': 'high', 'confidence_basis': '单文件直接证据，数字 92% 与 500 逐字命中'},
        {'question_id': 'q4', 'answer_text': 'The SEI thickness was 12 nm; the abstract is by Zhao Lei (2021).',
         'claims': [{'claim_id': 'q4c1', 'text': 'The SEI thickness was 12 nm.',
                     'citations': [{'file': 'meetings/sei_abstract.txt', 'version': 'v1',
                                    'locator': q4_loc, 'quote': q4_quote,
                                    'supports': '会议摘要正文直接陈述厚度'}]},
                    {'claim_id': 'q4c2', 'text': 'The measurement was reported by Zhao Lei in 2021.',
                     'citations': [{'file': 'meetings/sei_abstract.txt', 'version': 'v1',
                                    'locator': {'paragraph': 2, 'page': None,
                                                'char_start': TEXTS['meetings/sei_abstract.txt'][0].index('Authors: Zhao Lei'),
                                                'char_end': TEXTS['meetings/sei_abstract.txt'][0].index('Authors: Zhao Lei') + len('Authors: Zhao Lei. Year: 2021')},
                                    'quote': 'Authors: Zhao Lei. Year: 2021',
                                    'supports': '作者与年份句直接陈述'}]}],
         'confidence': 'medium', 'confidence_basis': '厚度为摘要自报值，未给测量方法细节，降 medium'},
        {'question_id': 'q5', 'answer_text': 'The 2022 v1 protocol used 850 degrees Celsius for 12 hours.',
         'claims': [{'claim_id': 'q5c1', 'text': 'The v1 protocol annealed at 850 degrees Celsius for 12 hours.',
                     'citations': [{'file': 'papers/na_protocol_v1.pdf', 'version': 'v1',
                                    'locator': q5_loc, 'quote': q5_quote,
                                    'supports': 'v1 正文直接陈述退火温度与时长；问题指定 v1 语境匹配'},
                                   {'file': 'papers/na_protocol_v1.pdf', 'version': 'v1',
                                    'locator': {'paragraph': 3, 'page': None,
                                                'char_start': D1_V1.index('Year: 2022'),
                                                'char_end': D1_V1.index('Year: 2022') + len('Year: 2022')},
                                    'quote': 'Year: 2022',
                                    'supports': '版本年份句佐证 v1 即 2022 版'}]}],
         'confidence': 'high', 'confidence_basis': '版本语境明确，quote 逐字+定位可复算，年份有第二条引用佐证'},
    ],
    'unanswered': [
        {'question_id': 'q3', 'reason': '知识库无 outdoor field degradation 依据；全部稳定性测试为室内受控条件',
         'searched': '11 文件全量索引（9 readable + 2 unreadable），terms=outdoor/field/degradation 零召回'}],
    'conflicts': [],
}
json.dump(ANSWERS, open(os.path.join(DEMO, 'answers.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 正例 uncertainty + replay ----
CORPUS_DIGEST = sha(json.dumps([{'path': f['path'], 'sha256': f['sha256']} for f in FILES],
                               ensure_ascii=False, sort_keys=True))
UNC = {
    'questions': [
        {'question_id': 'q1', 'status': 'answered', 'uncertainty_level': 'none',
         'missing': [], 'searched_scope': '11 文件全量索引，version_context=最新', 'answer_ref': 'q1'},
        {'question_id': 'q2', 'status': 'answered', 'uncertainty_level': 'none',
         'missing': [], 'searched_scope': '11 文件全量索引，重复副本归并', 'answer_ref': 'q2'},
        {'question_id': 'q3', 'status': 'no_evidence', 'uncertainty_level': 'high',
         'missing': ['outdoor field 测试数据：知识库全部为室内受控测试，无户外现场数据'],
         'searched_scope': '11 文件全量索引（9 readable + 2 unreadable）'},
        {'question_id': 'q4', 'status': 'partial', 'uncertainty_level': 'medium',
         'missing': ['SEI 厚度测量方法细节（摘要未给）'],
         'searched_scope': '11 文件全量索引', 'answer_ref': 'q4'},
        {'question_id': 'q5', 'status': 'answered', 'uncertainty_level': 'none',
         'missing': [], 'searched_scope': '11 文件全量索引，version_context=v1', 'answer_ref': 'q5'},
    ],
    'replay': {'steps': [
        {'cmd': 'python3 scripts/kb_index_retrieval.py --corpus kb_corpus.json --out work',
         'inputs': ['kb_corpus.json'], 'expected_output': 'retrieval_scope.json blocking=0'},
        {'cmd': 'python3 scripts/citation_backlink_audit.py --answers answers.json --out work',
         'inputs': ['answers.json'], 'expected_output': 'citation_summary.json blocking=0'},
        {'cmd': 'python3 scripts/uncertainty_replay_audit.py --uncertainty uncertainty.json --out work',
         'inputs': ['uncertainty.json'], 'expected_output': 'uncertainty_summary.json blocking=0'}],
        'script_versions': {'kb_index_retrieval.py': '1.0.0', 'citation_backlink_audit.py': '1.0.0',
                            'uncertainty_replay_audit.py': '1.0.0', 'library_inventory.py': '1.0.0'},
        'corpus_digest': CORPUS_DIGEST, 'env': 'python3 stdlib'},
}
json.dump(UNC, open(os.path.join(DEMO, 'uncertainty.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 坏例 1：检索（不可读无原因/版本缺失/零召回硬答标记）----
KB_BAD = json.loads(json.dumps({'files': FILES, 'questions': QUESTIONS}))
KB_BAD['files'][7]['unreadable_reason'] = ''       # scans 不可读无原因（按 path 定位）
by_path_kb = {f['path']: f for f in KB_BAD['files']}
by_path_kb['scans/instrument_log_scan.pdf']['unreadable_reason'] = ''
by_path_kb['restricted/salary_notes.pdf']['version'] = ''  # 版本缺失
json.dump(KB_BAD, open(os.path.join(DEMO, 'kb_corpus_bad.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 坏例 2：引用（文件幻影/版本错/quote篡改/定位错/数字无据/admin misuse/零召回硬答）----
ANS_BAD = json.loads(json.dumps(ANSWERS))
ANS_BAD['answers'][0]['claims'][0]['citations'][0]['file'] = 'papers/ghost.pdf'   # 幻影
ANS_BAD['answers'][1]['claims'][0]['citations'][0]['version'] = 'v9'              # 版本错
ANS_BAD['answers'][2]['claims'][0]['citations'][0]['quote'] = 'The SEI thickness was 99 nm'  # 篡改
ANS_BAD['answers'][2]['claims'][0]['text'] = 'The SEI thickness was 99 nm.'
ANS_BAD['answers'][3]['claims'][0]['citations'][0]['locator']['char_start'] = 0   # 定位错
ANS_BAD['answers'][3]['claims'][0]['citations'][0]['locator']['char_end'] = 20
# admin note misuse：引 v2 管理性注记却声称科学修订
admin_quote = 'Admin note 2023-05-02: administrative re-filing, not a publisher revision'
atext = TEXTS['papers/na_protocol_v2.pdf'][0]
ANS_BAD['answers'][0]['claims'].append({
    'claim_id': 'q1c2', 'text': 'The protocol was scientifically revised in v2.',
    'citations': [{'file': 'papers/na_protocol_v2.pdf', 'version': 'v2',
                   'locator': {'paragraph': None, 'page': None,
                               'char_start': atext.index('Admin note'),
                               'char_end': atext.index('Admin note') + len(admin_quote)},
                   'quote': admin_quote,
                   'supports': 'v2 科学修订已验证，方法改进'}]})
# 零召回硬答：q3 本应 unanswered 却硬答
ANS_BAD['answers'].append({
    'question_id': 'q3', 'answer_text': 'Outdoor degradation is 5% per year.',
    'claims': [{'claim_id': 'q3c1', 'text': 'Outdoor degradation is 5% per year.',
                'citations': [{'file': 'theses/perovskite_thesis.docx', 'version': 'v1',
                               'locator': {'paragraph': 1, 'page': None, 'char_start': 0, 'char_end': 10},
                               'quote': 'Thesis: Pe', 'supports': '臆造'}]}],
    'confidence': 'high', 'confidence_basis': '编造'})
ANS_BAD['unanswered'] = []
json.dump(ANS_BAD, open(os.path.join(DEMO, 'answers_bad.json'), 'w'), ensure_ascii=False, indent=2)
# no_evidence.json（q3 零召回，供引用审计 cross-check）
json.dump([{'question_id': 'q3', 'reason': 'no_evidence_candidate', 'searched': '9 readable / 11 total'}],
          open(os.path.join(DEMO, 'no_evidence.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 坏例 3：不确定性（no_evidence 无 missing/level 错/partial 无 missing/replay 缺/digest 不一致）----
UNC_BAD = json.loads(json.dumps(UNC))
by_q = {q['question_id']: q for q in UNC_BAD['questions']}
by_q['q3']['missing'] = []                          # 敢说没有但不说缺什么
by_q['q3']['uncertainty_level'] = 'low'             # 分级错
by_q['q4']['missing'] = []                          # partial 无 missing
by_q['q1']['searched_scope'] = ''                   # 范围缺
UNC_BAD['replay']['steps'] = []
UNC_BAD['replay']['script_versions'] = {}
UNC_BAD['replay']['corpus_digest'] = ''
UNC_BAD['replay_rerun'] = {'steps': [
    {'cmd': 'python3 scripts/kb_index_retrieval.py --corpus kb_corpus.json --out work',
     'actual_output_digest': 'f' * 64}]}            # 与首跑不一致（首跑无 digest 则 SKIP）
json.dump(UNC_BAD, open(os.path.join(DEMO, 'uncertainty_bad.json'), 'w'), ensure_ascii=False, indent=2)

# ---- 空输入 ----
json.dump({'files': [], 'questions': []}, open(os.path.join(DEMO, 'kb_corpus_empty.json'), 'w'))
json.dump({'corpus': [], 'answers': [], 'unanswered': [], 'conflicts': []},
          open(os.path.join(DEMO, 'answers_empty.json'), 'w'))
json.dump({'questions': [], 'replay': {}}, open(os.path.join(DEMO, 'uncertainty_empty.json'), 'w'))
with open(os.path.join(DEMO, 'broken.json'), 'w') as f:
    f.write('{not valid json')

print('demo written:', DEMO)
print('files:', len(FILES), 'questions:', len(QUESTIONS), 'answers:', len(ANSWERS['answers']),
      'unanswered:', len(ANSWERS['unanswered']))