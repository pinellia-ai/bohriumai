#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""演示材料生成器（自造样例，非官方基准答案）。

生成三器审计所需的 case.json + review.json（正例）与三份坏例
（协议/筛选/质量各一份，独立 review 文件，互不联动），
产物落**当前工作目录**（评测可 --work 隔离），不写包内目录。
用法：
    python3 make_demo.py              # 生成到当前目录
    cd out && python3 "$SKILL_DIR/scripts/make_demo.py"
"""
import copy
import json
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（不写包内，防提交包污染）

CASE = json.loads(r'''{
 "case_id": "case-51977-demo",
 "question": "Do SGLT2 inhibitors improve cardiovascular outcomes in HFrEF?",
 "searches": [
  {
   "search_id": "S1",
   "database": "PubMed",
   "fields": "Title/Abstract",
   "query": "(sodium-glucose cotransporter 2 inhibitors) AND (heart failure with reduced ejection fraction) AND (cardiovascular outcomes)",
   "intent": "主检索：药-人群-结局三概念布尔 AND",
   "date_range": "2015-01-01/2024-12-31",
   "language": "en",
   "frozen": true,
   "version": "v1"
  },
  {
   "search_id": "S2",
   "database": "Embase",
   "fields": "Title/Abstract/Keywords",
   "query": "dapagliflozin OR empagliflozin AND 'heart failure' AND 'major adverse cardiac events'",
   "intent": "补充检索：药物同义词扩展",
   "date_range": "2015-01-01/2024-12-31",
   "language": "en",
   "frozen": true,
   "version": "v1"
  }
 ],
 "criteria": [
  {
   "criterion_id": "I1",
   "kind": "inclusion",
   "text": "RCT in adults with HFrEF (EF<=40%)"
  },
  {
   "criterion_id": "I2",
   "kind": "inclusion",
   "text": "reports cardiovascular outcomes (MACE or HF hospitalization)"
  },
  {
   "criterion_id": "I3",
   "kind": "inclusion",
   "text": "SGLT2i arm vs placebo/standard care"
  },
  {
   "criterion_id": "E1",
   "kind": "exclusion",
   "text": "preprint without peer-reviewed publication"
  },
  {
   "criterion_id": "E2",
   "kind": "exclusion",
   "text": "HFpEF population (EF>40%)"
  },
  {
   "criterion_id": "E3",
   "kind": "exclusion",
   "text": "no full text available"
  },
  {
   "criterion_id": "E4",
   "kind": "exclusion",
   "text": "duplicate publication of same cohort"
  }
 ],
 "protocol_version": "v1",
 "frozen_at": "2024-11-01",
 "records": [
  {
   "record_id": "r01",
   "source_id": "s01",
   "title": "Dapagliflozin and cardiovascular outcomes in HFrEF",
   "year": 2019,
   "doi": "10.1/dapa-hfref",
   "fulltext": "Design: randomized, double-blind, placebo-controlled trial; Randomization 1:1 with 4744 participants; Placebo-controlled with matching comparator; Cox proportional hazards model; central adjudication of MACE HR 0.74 (95% CI 0.65-0.85) for MACE versus placebo"
  },
  {
   "record_id": "r02",
   "source_id": "s02",
   "title": "Empagliflozin outcome trial in HFrEF",
   "year": 2020,
   "doi": "10.1/empa-hfref",
   "fulltext": "Design: multicenter randomized placebo-controlled; 3730 patients randomized; placebo-matched groups; prespecified Cox model with covariates; independent event committee 26% reduction in composite cardiovascular outcome"
  },
  {
   "record_id": "r03",
   "source_id": "s03",
   "title": "SGLT2i meta-analysis of MACE",
   "year": 2021,
   "doi": "10.1/meta-mace"
  },
  {
   "record_id": "r04",
   "source_id": "s04",
   "title": "Empagliflozin in HFpEF patients",
   "year": 2020,
   "doi": "10.1/empa-hfpef"
  },
  {
   "record_id": "r05",
   "source_id": "s05",
   "title": "Sotagliflozin preprint medRxiv",
   "year": 2022,
   "doi": "10.1/sota-preprint"
  },
  {
   "record_id": "r06",
   "source_id": "s05",
   "title": "Sotagliflozin peer-reviewed version",
   "year": 2023,
   "doi": "10.1/sota-preprint",
   "fulltext": "Design: double-blind RCT design; 10491 participants; placebo comparator; Cox regression; blinded adjudication board reduced total MACE events in HFrEF"
  },
  {
   "record_id": "r07",
   "source_id": "s07",
   "title": "SGLT2i renal outcomes substudy",
   "year": 2021,
   "doi": "10.1/renal-sub"
  },
  {
   "record_id": "r08",
   "source_id": "s08",
   "title": "Dapagliflozin kidney trial",
   "year": 2019,
   "doi": "10.1/dapa-kidney"
  },
  {
   "record_id": "r09",
   "source_id": "s09",
   "title": "SGLT2i in HFpEF population",
   "year": 2022,
   "doi": "10.1/hfpef-pop"
  },
  {
   "record_id": "r10",
   "source_id": "s01",
   "title": "Dapagliflozin duplicate export",
   "year": 2019,
   "doi": "10.1/dapa-hfref"
  }
 ],
 "sources": {
  "s01": {
   "title": "Dapagliflozin and cardiovascular outcomes in HFrEF",
   "year": 2019,
   "doi": "10.1/dapa-hfref",
   "quotes": {
    "Results para2": "HR 0.74 (95% CI 0.65-0.85) for MACE versus placebo"
   }
  },
  "s02": {
   "title": "Empagliflozin outcome trial in HFrEF",
   "year": 2020,
   "doi": "10.1/empa-hfref",
   "quotes": {
    "Results para3": "26% reduction in composite cardiovascular outcome"
   }
  },
  "s05": {
   "title": "Sotagliflozin peer-reviewed version",
   "year": 2023,
   "doi": "10.1/sota-preprint",
   "quotes": {
    "Results para1": "reduced total MACE events in HFrEF"
   }
  },
  "s03": {
   "title": "SGLT2i meta-analysis of MACE",
   "year": 2021,
   "doi": "10.1/meta-mace",
   "quotes": {
    "Discussion para2": "pooled RR 0.80 across 12 trials"
   }
  }
 },
 "output_contract": {
  "result.json": {
   "required": [
    "case_id",
    "status"
   ]
  }
 }
}''')

REVIEW = json.loads(r'''{
  "protocol": {
    "question_structure": {
      "population": "adults with HFrEF (EF<=40%)",
      "intervention": "SGLT2 inhibitors (dapagliflozin/empagliflozin/sotagliflozin)",
      "comparison": "placebo or standard care",
      "outcome": "cardiovascular outcomes (MACE, HF hospitalization)"
    },
    "search_log": [
      {
        "source": "PubMed",
        "fields": "Title/Abstract",
        "query": "(sodium-glucose cotransporter 2 inhibitors) AND (heart failure, reduced ejection fraction) AND (cardiovascular outcomes)",
        "synonyms": [
          "SGLT2i",
          "dapagliflozin",
          "empagliflozin"
        ],
        "time_range": "2015-01-01/2024-12-31",
        "language": "en",
        "intent": "主检索：药-人群-结局三概念布尔 AND"
      },
      {
        "source": "Embase",
        "fields": "Title/Abstract/Keywords",
        "query": "dapagliflozin OR empagliflozin AND 'heart failure' AND 'major adverse cardiac events'",
        "synonyms": [
          "SGLT2 inhibitor"
        ],
        "time_range": "2015-01-01/2024-12-31",
        "language": "en",
        "intent": "补充检索：药物同义词扩展"
      }
    ],
    "criteria": [
      {
        "id": "I1",
        "kind": "inclusion",
        "rule": "RCT in adults with HFrEF (EF<=40%)",
        "priority": 1
      },
      {
        "id": "I2",
        "kind": "inclusion",
        "rule": "reports cardiovascular outcomes (MACE or HF hospitalization)",
        "priority": 2
      },
      {
        "id": "I3",
        "kind": "inclusion",
        "rule": "SGLT2i arm vs placebo/standard care",
        "priority": 2
      },
      {
        "id": "E1",
        "kind": "exclusion",
        "rule": "preprint without peer-reviewed publication",
        "priority": 1
      },
      {
        "id": "E2",
        "kind": "exclusion",
        "rule": "HFpEF population (EF>40%)",
        "priority": 1
      },
      {
        "id": "E3",
        "kind": "exclusion",
        "rule": "no full text available",
        "priority": 2
      },
      {
        "id": "E4",
        "kind": "exclusion",
        "rule": "duplicate publication of same cohort",
        "priority": 2
      }
    ],
    "criteria_version": "v1",
    "frozen_before_screening": true,
    "version": "v1"
  },
  "screening_log": [
    {
      "paper": "r01",
      "round": "title",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "A"
    },
    {
      "paper": "r02",
      "round": "title",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "A"
    },
    {
      "paper": "r03",
      "round": "title",
      "decision": "included",
      "criteria": "I2",
      "criteria_secondary": [],
      "judged_by": "A"
    },
    {
      "paper": "r04",
      "round": "title",
      "decision": "excluded",
      "criteria": "E2",
      "reason": "HFpEF population",
      "criteria_secondary": [],
      "judged_by": "A"
    },
    {
      "paper": "r05",
      "round": "title",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "B"
    },
    {
      "paper": "r06",
      "round": "title",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "B"
    },
    {
      "paper": "r07",
      "round": "title",
      "decision": "excluded",
      "criteria": "I2",
      "reason": "renal outcomes only, no cardiovascular endpoint",
      "criteria_secondary": [],
      "judged_by": "B"
    },
    {
      "paper": "r08",
      "round": "title",
      "decision": "excluded",
      "criteria": "I2",
      "reason": "kidney trial, no MACE endpoint",
      "criteria_secondary": [],
      "judged_by": "B"
    },
    {
      "paper": "r09",
      "round": "title",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "A"
    },
    {
      "paper": "r01",
      "round": "fulltext",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "A",
      "basis_loc": {
        "source_id": "s01",
        "locator": "Results para2",
        "quote": "HR 0.74 (95% CI 0.65-0.85) for MACE versus placebo"
      }
    },
    {
      "paper": "r02",
      "round": "fulltext",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "A",
      "basis_loc": {
        "source_id": "s02",
        "locator": "Results para3",
        "quote": "26% reduction in composite cardiovascular outcome"
      }
    },
    {
      "paper": "r03",
      "round": "fulltext",
      "decision": "excluded",
      "criteria": "I1",
      "reason": "meta-analysis, not a primary RCT",
      "criteria_secondary": [],
      "judged_by": "A"
    },
    {
      "paper": "r05",
      "round": "fulltext",
      "decision": "excluded",
      "criteria": "E1",
      "reason": "preprint only at screening date",
      "criteria_secondary": [],
      "judged_by": "B"
    },
    {
      "paper": "r06",
      "round": "fulltext",
      "decision": "included",
      "criteria": "I1",
      "criteria_secondary": [],
      "judged_by": "B",
      "basis_loc": {
        "source_id": "s05",
        "locator": "Results para1",
        "quote": "reduced total MACE events in HFrEF"
      }
    },
    {
      "paper": "r09",
      "round": "fulltext",
      "decision": "excluded",
      "criteria": "E2",
      "reason": "HFpEF population per full text",
      "criteria_secondary": [],
      "judged_by": "B"
    }
  ],
  "prisma_counts": {
    "identified": 10,
    "deduped": 9,
    "title_screened_in": 6,
    "fulltext_in": 3,
    "included": 3,
    "reconciled": true
  },
  "dedup_log": [
    {
      "kept": "r01",
      "merged": [
        "r10"
      ],
      "same_doi": "10.1/dapa-hfref"
    }
  ],
  "quality": [
    {
      "paper": "r01",
      "grades": {
        "design": "high",
        "sample": "high",
        "control": "high",
        "statistics": "high",
        "bias": "high"
      },
      "basis": {
        "design": {
          "quote": "randomized, double-blind, placebo-controlled trial",
          "loc": "Methods para1"
        },
        "sample": {
          "quote": "4744 participants",
          "loc": "Methods para1"
        },
        "control": {
          "quote": "Placebo-controlled with matching comparator",
          "loc": "Methods para1"
        },
        "statistics": {
          "quote": "Cox proportional hazards model",
          "loc": "Methods para1"
        },
        "bias": {
          "quote": "central adjudication of MACE",
          "loc": "Methods para1"
        }
      },
      "overall": "high",
      "overall_rule": "all five dimensions high -> high",
      "influence_on_synthesis": "high quality -> claim t1 graded supported with direct RCT evidence"
    },
    {
      "paper": "r02",
      "grades": {
        "design": "high",
        "sample": "high",
        "control": "high",
        "statistics": "high",
        "bias": "high"
      },
      "basis": {
        "design": {
          "quote": "multicenter randomized placebo-controlled",
          "loc": "Methods para1"
        },
        "sample": {
          "quote": "3730 patients randomized",
          "loc": "Methods para1"
        },
        "control": {
          "quote": "placebo-matched groups",
          "loc": "Methods para1"
        },
        "statistics": {
          "quote": "prespecified Cox model with covariates",
          "loc": "Methods para1"
        },
        "bias": {
          "quote": "independent event committee",
          "loc": "Methods para1"
        }
      },
      "overall": "high",
      "overall_rule": "all five dimensions high -> high",
      "influence_on_synthesis": "high quality -> claim t1 graded supported with direct RCT evidence"
    },
    {
      "paper": "r06",
      "grades": {
        "design": "high",
        "sample": "high",
        "control": "high",
        "statistics": "high",
        "bias": "high"
      },
      "basis": {
        "design": {
          "quote": "double-blind RCT design",
          "loc": "Methods para1"
        },
        "sample": {
          "quote": "10491 participants",
          "loc": "Methods para1"
        },
        "control": {
          "quote": "placebo comparator",
          "loc": "Methods para1"
        },
        "statistics": {
          "quote": "Cox regression",
          "loc": "Methods para1"
        },
        "bias": {
          "quote": "blinded adjudication board",
          "loc": "Methods para1"
        }
      },
      "overall": "high",
      "overall_rule": "all five dimensions high -> high",
      "influence_on_synthesis": "high quality -> claim t1 graded supported with direct RCT evidence"
    }
  ],
  "evidence_table": [
    {
      "paper": "r01",
      "loc": "Results para2",
      "quote": "HR 0.74 (95% CI 0.65-0.85) for MACE versus placebo",
      "outcome": "MACE",
      "effect": "HR 0.74",
      "direction": "benefit",
      "population": "HFrEF",
      "design": "randomized placebo-controlled",
      "n": 4744,
      "key_result": "HR 0.74 (95% CI 0.65-0.85) for MACE versus placebo",
      "conditions": "HFrEF EF<=40%, standard background therapy",
      "quality": "high"
    },
    {
      "paper": "r02",
      "loc": "Results para3",
      "quote": "26% reduction in composite cardiovascular outcome",
      "outcome": "MACE",
      "effect": "RR 0.74",
      "direction": "benefit",
      "population": "HFrEF",
      "design": "randomized placebo-controlled",
      "n": 3730,
      "key_result": "26% reduction in composite cardiovascular outcome",
      "conditions": "HFrEF EF<=40%, standard background therapy",
      "quality": "high"
    },
    {
      "paper": "r06",
      "loc": "Results para1",
      "quote": "reduced total MACE events in HFrEF",
      "outcome": "MACE",
      "effect": "HR reported",
      "direction": "benefit",
      "population": "HFrEF",
      "design": "randomized placebo-controlled",
      "n": 10491,
      "key_result": "reduced total MACE events in HFrEF",
      "conditions": "HFrEF EF<=40%, standard background therapy",
      "quality": "high"
    }
  ],
  "synthesis": {
    "claims": [
      {
        "claim_id": "t1",
        "text": "SGLT2i reduce MACE in HFrEF versus placebo",
        "evidence_ids": [
          "r01",
          "r02",
          "r06"
        ],
        "verdict": "supported",
        "loc": "Results para2/para3 + Results para1"
      }
    ],
    "themes": [
      {
        "topic": "MACE reduction consistency across trials",
        "verdict": "consistent",
        "papers": [
          "r01",
          "r02",
          "r06"
        ],
        "layer": "material_fact"
      },
      {
        "topic": "effect magnitude comparison",
        "verdict": "consistent",
        "papers": [
          "r01",
          "r02"
        ],
        "layer": "inference",
        "inference_basis": "HR 0.74 and 26% reduction agree in direction and magnitude"
      },
      {
        "topic": "safety profile in HFrEF",
        "verdict": "partial",
        "papers": [
          "r06"
        ],
        "layer": "undetermined",
        "undetermined_reason": "single-trial evidence, pooled safety analysis not reported",
        "missing": "pooled safety analysis not reported in included corpus"
      }
    ],
    "gaps": [
      {
        "gap": "MACE outcomes for HFpEF population",
        "basis": "included studies all cover HFrEF (EF<=40%); HFpEF records r04/r09 excluded under E2, none of the included studies covers EF>40%",
        "bounded_proposal": "Prospective search: SGLT2i x HFpEF (EF>40%) x MACE endpoint in PubMed/Embase 2019-2025",
        "constraints": [
          "adult HFpEF",
          "MACE primary endpoint",
          "RCT preferred",
          "en"
        ],
        "layer": "search_gap"
      }
    ],
    "conflicts": []
  },
  "replay": {
    "corpus_digest": "sha256:demo-51977-corpus-v1",
    "protocol_version": "v1"
  }
}''')

# ---------------------------------------------------------------
# 坏例构造：每器独立打补丁，blocking 数与 SKILL.md §8 声明严格一致
# ---------------------------------------------------------------

def bad_protocol(base):
    """协议器坏例（blocking=7）：
    1  pico_missing:outcome          — PICO 缺 outcome 要素
    2  query_no_boolean_or_synonyms  — 检索式退化成关键词串
    3  search_intent_missing         — 检索式无意图说明
    4  protocol_not_frozen           — 标准未先于筛选冻结
    5  change_without_rejudge        — 标准变更未重判受影响项
    6  change_reason_missing         — 标准变更无原因
    7  screening_criteria_unknown    — 筛选引用幻影标准号 E99
    """
    rv = copy.deepcopy(base)
    p = rv['protocol']
    del p['question_structure']['outcome']
    p['search_log'][0]['query'] = 'sodium-glucose cotransporter 2 inhibitors heart failure'
    p['search_log'][0]['synonyms'] = []
    del p['search_log'][0]['intent']
    p['frozen_before_screening'] = False
    p['criteria_changes'] = [{'from_version': 'v1', 'to_version': 'v2',
                              'rejudged_records': []}]
    rv['screening_log'].append({'paper': 'r03', 'round': 'title',
                                'decision': 'excluded', 'criteria': 'E99',
                                'reason': 'phantom criterion demo',
                                'judged_by': 'A'})
    return rv


def bad_screening(base):
    """筛选器坏例（blocking=8）：
    1  prisma_count_mismatch:identified  reported=12 vs recount=10
    2  prisma_count_mismatch:included    reported=5 vs recount=3
    3  fulltext_round_not_conserved:[r09]（删 r09 全文轮行）
    4  title_in_without_fulltext_round:[r09]（同上联动，题录纳入漏全文轮）
    5  dedup_without_identity:r01/r08    DOI 与标题均不同
    6  exclusion_without_criteria        r03 全文轮排除不引标准号
    7  exclusion_without_reason          r03 全文轮排除无理由
    8  judged_by_missing                 r06 题录轮判定人缺失
    （prisma_counts.deduped 同步改 8：merged 集合变 {r10,r08}，recount=10-2=8，
      声明与重算一致 → 不产生多余 mismatch）
    """
    rv = copy.deepcopy(base)
    rv['prisma_counts']['identified'] = 12
    rv['prisma_counts']['included'] = 5
    rv['prisma_counts']['deduped'] = 8
    rv['screening_log'] = [s for s in rv['screening_log']
                           if not (s['paper'] == 'r09' and s['round'] == 'fulltext')]
    rv['dedup_log'].append({'kept': 'r01', 'merged': ['r08'], 'same_doi': None})
    for s in rv['screening_log']:
        if s['paper'] == 'r03' and s['round'] == 'fulltext':
            del s['criteria']
            del s['reason']
        if s['paper'] == 'r06' and s['round'] == 'title':
            del s['judged_by']
    return rv


def bad_quality(base):
    """质量器坏例（blocking=9）：
    1  quality_missing_for_included:r02   纳入研究漏评
    2  basis_not_in_fulltext:design       r01 维度依据非逐字
    3  overall_rule_missing               r01 无总体等级推导规则
    4  key_result_numbers_not_in_source   r06 证据数字 0.99 原文无据
    5  theme_without_papers               论断无证据回链
    6  gap_from_search_failure            空白来自"没检索到"
    7  bounded_proposal_missing           提案无界
    8  constraints_missing                提案无约束
    9  corpus_digest_missing              复跑身份 digest 缺失
    """
    rv = copy.deepcopy(base)
    rv['quality'] = [q for q in rv['quality'] if q['paper'] != 'r02']
    r01 = rv['quality'][0]
    r01['basis']['design']['quote'] = 'blinded design as described'
    del r01['overall_rule']
    rv['evidence_table'][2]['key_result'] = \
        'reduced total MACE events in HFrEF, HR 0.99'
    rv['synthesis']['themes'].append({'topic': 'unanchored claim demo',
                                      'verdict': 'consistent', 'papers': [],
                                      'layer': 'material_fact'})
    g = rv['synthesis']['gaps'][0]
    g['basis'] = 'no results were found for HFpEF MACE outcomes'
    del g['bounded_proposal']
    del g['constraints']
    rv['replay']['corpus_digest'] = ''
    return rv


def main():
    files = [("case.json", CASE), ("review.json", REVIEW),
             ("review_bad_p.json", bad_protocol(REVIEW)),
             ("review_bad_s.json", bad_screening(REVIEW)),
             ("review_bad_q.json", bad_quality(REVIEW))]
    for name, obj in files:
        p = os.path.join(HERE, name)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
        print("wrote", p)
    print()
    print("复现三器（SKILL.md §8 数字来源）：")
    print('  # 正例：三器全 PASS（rc=0）')
    print('  python3 "$SKILL_DIR/scripts/search_protocol_audit.py" --case case.json --review review.json --out out_p/')
    print('  python3 "$SKILL_DIR/scripts/screening_prisma_audit.py" --case case.json --review review.json --out out_s/')
    print('  python3 "$SKILL_DIR/scripts/quality_synthesis_audit.py" --case case.json --review review.json --out out_q/')
    print('  # 坏例：blocking=7 / 8 / 9，全部 rc=1')
    print('  python3 "$SKILL_DIR/scripts/search_protocol_audit.py" --case case.json --review review_bad_p.json --out out_bp/')
    print('  python3 "$SKILL_DIR/scripts/screening_prisma_audit.py" --case case.json --review review_bad_s.json --out out_bs/')
    print('  python3 "$SKILL_DIR/scripts/quality_synthesis_audit.py" --case case.json --review review_bad_q.json --out out_bq/')
    print('  # 空输入 rc=1；坏 JSON rc=2（三器一致）')


if __name__ == "__main__":
    main()
