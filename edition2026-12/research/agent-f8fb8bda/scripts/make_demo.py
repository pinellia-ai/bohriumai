#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""演示材料生成器（自造样例，非官方基准答案）。

生成三器审计所需的三份输入（正例）+ 三份坏例（各器独立，互不联动）：
  plan.json / trace.json / synthesis.json（正例）
  plan_bad.json / trace_bad.json / synthesis_bad.json（坏例）
产物落**当前工作目录**（评测可 --work 隔离），不写包内目录。
用法：
    python3 make_demo.py              # 生成到当前目录
    cd out && python3 "$SKILL_DIR/scripts/make_demo.py"
"""
import copy
import json
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（不写包内，防提交包污染）

PLAN = json.loads(r'''{
  "research_question": "Which solid electrolyte composition maximizes ionic conductivity while retaining interface stability in all-solid-state lithium batteries?",
  "subquestions": [
    {
      "subq_id": "s1",
      "text": "Which sulfide-based solid electrolyte compositions report room-temperature ionic conductivity above 1 mS/cm?",
      "depends": [],
      "aspect": "object",
      "search_terms": ["sulfide electrolyte", "ionic conductivity", "argyrodite", "Li6PS5Cl"],
      "source_scope": ["journal"],
      "stop_condition": "stop when >=5 compositions with measured conductivity above 1 mS/cm are collected from peer-reviewed journals",
      "deliverable": "composition-conductivity table",
      "parallel_group": "g1"
    },
    {
      "subq_id": "s2",
      "text": "How do oxide electrolyte interfaces with lithium metal evolve during cycling, and which interface coatings suppress decomposition?",
      "depends": [],
      "aspect": "mechanism",
      "search_terms": ["garnet electrolyte interface", "Li metal dendrite", "interface coating"],
      "source_scope": ["journal", "conference"],
      "stop_condition": "stop when >=4 interface-evolution studies with explicit cycling data are retrieved",
      "deliverable": "interface degradation mechanism map",
      "parallel_group": "g1"
    },
    {
      "subq_id": "s3",
      "text": "Which electrochemical measurement protocols are used to quantify interface stability windows in 2020-2024 studies?",
      "depends": [],
      "aspect": "method",
      "search_terms": ["electrochemical window", "EIS protocol", "cycling protocol"],
      "source_scope": ["journal"],
      "stop_condition": "stop when >=3 protocols with reproducible measurement parameters are identified",
      "deliverable": "protocol comparison list",
      "parallel_group": "g2"
    },
    {
      "subq_id": "s4",
      "text": "How do reported conductivity values for sulfide electrolytes differ between 2018-2020 and 2021-2024 study cohorts?",
      "depends": ["s1"],
      "aspect": "timerange",
      "search_terms": ["sulfide electrolyte conductivity trend"],
      "source_scope": ["journal"],
      "stop_condition": "stop when both time cohorts contain >=3 comparable measurements",
      "deliverable": "year-cohort comparison",
      "parallel_group": ""
    },
    {
      "subq_id": "s5",
      "text": "Do sulfide and oxide electrolyte families differ in cycle-life outcomes under identical test conditions?",
      "depends": ["s1", "s2"],
      "aspect": "comparison",
      "search_terms": ["sulfide vs oxide cycle life"],
      "source_scope": ["journal"],
      "stop_condition": "stop when >=3 head-to-head comparisons under matched conditions are found",
      "deliverable": "family comparison table",
      "parallel_group": ""
    },
    {
      "subq_id": "s6",
      "text": "What minimum evidence quality (sample size, cycle count, cell format) is required before ranking candidate compositions?",
      "depends": ["s3"],
      "aspect": "evidence_requirement",
      "search_terms": ["cell format", "cycle count threshold", "test validity"],
      "source_scope": ["journal"],
      "stop_condition": "stop when >=3 studies justify evidence thresholds explicitly",
      "deliverable": "evidence quality checklist",
      "parallel_group": ""
    }
  ],
  "protocol": {
    "frozen_before_run": true,
    "inclusion": ["peer-reviewed journal or conference proceedings", "reports measured conductivity or cycling data", "lithium battery solid electrolyte"],
    "exclusion": ["preprint without peer review", "simulation-only studies without experimental data", "records lacking full text"],
    "search_log": [
      {"query": "sulfide solid electrolyte ionic conductivity", "source": "PubMed", "hits": 4, "kept": 3},
      {"query": "garnet Li interface cycling", "source": "Embase", "hits": 3, "kept": 2},
      {"query": "solid electrolyte measurement protocol", "source": "PubMed", "hits": 3, "kept": 3},
      {"query": "solid electrolyte cycle life comparison", "source": "Embase", "hits": 2, "kept": 2}
    ]
  }
}
''')
TRACE = json.loads(r'''{
  "sources": [
    {"source_id": "s01", "title": "Argyrodite Li6PS5Cl conductivity study", "records": ["r01", "r02"]},
    {"source_id": "s02", "title": "Garnet interface cycling analysis", "records": ["r03", "r04"]},
    {"source_id": "s03", "title": "Electrochemical window protocols 2021", "records": ["r05"]},
    {"source_id": "s04", "title": "Sulfide conductivity benchmark 2019", "records": ["r06"]},
    {"source_id": "s05", "title": "Oxide vs sulfide cycle-life comparison", "records": ["r07", "r08"]},
    {"source_id": "s06", "title": "Cell format validity criteria", "records": ["r09"]},
    {"source_id": "s07", "title": "Interface coating review", "records": ["r10"]},
    {"source_id": "s08", "title": "Conductivity trend cohort 2021-2024", "records": []},
    {"source_id": "s09", "title": "Li dendrite suppression dataset", "records": []}
  ],
  "records": [
    {"record_id": "r01", "source_id": "s01", "year": 2022, "kind": "journal",
     "text": "The argyrodite Li6PS5Cl pellet achieved an ionic conductivity of 3.2 mS/cm at room temperature with activation energy 0.35 eV measured by EIS."},
    {"record_id": "r02", "source_id": "s01", "year": 2023, "kind": "journal",
     "text": "Halide-substituted argyrodite reached 2.1 mS/cm conductivity while lowering moisture sensitivity during pellet processing."},
    {"record_id": "r03", "source_id": "s02", "year": 2021, "kind": "journal",
     "text": "Garnet Li7La3Zr2O12 interface with lithium metal developed interphase layers after 200 cycles; an alumina coating suppressed decomposition and reduced impedance growth by 40 percent."},
    {"record_id": "r04", "source_id": "s02", "year": 2023, "kind": "journal",
     "text": "Carbon-containing interlayers at the garnet interface reduced dendrite initiation in symmetric cells over 500 cycles at 0.5 mA/cm2."},
    {"record_id": "r05", "source_id": "s03", "year": 2021, "kind": "journal",
     "text": "Protocol comparison: linear sweep voltammetry with 0.1 mV/s scan rate and EIS at open circuit gave a stability window of 4.2 V for sulfide electrolytes."},
    {"record_id": "r06", "source_id": "s04", "year": 2019, "kind": "journal",
     "text": "Benchmark sulfide glass-ceramic reported 1.4 mS/cm conductivity in 2019 using cold-pressed pellets without annealing."},
    {"record_id": "r07", "source_id": "s05", "year": 2022, "kind": "journal",
     "text": "Under identical coin-cell conditions, sulfide cells retained 82 percent capacity after 300 cycles while oxide cells retained 74 percent."},
    {"record_id": "r08", "source_id": "s05", "year": 2024, "kind": "journal",
     "text": "Stack-pressure matched pouch cells showed sulfide 78 percent versus oxide 71 percent retention after 300 cycles."},
    {"record_id": "r09", "source_id": "s06", "year": 2023, "kind": "journal",
     "text": "Validity criteria: at least 5 cells per condition, cycle count above 200, and reported stack pressure are required before ranking compositions."},
    {"record_id": "r10", "source_id": "s07", "year": 2024, "kind": "journal",
     "text": "Coating review: alumina and lithium niobate coatings both suppress interphase growth, with niobate giving lower interfacial resistance of 18 ohm-cm2."}
  ],
  "steps": [
    {"step_id": "st1", "subq_id": "s1", "action": "retrieval",
     "inputs": {"query": "sulfide electrolyte ionic conductivity", "source_scope": ["journal"]},
     "outputs": ["r01", "r02", "r06"], "status": "ok",
     "return_digest": "sha256:a1b2c3d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeff"},
    {"step_id": "st2", "subq_id": "s2", "action": "retrieval",
     "inputs": {"query": "garnet interface cycling", "source_scope": ["journal", "conference"]},
     "outputs": ["r03", "r04", "r10"], "status": "ok",
     "return_digest": "sha256:b2c3d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeffa1"},
    {"step_id": "st3", "subq_id": "s3", "action": "retrieval",
     "inputs": {"query": "electrochemical window protocol", "source_scope": ["journal"]},
     "outputs": ["r05"], "status": "ok",
     "return_digest": "sha256:c3d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeffa1b2"},
    {"step_id": "st4", "subq_id": "s4", "action": "compute",
     "inputs": {"operation": "cohort split", "basis": "r01/r02 vs r06"},
     "outputs": ["r01", "r02", "r06"], "status": "ok"},
    {"step_id": "st5", "subq_id": "s5", "action": "fetch",
     "inputs": {"query": "sulfide vs oxide cycle life", "source_scope": ["journal"]},
     "outputs": ["r07", "r08"], "status": "ok",
     "return_digest": "sha256:d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeffa1b2c3"},
    {"step_id": "st6", "subq_id": "s6", "action": "retrieval",
     "inputs": {"query": "cell format validity criteria", "source_scope": ["journal"]},
     "outputs": ["r09"], "status": "ok",
     "return_digest": "sha256:e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeffa1b2c3d4"},
    {"step_id": "st7", "subq_id": "s1", "action": "parse",
     "inputs": {"operation": "extract conductivity values", "basis": "r01 r02 r06"},
     "outputs": ["r01", "r02", "r06"], "status": "ok"},
    {"step_id": "st8", "subq_id": "s6", "action": "fetch",
     "inputs": {"query": "cycle count threshold validity", "source_scope": ["journal"]},
     "outputs": ["r09"], "status": "failed",
     "failed_reason": "database timeout on second query",
     "resume_from": "st6"}
  ],
  "evidence": [
    {"evidence_id": "e1", "subq_id": "s1", "record_id": "r01",
     "quote": "The argyrodite Li6PS5Cl pellet achieved an ionic conductivity of 3.2 mS/cm at room temperature",
     "comparable_fields": {"method": "EIS pellet", "n": 1, "effect": "3.2 mS/cm"}},
    {"evidence_id": "e2", "subq_id": "s1", "record_id": "r02",
     "quote": "reached 2.1 mS/cm conductivity while lowering moisture sensitivity",
     "comparable_fields": {"method": "pellet processing", "n": 1, "effect": "2.1 mS/cm"}},
    {"evidence_id": "e3", "subq_id": "s2", "record_id": "r03",
     "quote": "an alumina coating suppressed decomposition and reduced impedance growth by 40 percent",
     "comparable_fields": {"method": "coated garnet symmetric cell", "n": 1, "effect": "-40 percent impedance growth"}},
    {"evidence_id": "e4", "subq_id": "s2", "record_id": "r04",
     "quote": "reduced dendrite initiation in symmetric cells over 500 cycles at 0.5 mA/cm2",
     "comparable_fields": {"method": "carbon interlayer symmetric cell", "n": 1, "effect": "500 cycles dendrite-free"}},
    {"evidence_id": "e5", "subq_id": "s3", "record_id": "r05",
     "quote": "linear sweep voltammetry with 0.1 mV/s scan rate and EIS at open circuit gave a stability window of 4.2 V",
     "comparable_fields": {"method": "LSV + EIS", "n": 1, "effect": "4.2 V window"}},
    {"evidence_id": "e6", "subq_id": "s5", "record_id": "r07",
     "quote": "sulfide cells retained 82 percent capacity after 300 cycles while oxide cells retained 74 percent",
     "comparable_fields": {"method": "coin cell", "n": 2, "effect": "82 vs 74 percent"}},
    {"evidence_id": "e7", "subq_id": "s5", "record_id": "r08",
     "quote": "sulfide 78 percent versus oxide 71 percent retention after 300 cycles",
     "comparable_fields": {"method": "pouch cell", "n": 2, "effect": "78 vs 71 percent"}},
    {"evidence_id": "e8", "subq_id": "s6", "record_id": "r09",
     "quote": "at least 5 cells per condition, cycle count above 200, and reported stack pressure are required",
     "comparable_fields": {"method": "validity criteria", "n": 5, "effect": "thresholds defined"}},
    {"evidence_id": "e9", "subq_id": "s4", "record_id": "r06",
     "quote": "Benchmark sulfide glass-ceramic reported 1.4 mS/cm conductivity in 2019",
     "comparable_fields": {"method": "cold-pressed pellet", "n": 1, "effect": "1.4 mS/cm"}},
    {"evidence_id": "e10", "subq_id": "s2", "record_id": "r10",
     "quote": "niobate giving lower interfacial resistance of 18 ohm-cm2",
     "comparable_fields": {"method": "niobate coating", "n": 1, "effect": "18 ohm-cm2"}}
  ],
  "conclusions": [
    {"conclusion_id": "c1", "subq_id": "s1", "layer": "material_fact",
     "text": "Li6PS5Cl reports 3.2 mS/cm and halide-substituted argyrodite reports 2.1 mS/cm at room temperature.",
     "evidence_ids": ["e1", "e2"]},
    {"conclusion_id": "c2", "subq_id": "s2", "layer": "material_fact",
     "text": "An alumina coating suppressed garnet decomposition and reduced impedance growth by 40 percent.",
     "evidence_ids": ["e3"]},
    {"conclusion_id": "c3", "subq_id": "s2", "layer": "inference",
     "text": "Interlayer engineering likely transfers across electrolyte families because both coatings act at the lithium interface.",
     "evidence_ids": ["e3", "e4"],
     "inference_chain": "e3 and e4 both report interface modifications suppressing degradation at the lithium boundary; shared mechanism is interphase control, so the approach is likely family-independent"},
    {"conclusion_id": "c4", "subq_id": "s4", "layer": "material_fact",
     "text": "The 2019 benchmark of 1.4 mS/cm sits below the newer reported values of 3.2 and 2.1 mS/cm.",
     "evidence_ids": ["e1", "e2", "e9"]},
    {"conclusion_id": "c5", "subq_id": "s5", "layer": "inference",
     "text": "Sulfide cells outperform oxide cells on cycle retention under matched conditions in both coin and pouch formats.",
     "evidence_ids": ["e6", "e7"],
     "inference_chain": "two independent cell formats show the same direction (82 vs 74 in coin, 78 vs 71 in pouch), so the ranking is format-independent"},
    {"conclusion_id": "c6", "subq_id": "s6", "layer": "undetermined",
     "text": "Whether the cell-count and cycle-count thresholds generalize to pouch formats cannot be determined from the retrieved corpus.",
     "evidence_ids": [],
     "missing": "no pouch-format validity study retrieved"},
    {"conclusion_id": "c7", "subq_id": "s3", "layer": "material_fact",
     "text": "LSV at 0.1 mV/s with EIS at open circuit yields a 4.2 V stability window for sulfide electrolytes.",
     "evidence_ids": ["e5"]}
  ],
  "conflicts": [],
  "gaps": []
}
''')
SYNTH = json.loads(r'''{
  "records": [
    {"record_id": "r01", "source_id": "s01", "year": 2022,
     "text": "The argyrodite Li6PS5Cl pellet achieved an ionic conductivity of 3.2 mS/cm at room temperature with activation energy 0.35 eV measured by EIS."},
    {"record_id": "r03", "source_id": "s02", "year": 2021,
     "text": "Garnet Li7La3Zr2O12 interface with lithium metal developed interphase layers after 200 cycles; an alumina coating suppressed decomposition and reduced impedance growth by 40 percent."},
    {"record_id": "r04", "source_id": "s02", "year": 2023,
     "text": "Carbon-containing interlayers at the garnet interface reduced dendrite initiation in symmetric cells over 500 cycles at 0.5 mA/cm2."},
    {"record_id": "r10", "source_id": "s07", "year": 2024,
     "text": "Coating review: alumina and lithium niobate coatings both suppress interphase growth, with niobate giving lower interfacial resistance of 18 ohm-cm2."}
  ],
  "evidence": [
    {"evidence_id": "e3", "record_id": "r03",
     "quote": "an alumina coating suppressed decomposition and reduced impedance growth by 40 percent",
     "comparable_fields": {"method": "coated garnet symmetric cell", "n": 1, "effect": "-40 percent impedance growth", "condition": "200 cycles"}},
    {"evidence_id": "e4", "record_id": "r04",
     "quote": "reduced dendrite initiation in symmetric cells over 500 cycles at 0.5 mA/cm2",
     "comparable_fields": {"method": "carbon interlayer symmetric cell", "n": 1, "effect": "500 cycles dendrite-free", "condition": "0.5 mA/cm2"}},
    {"evidence_id": "e10", "record_id": "r10",
     "quote": "niobate giving lower interfacial resistance of 18 ohm-cm2",
     "comparable_fields": {"method": "niobate coating", "n": 1, "effect": "18 ohm-cm2", "condition": "review data"}}
  ],
  "synthesis": [
    {"syn_id": "y1", "subq_id": "s2",
     "text": "Interface coatings suppress garnet decomposition under the tested cycling conditions.",
     "evidence_ids": ["e3", "e4"],
     "strength": "strong",
     "strength_basis": "two independent coating approaches show the same direction across 200-500 cycle tests",
     "scope": "garnet electrolytes with lithium metal in symmetric cells",
     "boundary_note": "not claimed for oxide cathode interfaces or full cells"},
    {"syn_id": "y2", "subq_id": "s2",
     "text": "Niobate coatings achieve lower interfacial resistance than the values reported for alumina in this corpus.",
     "evidence_ids": ["e10"],
     "strength": "moderate",
     "strength_basis": "single review-sourced value without per-cell statistics",
     "scope": "niobate-coated interfaces as reviewed in r10",
     "boundary_note": "review-reported value, not reproduced in this corpus"}
  ],
  "conflicts": [
    {"conflict_id": "x1",
     "sides": [
       {"evidence_id": "e3", "claim": "alumina coating reduces impedance growth by 40 percent over 200 cycles"},
       {"evidence_id": "e10", "claim": "niobate coating gives lower interfacial resistance of 18 ohm-cm2"}
     ],
     "resolution": "method_difference",
     "note": "the two studies differ in method (impedance growth rate versus absolute interfacial resistance), test duration (200 versus unspecified cycles) and sample basis (single cell versus review data); not directly comparable, both retained",
     "picked_side": null}
  ],
  "gaps": [
    {"gap_id": "g1",
     "text": "No retrieved study reports sulfide conductivity under stack pressures above 10 MPa for pouch formats",
     "basis": "search_gap",
     "search_evidence": "retrieval steps st1 and st5 returned r01/r02/r06/r07/r08; none contains stack pressure above 10 MPa or pouch-format conductivity",
     "bounded_proposal": "search sulfide electrolyte pouch stack pressure conductivity in 2023-2025 peer-reviewed journals under the frozen protocol",
     "constraints": ["pouch format", "stack pressure >=10 MPa", "peer-reviewed", "en"]}
  ]
}
''')

# ---------------------------------------------------------------
# 坏例构造：blocking 数与 SKILL.md §8 声明严格一致（本机实测）
# ---------------------------------------------------------------

def bad_plan(base):
    """DAG 坏例（blocking=7）：too_few_subquestions:2<3 / aspect_coverage_low:2<3 /
    surface_rewrite:s1:jaccard=1.00 / stop_condition_missing:s1 /
    dependency_unknown:s2->s9 / redundant_search:s1/s2:overlap=1.00 /
    not_frozen_before_run。"""
    rv = copy.deepcopy(base)
    rv['subquestions'] = rv['subquestions'][:2]
    rv['subquestions'][0]['text'] = rv['research_question']
    del rv['subquestions'][0]['stop_condition']
    rv['subquestions'][0]['search_terms'] = ['sulfide electrolyte', 'ionic conductivity']
    rv['subquestions'][1]['search_terms'] = ['sulfide electrolyte', 'ionic conductivity']
    rv['subquestions'][1]['source_scope'] = ['journal']
    rv['subquestions'][1]['depends'] = ['s9']
    rv['subquestions'][1]['parallel_group'] = ''
    rv['protocol']['frozen_before_run'] = False
    return rv


def bad_trace(base):
    """trace 坏例（blocking=17）：步骤 5 条（st1 action_invalid+output_unknown:r99 /
    st2 inputs_missing / st3 return_digest_missing / st8 retry_of_unknown:st9）+
    来源 1 条（record_source_unknown:r10->s99）+ 证据 4 条（e1 quote_not_verbatim+
    locator_unverifiable / e6+e7 evidence_not_from_steps）+ 结论 6 条（c1
    conclusion_unlinked+number_not_in_evidence / c2 conflict_target_unknown /
    c3 inference_without_chain / c4 number_not_in_evidence:9.9 / c6
    undetermined_with_evidence）+ 覆盖 1 条（subq_uncovered:s5）。"""
    rv = copy.deepcopy(base)
    rv['steps'][0]['action'] = 'search'
    rv['steps'][0]['outputs'].append('r99')
    rv['steps'][1]['inputs'] = {}
    del rv['steps'][2]['return_digest']
    rv['steps'][7]['status'] = 'retried'
    rv['steps'][7]['retry_of'] = 'st9'
    rv['records'][9]['source_id'] = 's99'
    rv['evidence'][0]['quote'] = 'The argyrodite pellet reached 3.2 mS/cm conductivity'
    rv['steps'] = [s for s in rv['steps'] if s.get('subq_id') != 's5']
    rv['conclusions'][0]['evidence_ids'] = []
    rv['conclusions'][1]['conflict_with'] = ['c99']
    del rv['conclusions'][2]['inference_chain']
    rv['conclusions'][3]['text'] = 'The 2019 benchmark of 1.4 mS/cm sits below 9.9 mS/cm.'
    rv['conclusions'][5]['evidence_ids'] = ['e8']
    return rv


def bad_syn(base):
    """synthesis 坏例（blocking=9）：y1 strong_single_evidence+scope_overreach /
    y2 synthesis_unlinked / x1 conflict_picked_one_side+
    resolution_without_diff_analysis / g1 gap_basis_invalid+
    gap_without_search_evidence+bounded_proposal_missing+constraints_missing /
    e10 comparable_fields_missing。"""
    rv = copy.deepcopy(base)
    del rv['synthesis'][1]['evidence_ids']
    rv['synthesis'][0]['evidence_ids'] = ['e3']
    rv['conflicts'][0]['picked_side'] = 'e3'
    rv['conflicts'][0]['note'] = 'there remains controversy'
    rv['gaps'][0]['basis'] = 'intuition'
    del rv['gaps'][0]['search_evidence']
    del rv['gaps'][0]['bounded_proposal']
    del rv['gaps'][0]['constraints']
    del rv['evidence'][2]['comparable_fields']['condition']
    rv['synthesis'][0]['text'] += ' This holds for all scenarios.'
    return rv


def main():
    files = [("plan.json", PLAN), ("trace.json", TRACE), ("synthesis.json", SYNTH),
             ("plan_bad.json", bad_plan(PLAN)),
             ("trace_bad.json", bad_trace(TRACE)),
             ("synthesis_bad.json", bad_syn(SYNTH))]
    for name, obj in files:
        p = os.path.join(HERE, name)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
        print("wrote", p)
    print()
    print("复现三器（SKILL.md §8 数字来源）：")
    print('  # 正例：三器全 PASS（rc=0）')
    print('  python3 "$SKILL_DIR/scripts/research_dag_audit.py" --plan plan.json --out out_p/')
    print('  python3 "$SKILL_DIR/scripts/tool_trace_evidence_audit.py" --trace trace.json --plan plan.json --out out_t/')
    print('  python3 "$SKILL_DIR/scripts/synthesis_boundary_audit.py" --synthesis synthesis.json --out out_s/')
    print('  # 坏例：blocking=7 / 17 / 9，全部 rc=1')
    print('  python3 "$SKILL_DIR/scripts/research_dag_audit.py" --plan plan_bad.json --out out_bp/')
    print('  python3 "$SKILL_DIR/scripts/tool_trace_evidence_audit.py" --trace trace_bad.json --plan plan.json --out out_bt/')
    print('  python3 "$SKILL_DIR/scripts/synthesis_boundary_audit.py" --synthesis synthesis_bad.json --out out_bs/')
    print('  # 空输入 rc=1；坏 JSON rc=2（三器一致）')


if __name__ == "__main__":
    main()
