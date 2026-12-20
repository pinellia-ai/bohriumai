#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""演示材料生成器（自造样例，非官方基准答案）。

生成 claim_evidence_audit 所需 claims.csv / evidence.csv / sections.json，
产物落**当前工作目录**（评测可 --work 隔离），不写包内目录。
场景：睡眠剥夺与记忆的论文——C1 主张证据齐全（clean）、C2 因果全称断言但证据
全为引用的观察研究（overclaim+citation_mismatch）、C3 假设当结论（hypothesis_as_fact）、
C4 引用他人观点（clean）、C5 全称优越性断言无证据（unsupported）；
一致性检查含承诺缺口与摘要-正文强度不一致（2 FAIL）。
用法：
    python3 make_demo.py
    python3 "$SKILL_DIR/scripts/claim_evidence_audit.py" claims.csv --evidence evidence.csv --sections sections.json --primary C1
    python3 "$SKILL_DIR/scripts/reconcile.py" counts.json
"""
import csv
import json
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（不写包内，防提交包污染）

FIELDS = ["claim_id", "claim_type", "strength", "quote", "locator", "evidence_ids", "primary"]

CLAIMS = [
    {"claim_id": "C1", "claim_type": "author_claim", "strength": "causal",
     "quote": "The treatment significantly improved memory scores compared to controls.",
     "locator": "Discussion para1", "evidence_ids": "E1;E2", "primary": "true"},
    {"claim_id": "C2", "claim_type": "author_claim", "strength": "causal",
     "quote": "This proves that sleep deprivation causes memory decline in all populations.",
     "locator": "Discussion para3", "evidence_ids": "E3", "primary": "false"},
    {"claim_id": "C3", "claim_type": "hypothesis", "strength": "causal",
     "quote": "If replicated, this would demonstrate a causal pathway.",
     "locator": "Discussion para4", "evidence_ids": "", "primary": "false"},
    {"claim_id": "C4", "claim_type": "cited_view", "strength": "correlational",
     "quote": "Prior work suggests an association between sleep and cognition [5].",
     "locator": "Introduction para2", "evidence_ids": "E4", "primary": "false"},
    {"claim_id": "C5", "claim_type": "author_claim", "strength": "comparative",
     "quote": "Our method outperforms all baselines across every dataset.",
     "locator": "Abstract", "evidence_ids": "", "primary": "false"},
]

EV_FIELDS = ["evidence_id", "source", "kind", "design", "quote", "locator"]

EVIDENCE = [
    {"evidence_id": "E1", "source": "this_study", "kind": "own_experiment",
     "design": "randomized_controlled",
     "quote": "RCT with 120 participants; between-group difference p<0.001", "locator": "Results para2"},
    {"evidence_id": "E2", "source": "this_study", "kind": "own_experiment",
     "design": "controlled",
     "quote": "Controlled for age, education; baseline equivalent", "locator": "Methods para3"},
    {"evidence_id": "E3", "source": "cited", "kind": "cited_result",
     "design": "observational",
     "quote": "Smith et al. reported correlation r=0.4 in shift workers", "locator": "Discussion para2"},
    {"evidence_id": "E4", "source": "cited", "kind": "cited_result",
     "design": "observational",
     "quote": "Meta-analysis of 15 observational studies", "locator": "Introduction para1"},
]

SECTIONS = {
    "intro_promises": ["memory intervention efficacy", "dose-response analysis"],
    "methods_delivered": ["memory intervention efficacy"],
    "abstract_conclusion": "Treatment improves memory significantly.",
    "body_conclusion": "Treatment improves memory under restricted conditions (young adults only).",
    "figure_refs": ["Fig.1", "Fig.2", "Table.1"],
    "text_figure_refs": ["Fig.1", "Fig.2"]
}


def main():
    with open(os.path.join(HERE, "claims.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader(); w.writerows(CLAIMS)
    with open(os.path.join(HERE, "evidence.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=EV_FIELDS)
        w.writeheader(); w.writerows(EVIDENCE)
    with open(os.path.join(HERE, "sections.json"), "w", encoding="utf-8") as fh:
        json.dump(SECTIONS, fh, ensure_ascii=False, indent=1)
    print("wrote claims.csv / evidence.csv / sections.json ->", HERE)
    print()
    print("复现（SKILL.md §实测 数字来源）：")
    print('  python3 "$SKILL_DIR/scripts/claim_evidence_audit.py" claims.csv --evidence evidence.csv --sections sections.json --primary C1')
    print('  python3 "$SKILL_DIR/scripts/reconcile.py" counts.json')
    print("  预期：C1 clean（本文 RCT 证据支持因果）；C2 overclaim+citation_mismatch；")
    print("        C3 hypothesis_as_fact；C5 unsupported；一致性 2 FAIL（承诺缺口+摘要-正文强度）")


if __name__ == "__main__":
    main()
