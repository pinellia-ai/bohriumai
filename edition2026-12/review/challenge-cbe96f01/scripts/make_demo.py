#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""演示材料生成器（自造样例，非官方基准答案）。

生成三器审计所需的 case.json + review.json（引用/数值/发现三份），
产物落**当前工作目录**（评测可 --work 隔离），不写包内目录。
用法：
    python3 make_demo.py              # 生成到当前目录
    cd out && python3 "$SKILL_DIR/scripts/make_demo.py"
"""
import json
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（不写包内，防提交包污染）

CASE = {
  "case_id": "case-cbe-demo-en",
  "paragraphs": [
    {"para": 1, "page": 1, "role": "abstract", "src": "The Na-layered oxide cathode achieved a capacity retention of 92% after 200 cycles [1], outperforming all reported counterparts [2].", "text": "The Na-layered oxide cathode achieved a capacity retention of 92% after 200 cycles [1], outperforming all reported counterparts [2]."},
    {"para": 2, "page": 1, "role": "body", "src": "As shown in Table 1, the capacity retention reached 88% after 200 cycles [3], which differs from the abstract value.", "text": "As shown in Table 1, the capacity retention reached 88% after 200 cycles [3], which differs from the abstract value."},
    {"para": 3, "page": 2, "role": "body", "src": "Sample size was n = 120 in the cycling test, while Table 2 lists n = 150 cells [3].", "text": "Sample size was n = 120 in the cycling test, while Table 2 lists n = 150 cells [3]."}
  ],
  "references": [
    {"ref_id": 1, "text": "Wang et al. Layered oxides for sodium-ion batteries. J Power Sources 2021.", "page": 3},
    {"ref_id": 2, "text": "Li et al. Comparative study of cathode materials. 2020.", "page": 3},
    {"ref_id": 3, "text": "Zhang et al. Cycling performance report. 2022.", "page": 3}
  ],
  "cited_texts": {
    "1": "Wang et al. reported a retention of 93% after 100 cycles, which correlates with cycling stability.",
    "2": "Li et al. compared reversible capacities of several cathode materials.",
    "3": "Zhang et al. Table data: capacity retention of 88% after 200 cycles."
  },
  "tables": [
    {"table_id": "T1", "caption": "Cycling performance", "page": 2, "rows": [["retention after 200 cycles", "88%"], ["initial capacity", "142 mAh/g"]]},
    {"table_id": "T2", "caption": "Cell statistics", "page": 2, "rows": [["cells tested", "n = 150"], ["failures", "3"]]}
  ]
}

REVIEW_CITE = {
  "citation_inventory": {"in_text_total": 4, "matched": 3, "orphans": 0, "unreferenced": 0},
  "verifications": [
    {"cite_id": "c1", "loc": {"page": 1, "paragraph": 1}, "claim": "capacity retention of 92% after 200 cycles",
     "ref": "1", "verdict": "not_supported", "evidence_quote": "retention of 93% after 100 cycles",
     "comparison": "cited text: 93% after 100 cycles vs claim 92% after 200 cycles; both number and cycle count mismatch",
     "suggestion": "Re-check the source for retention value and cycle count", "missing_reason": None},
    {"cite_id": "c2", "loc": {"page": 1, "paragraph": 1}, "claim": "outperforming all reported counterparts",
     "ref": "2", "verdict": "partially_supported", "evidence_quote": "compared reversible capacities of several cathode materials",
     "comparison": "cited text is a comparative study; the universal-scope claim exceeds the cited scope",
     "suggestion": "Narrow the claim or add direct benchmark", "missing_reason": None},
    {"cite_id": "c3", "loc": {"page": 1, "paragraph": 2}, "claim": "capacity retention reached 88% after 200 cycles",
     "ref": "3", "verdict": "fully_supported", "evidence_quote": "capacity retention of 88% after 200 cycles",
     "comparison": "value and cycle count verbatim match", "suggestion": "", "missing_reason": None},
    {"cite_id": "c4", "loc": {"page": 2, "paragraph": 3}, "claim": "n = 120 in the cycling test",
     "ref": "3", "verdict": "not_supported", "evidence_quote": "capacity retention of 88% after 200 cycles",
     "comparison": "cited text has no sample-size statement; Table 2 lists n = 150",
     "suggestion": "Correct n or cite the actual sample-size source", "missing_reason": None}
  ]
}

REVIEW_NUM = {
  "numeric_audit": [
    {"loc_pair": ["para1(abstract)", "table:T1"], "metric": "capacity retention",
     "detail": "92% vs 88% after 200 cycles", "severity": "major"},
    {"loc_pair": ["para3(body)", "table:T2"], "metric": "sample size",
     "detail": "n = 120 vs n = 150", "severity": "major"}
  ]
}

REVIEW_FIND = {
  "findings": [
    {"finding_id": "f1", "category": "fact_verification", "severity": "major", "kind": "factual_error",
     "status": "confirmed", "loc": {"page": 1, "paragraph": 1},
     "evidence_quote": "achieved a capacity retention of 92% after 200 cycles",
     "basis": "abstract 92% conflicts with Table 1 88% for the same metric and cycle count",
     "suggestion": "Align the abstract with Table 1 or clarify the differing conditions", "review_reason": None},
    {"finding_id": "f2", "category": "citation_support", "severity": "major", "kind": "insufficient_evidence",
     "status": "confirmed", "loc": {"page": 1, "paragraph": 1},
     "evidence_quote": "outperforming all reported counterparts",
     "basis": "universal claim exceeds the comparative-study citation scope",
     "suggestion": "Narrow to 'several reported counterparts'", "review_reason": None},
    {"finding_id": "f3", "category": "statistical_reporting", "severity": "minor", "kind": "normative_issue",
     "status": "needs_review", "loc": {"page": 2, "paragraph": 3},
     "evidence_quote": "Sample size was n = 120 in the cycling test",
     "basis": "text n = 120 vs Table 2 n = 150; raw data needed to decide which is correct",
     "suggestion": "Verify against the lab record", "review_reason": "requires raw data to confirm"}
  ],
  "deliverables": {"findings": "findings.json", "raw_outputs": ["support_audit.csv", "numeric_audit.csv"],
                   "run_log": "run_log.md", "scoring_sheet": "scoring_sheet.csv"},
  "scoring_sheet": [{"item": "findings", "correctness": 1.0, "completeness": 1.0, "reproducibility": 1.0,
                     "checked_by": "script:finding_severity_audit"}]
}


def main():
    for name, obj in [("case.json", CASE), ("review_cite.json", REVIEW_CITE),
                      ("review_numeric.json", REVIEW_NUM), ("review_find.json", REVIEW_FIND)]:
        p = os.path.join(HERE, name)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
        print("wrote", p)
    print()
    print("复现三器（SKILL.md §8 数字来源）：")
    print('  python3 "$SKILL_DIR/scripts/citation_support_audit.py" --case case.json --review review_cite.json --out out_cite/')
    print('  python3 "$SKILL_DIR/scripts/numeric_consistency_audit.py" --case case.json --review review_numeric.json --out out_num/')
    print('  python3 "$SKILL_DIR/scripts/finding_severity_audit.py" --case case.json --review review_find.json --out out_find/ --deliverables-dir deliv/')


if __name__ == "__main__":
    main()
