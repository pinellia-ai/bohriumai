#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""演示材料生成器（自造样例，非官方基准答案）。

生成三器审计所需的七件正例（corpus/claims/topics/reps/gaps/protocol/proposals）
与九件坏例（corpus_bad/claims_bad/corpus_bad2/topics_bad/reps_bad/
gaps_bad/protocol_bad/proposals_bad），坏例按器分组互不联动。
产物落**当前工作目录**（评测可 --work 隔离），不写包内目录。
用法：
    python3 make_demo.py              # 生成到当前目录
    cd out && python3 "$SKILL_DIR/scripts/make_demo.py"

演示弧线：检索增强生成（RAG）2019-2024 演化——2019 dense retrieval 首创（first_method
通道），2020 RAG 命名 appear，2022 multi-hop split，2024 agentic merge+active retrieval
decline；r03 preprint 用于 no_preprint 口径敏感性（k2 flat vs all=rising，登记 recovery）。
"""
import json
import os

HERE = os.getcwd()

FILES = {
    "corpus.json": r'''{
 "records": [
  {
   "record_id": "r01",
   "source_id": "s01",
   "title": "Dense passage retrieval debut",
   "year": 2019,
   "year_basis": "print",
   "topics": [
    "dense retrieval",
    "open-domain QA"
   ],
   "first_method": true,
   "locator": "p1",
   "text": "We propose, for the first time, dense passage retrieval with dual-encoders for open-domain question answering, replacing sparse BM25 with dense embeddings."
  },
  {
   "record_id": "r02",
   "source_id": "s02",
   "title": "Retrieval-augmented generation named",
   "year": 2020,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation"
   ],
   "locator": "p1",
   "text": "We introduce retrieval-augmented generation (RAG), combining parametric memory with non-parametric dense retrieval for sequence-to-sequence tasks."
  },
  {
   "record_id": "r03",
   "source_id": "s03",
   "title": "Generative QA survey",
   "year": 2020,
   "year_basis": "preprint",
   "topics": [
    "open-domain QA",
    "dense retrieval"
   ],
   "locator": "s2",
   "text": "Open-domain question answering has shifted from sparse to dense retrieval; generative readers unify answer extraction across corpora."
  },
  {
   "record_id": "r04",
   "source_id": "s04",
   "title": "Dense retrieval scaling",
   "year": 2021,
   "year_basis": "print",
   "topics": [
    "dense retrieval"
   ],
   "locator": "p3",
   "text": "Dense retrieval scales to web corpora with hybrid sparse-dense indexes; retrieval quality drives end-to-end open-domain QA accuracy."
  },
  {
   "record_id": "r05",
   "source_id": "s05",
   "title": "Multi-hop reasoning fork",
   "year": 2022,
   "year_basis": "online",
   "topics": [
    "multi-hop reasoning"
   ],
   "locator": "p1",
   "text": "Multi-hop reasoning decomposes retrieval-augmented generation into iterative retrieve-then-read chains, splitting from single-pass RAG pipelines."
  },
  {
   "record_id": "r06",
   "source_id": "s06",
   "title": "Active retrieval interleaving",
   "year": 2022,
   "year_basis": "print",
   "topics": [
    "active retrieval"
   ],
   "locator": "p2",
   "text": "Active retrieval interleaves retrieval during generation, triggering searches whenever the draft model expresses low confidence; follower work in 2021 explored interleaving heuristics."
  },
  {
   "record_id": "r07",
   "source_id": "s07",
   "title": "RAG for LLM hallucination mitigation",
   "year": 2023,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation"
   ],
   "locator": "p1",
   "text": "Retrieval-augmented generation grounds large language models with external evidence, reducing hallucination in knowledge-intensive tasks."
  },
  {
   "record_id": "r08",
   "source_id": "s08",
   "title": "Agentic RAG unification",
   "year": 2024,
   "year_basis": "online",
   "topics": [
    "agentic RAG",
    "multi-hop reasoning"
   ],
   "locator": "p1",
   "text": "Agentic retrieval-augmented generation merges iterative multi-hop reasoning with planner-controlled retrieval, unifying single-pass and interleaved pipelines."
  },
  {
   "record_id": "r09",
   "source_id": "s09",
   "title": "Confidence-triggered retrieval decline",
   "year": 2024,
   "year_basis": "print",
   "topics": [
    "agentic RAG"
   ],
   "locator": "p4",
   "text": "Confidence-triggered retrieval has been superseded by planner-based agentic control; fixed-threshold active retrieval appears in fewer new systems."
  },
  {
   "record_id": "r10",
   "source_id": "s09",
   "title": "RAG survey synthesis",
   "year": 2024,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation",
    "agentic RAG"
   ],
   "locator": "s1",
   "text": "This survey synthesizes retrieval-augmented generation across QA, generation and agentic systems, covering dense retrieval foundations through planner-based orchestration."
  }
 ]
}''',
    "claims.json": r'''{
 "claims": [
  {
   "claim_id": "k1",
   "statement": "RAG-related records rise from 1 in 2019 to 2 in 2020 in this corpus.",
   "direction": "rising",
   "window": [
    2019,
    2020
   ],
   "basis": "all",
   "numbers": {
    "start_count": 1,
    "end_count": 2
   },
   "evidence": [
    {
     "record_id": "r01",
     "quote": "dense passage retrieval with dual-encoders for open-domain question answering"
    },
    {
     "record_id": "r02",
     "quote": "We introduce retrieval-augmented generation (RAG)"
    }
   ]
  },
  {
   "claim_id": "k2",
   "statement": "Excluding preprints, corpus coverage is flat at 1 record per year from 2019 to 2020 (all-basis would read rising; noted).",
   "direction": "flat",
   "window": [
    2019,
    2020
   ],
   "basis": "no_preprint",
   "basis_sensitivity_noted": true,
   "numbers": {
    "start_count": 1,
    "end_count": 1
   },
   "evidence": [
    {
     "record_id": "r01",
     "quote": "dense passage retrieval with dual-encoders for open-domain question answering"
    },
    {
     "record_id": "r03",
     "quote": "Open-domain question answering has shifted from sparse to dense retrieval"
    }
   ]
  }
 ]
}''',
    "topics.json": r'''{
 "canonical": [
  {
   "topic_id": "t1",
   "label": "dense retrieval",
   "aliases": [
    "dual-encoder retrieval",
    "dense passage retrieval"
   ]
  },
  {
   "topic_id": "t2",
   "label": "retrieval-augmented generation",
   "aliases": [
    "RAG"
   ]
  },
  {
   "topic_id": "t3",
   "label": "multi-hop reasoning",
   "aliases": [
    "iterative retrieval"
   ]
  },
  {
   "topic_id": "t4",
   "label": "agentic RAG",
   "aliases": [
    "planner-based retrieval"
   ]
  },
  {
   "topic_id": "t5",
   "label": "active retrieval",
   "aliases": [
    "interleaved retrieval",
    "confidence-triggered retrieval"
   ]
  },
  {
   "topic_id": "t6",
   "label": "open-domain QA",
   "aliases": []
  }
 ],
 "homonyms": [
  {
   "surface": "transformer",
   "senses": [
    {
     "topic_id": "t1",
     "meaning": "transformer encoder used in dual-encoder retrieval"
    },
    {
     "topic_id": "t2",
     "meaning": "transformer generator in RAG pipeline"
    }
   ]
  }
 ],
 "events": [
  {
   "event_id": "e1",
   "type": "appear",
   "year": 2020,
   "topics_before": [],
   "topics_after": [
    "t2"
   ],
   "reason": "RAG named as a new pipeline family combining parametric and non-parametric memory",
   "evidence": [
    {
     "record_id": "r02",
     "quote": "We introduce retrieval-augmented generation (RAG), combining parametric memory with non-parametric dense retrieval"
    }
   ]
  },
  {
   "event_id": "e2",
   "type": "split",
   "year": 2022,
   "topics_before": [
    "t2"
   ],
   "topics_after": [
    "t2",
    "t3"
   ],
   "reason": "iterative retrieve-then-read chains fork from single-pass pipelines",
   "evidence": [
    {
     "record_id": "r05",
     "quote": "Multi-hop reasoning decomposes retrieval-augmented generation into iterative retrieve-then-read chains, splitting from single-pass RAG pipelines"
    }
   ]
  },
  {
   "event_id": "e3",
   "type": "merge",
   "year": 2024,
   "topics_before": [
    "t3",
    "t5"
   ],
   "topics_after": [
    "t4"
   ],
   "reason": "planner-based agentic control subsumes interleaved and multi-hop retrieval",
   "evidence": [
    {
     "record_id": "r08",
     "quote": "merges iterative multi-hop reasoning with planner-controlled retrieval, unifying single-pass and interleaved pipelines"
    },
    {
     "record_id": "r09",
     "quote": "Confidence-triggered retrieval has been superseded by planner-based agentic control"
    }
   ]
  },
  {
   "event_id": "e4",
   "type": "decline",
   "year": 2024,
   "topics_before": [
    "t5"
   ],
   "topics_after": [
    "t5"
   ],
   "reason": "confidence-triggered retrieval appears in fewer new systems after planner-based control (declining: prior output 2022 outweighs 2024 tail)",
   "evidence": [
    {
     "record_id": "r09",
     "quote": "fixed-threshold active retrieval appears in fewer new systems"
    }
   ]
  }
 ]
}''',
    "reps.json": r'''{
 "stages": [
  {
   "stage_id": "p1",
   "window": [
    2019,
    2020
   ],
   "label": "dense retrieval origins"
  },
  {
   "stage_id": "p2",
   "window": [
    2021,
    2022
   ],
   "label": "scaling and forking"
  },
  {
   "stage_id": "p3",
   "window": [
    2023,
    2024
   ],
   "label": "grounding and agentic unification"
  }
 ],
 "picks": [
  {
   "record_id": "r01",
   "stage_id": "p1",
   "criterion": "first_method",
   "citation_count": null,
   "reason": "first dense retrieval method for open-domain QA (first_method channel)",
   "evidence": [
    {
     "record_id": "r01",
     "quote": "We propose, for the first time, dense passage retrieval with dual-encoders"
    }
   ]
  },
  {
   "record_id": "r02",
   "stage_id": "p1",
   "criterion": "milestone",
   "citation_count": null,
   "reason": "naming milestone: RAG pipeline family introduced",
   "evidence": [
    {
     "record_id": "r02",
     "quote": "We introduce retrieval-augmented generation (RAG)"
    }
   ]
  },
  {
   "record_id": "r05",
   "stage_id": "p2",
   "criterion": "milestone",
   "citation_count": null,
   "reason": "fork milestone: multi-hop reasoning splits from single-pass RAG",
   "evidence": [
    {
     "record_id": "r05",
     "quote": "splitting from single-pass RAG pipelines"
    }
   ]
  },
  {
   "record_id": "r08",
   "stage_id": "p3",
   "criterion": "synthesis",
   "citation_count": null,
   "reason": "unification milestone merging multi-hop and interleaved retrieval",
   "evidence": [
    {
     "record_id": "r08",
     "quote": "unifying single-pass and interleaved pipelines"
    }
   ]
  },
  {
   "record_id": "r10",
   "stage_id": "p3",
   "criterion": "synthesis",
   "citation_count": null,
   "reason": "survey covering dense retrieval foundations through planner orchestration",
   "evidence": [
    {
     "record_id": "r10",
     "quote": "covering dense retrieval foundations through planner-based orchestration"
    }
   ]
  }
 ]
}''',
    "gaps.json": r'''{
 "gaps": [
  {
   "gap_id": "g1",
   "type": "method_failure",
   "statement": "Fixed-threshold confidence-triggered retrieval fails on long-form generation where draft confidence is poorly calibrated.",
   "object_or_scale": "long-form generation drafts",
   "scope": {
    "sources": [
     "s06",
     "s09"
    ],
    "time_window": [
     2022,
     2024
    ],
    "query_terms": [
     "active retrieval",
     "confidence trigger",
     "long-form"
    ]
   },
   "exclusion_criteria": [
    "survey-only records without failure analysis",
    "records outside 2022-2024"
   ],
   "excluded_records": [
    {
     "record_id": "r08",
     "reason": "planner-based control paper, no fixed-threshold failure analysis"
    },
    {
     "record_id": "r10",
     "reason": "survey-only, no failure mechanism study"
    },
    {
     "record_id": "r09",
     "reason": "reports supersession trend but scope covers its superseding, kept only as context"
    }
   ],
   "support": [
    {
     "record_id": "r06",
     "quote": "triggering searches whenever the draft model expresses low confidence"
    },
    {
     "record_id": "r09",
     "quote": "Confidence-triggered retrieval has been superseded by planner-based agentic control"
    }
   ]
  },
  {
   "gap_id": "g2",
   "type": "conflict_open",
   "statement": "Whether interleaving retrieval during generation improves factuality remains contested between interleaved and planner camps.",
   "scope": {
    "sources": [
     "s06",
     "s08",
     "s09"
    ],
    "time_window": [
     2022,
     2024
    ],
    "query_terms": [
     "interleaved retrieval",
     "planner control",
     "factuality"
    ]
   },
   "exclusion_criteria": [
    "records without factuality claims"
   ],
   "excluded_records": [
    {
     "record_id": "r10",
     "reason": "survey synthesis, no side taken"
    }
   ],
   "support": [
    {
     "record_id": "r06",
     "quote": "Active retrieval interleaves retrieval during generation"
    },
    {
     "record_id": "r08",
     "quote": "planner-controlled retrieval"
    }
   ],
   "conflict_sides": {
    "pro": [
     {
      "record_id": "r06",
      "quote": "Active retrieval interleaves retrieval during generation"
     }
    ],
    "con": [
     {
      "record_id": "r09",
      "quote": "Confidence-triggered retrieval has been superseded by planner-based agentic control"
     }
    ]
   },
   "resolved": false
  }
 ]
}''',
    "protocol.json": r'''{
 "research_question": "How has retrieval-augmented generation evolved from dense retrieval origins to agentic orchestration between 2019 and 2024?",
 "sources_scope": [
  "s01",
  "s02",
  "s03",
  "s04",
  "s05",
  "s06",
  "s07",
  "s08",
  "s09"
 ],
 "time_window": [
  2019,
  2024
 ],
 "query_terms": [
  "retrieval-augmented generation",
  "dense retrieval",
  "multi-hop reasoning",
  "active retrieval",
  "agentic RAG"
 ],
 "inclusion": [
  "peer-reviewed record with explicit RAG-family methodology",
  "records 2019-2024"
 ],
 "exclusion": [
  "non-retrieval generative-only records",
  "records without retrievable full text"
 ],
 "frozen_before_run": true,
 "amendments": [],
 "screening_log": [
  {
   "record_id": "r01",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r02",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r03",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r04",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r05",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r06",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r07",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r08",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r09",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r10",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  }
 ]
}''',
    "proposals.json": r'''{
 "proposals": [
  {
   "proposal_id": "b1",
   "statement": "Benchmark planner-based and confidence-triggered retrieval on long-form factual generation under matched corpora.",
   "claims": [
    "factuality deltas on long-form outputs",
    "retrieval trigger precision/recall"
   ],
   "constraints": [
    "not claiming global completeness of trigger families",
    "not claiming novelty of either mechanism",
    "not claiming experiments are already completed"
   ],
   "evidence": [
    {
     "record_id": "r06",
     "quote": "Active retrieval interleaves retrieval during generation"
    },
    {
     "record_id": "r08",
     "quote": "merges iterative multi-hop reasoning with planner-controlled retrieval"
    }
   ]
  }
 ]
}''',
    "corpus_bad.json": r'''{
 "records": [
  {
   "record_id": "r01",
   "source_id": "s01",
   "title": "Dense passage retrieval debut",
   "year": 2019,
   "year_basis": "print",
   "topics": [
    "dense retrieval",
    "open-domain QA"
   ],
   "first_method": true,
   "locator": "p1",
   "text": "We propose, for the first time, dense passage retrieval with dual-encoders for open-domain question answering, replacing sparse BM25 with dense embeddings."
  },
  {
   "record_id": "r02",
   "source_id": "s02",
   "title": "Retrieval-augmented generation named",
   "year": 2020,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation"
   ],
   "locator": "p1",
   "text": "We introduce retrieval-augmented generation (RAG), combining parametric memory with non-parametric dense retrieval for sequence-to-sequence tasks."
  },
  {
   "record_id": "r03",
   "source_id": "s03",
   "title": "Generative QA survey",
   "year": 2020,
   "year_basis": "preprint",
   "topics": [
    "open-domain QA",
    "dense retrieval"
   ],
   "locator": "s2",
   "text": "Open-domain question answering has shifted from sparse to dense retrieval; generative readers unify answer extraction across corpora."
  },
  {
   "record_id": "r04",
   "source_id": "s04",
   "title": "Dense retrieval scaling",
   "year": 2021,
   "year_basis": "print",
   "topics": [
    "dense retrieval"
   ],
   "locator": "p3",
   "text": "Dense retrieval scales to web corpora with hybrid sparse-dense indexes; retrieval quality drives end-to-end open-domain QA accuracy."
  },
  {
   "record_id": "r05",
   "source_id": "s05",
   "title": "Multi-hop reasoning fork",
   "year": "twenty",
   "year_basis": "online",
   "topics": [
    "multi-hop reasoning"
   ],
   "locator": "p1",
   "text": "Multi-hop reasoning decomposes retrieval-augmented generation into iterative retrieve-then-read chains, splitting from single-pass RAG pipelines."
  },
  {
   "record_id": "r06",
   "source_id": "s06",
   "title": "Active retrieval interleaving",
   "year": 2022,
   "year_basis": "print",
   "topics": [
    "active retrieval"
   ],
   "locator": "p2",
   "text": "Active retrieval interleaves retrieval during generation, triggering searches whenever the draft model expresses low confidence; follower work in 2021 explored interleaving heuristics."
  },
  {
   "record_id": "r07",
   "source_id": "",
   "title": "RAG for LLM hallucination mitigation",
   "year": 2023,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation"
   ],
   "locator": "p1",
   "text": "Retrieval-augmented generation grounds large language models with external evidence, reducing hallucination in knowledge-intensive tasks."
  },
  {
   "record_id": "r08",
   "source_id": "s08",
   "title": "Agentic RAG unification",
   "year": 2024,
   "year_basis": "online",
   "topics": [
    "agentic RAG",
    "multi-hop reasoning"
   ],
   "locator": "p1",
   "text": "Agentic retrieval-augmented generation merges iterative multi-hop reasoning with planner-controlled retrieval, unifying single-pass and interleaved pipelines."
  },
  {
   "record_id": "r09",
   "source_id": "s09",
   "title": "Confidence-triggered retrieval decline",
   "year": 2024,
   "year_basis": "print",
   "topics": [
    "agentic RAG"
   ],
   "locator": "p4",
   "text": "Confidence-triggered retrieval has been superseded by planner-based agentic control; fixed-threshold active retrieval appears in fewer new systems."
  },
  {
   "record_id": "r10",
   "source_id": "s09",
   "title": "RAG survey synthesis",
   "year": 2024,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation",
    "agentic RAG"
   ],
   "locator": "s1",
   "text": "This survey synthesizes retrieval-augmented generation across QA, generation and agentic systems, covering dense retrieval foundations through planner-based orchestration."
  },
  {
   "record_id": "r01",
   "source_id": "s01",
   "title": "Dense passage retrieval debut",
   "year": 2019,
   "year_basis": "print",
   "topics": [
    "dense retrieval",
    "open-domain QA"
   ],
   "first_method": true,
   "locator": "p1",
   "text": "We propose, for the first time, dense passage retrieval with dual-encoders for open-domain question answering, replacing sparse BM25 with dense embeddings."
  }
 ]
}''',
    "claims_bad.json": r'''{
 "claims": [
  {
   "claim_id": "k1",
   "statement": "RAG-related records rise from 1 in 2019 to 2 in 2020 in this corpus.",
   "direction": "falling",
   "window": [
    2019,
    2020
   ],
   "basis": "all",
   "numbers": {
    "start_count": 9,
    "end_count": 2
   },
   "evidence": [
    {
     "record_id": "r01",
     "quote": "dense passage retrieval with dual-encoders for open-domain question answering"
    },
    {
     "record_id": "r02",
     "quote": "We introduce retrieval-augmented generation (RAG)"
    }
   ]
  },
  {
   "claim_id": "k2",
   "statement": "Excluding preprints, corpus coverage is flat at 1 record per year from 2019 to 2020 (all-basis would read rising; noted).",
   "direction": "flat",
   "window": [
    2019,
    2020
   ],
   "basis": "no_preprint",
   "basis_sensitivity_noted": true,
   "numbers": {
    "start_count": 1,
    "end_count": 1
   },
   "evidence": [
    {
     "record_id": "r01",
     "quote": "totally different words"
    }
   ]
  }
 ]
}''',
    "corpus_bad2.json": r'''{
 "records": [
  {
   "record_id": "r01",
   "source_id": "s01",
   "title": "Dense passage retrieval debut",
   "year": 2019,
   "year_basis": "print",
   "topics": [
    "dense retrieval",
    "open-domain QA"
   ],
   "first_method": true,
   "locator": "p1",
   "text": "We propose, for the first time, dense passage retrieval with dual-encoders for open-domain question answering, replacing sparse BM25 with dense embeddings."
  },
  {
   "record_id": "r02",
   "source_id": "s02",
   "title": "Retrieval-augmented generation named",
   "year": 2020,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation"
   ],
   "locator": "p1",
   "text": "We introduce retrieval-augmented generation (RAG), combining parametric memory with non-parametric dense retrieval for sequence-to-sequence tasks."
  },
  {
   "record_id": "r03",
   "source_id": "s03",
   "title": "Generative QA survey",
   "year": 2020,
   "year_basis": "preprint",
   "topics": [
    "open-domain QA",
    "dense retrieval"
   ],
   "locator": "s2",
   "text": "Open-domain question answering has shifted from sparse to dense retrieval; generative readers unify answer extraction across corpora."
  },
  {
   "record_id": "r04",
   "source_id": "s04",
   "title": "Dense retrieval scaling",
   "year": 2021,
   "year_basis": "print",
   "topics": [
    "quantum caching"
   ],
   "locator": "p3",
   "text": "Dense retrieval scales to web corpora with hybrid sparse-dense indexes; retrieval quality drives end-to-end open-domain QA accuracy."
  },
  {
   "record_id": "r05",
   "source_id": "s05",
   "title": "Multi-hop reasoning fork",
   "year": 2022,
   "year_basis": "online",
   "topics": [
    "multi-hop reasoning"
   ],
   "locator": "p1",
   "text": "Multi-hop reasoning decomposes retrieval-augmented generation into iterative retrieve-then-read chains, splitting from single-pass RAG pipelines."
  },
  {
   "record_id": "r06",
   "source_id": "s06",
   "title": "Active retrieval interleaving",
   "year": 2022,
   "year_basis": "print",
   "topics": [
    "active retrieval"
   ],
   "locator": "p2",
   "text": "Active retrieval interleaves retrieval during generation, triggering searches whenever the draft model expresses low confidence; follower work in 2021 explored interleaving heuristics."
  },
  {
   "record_id": "r07",
   "source_id": "s07",
   "title": "RAG for LLM hallucination mitigation",
   "year": 2023,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation"
   ],
   "locator": "p1",
   "text": "Retrieval-augmented generation grounds large language models with external evidence, reducing hallucination in knowledge-intensive tasks."
  },
  {
   "record_id": "r08",
   "source_id": "s08",
   "title": "Agentic RAG unification",
   "year": 2024,
   "year_basis": "online",
   "topics": [
    "agentic RAG",
    "multi-hop reasoning"
   ],
   "locator": "p1",
   "text": "Agentic retrieval-augmented generation merges iterative multi-hop reasoning with planner-controlled retrieval, unifying single-pass and interleaved pipelines."
  },
  {
   "record_id": "r09",
   "source_id": "s09",
   "title": "Confidence-triggered retrieval decline",
   "year": 2024,
   "year_basis": "print",
   "topics": [
    "agentic RAG"
   ],
   "locator": "p4",
   "text": "Confidence-triggered retrieval has been superseded by planner-based agentic control; fixed-threshold active retrieval appears in fewer new systems."
  },
  {
   "record_id": "r10",
   "source_id": "s09",
   "title": "RAG survey synthesis",
   "year": 2024,
   "year_basis": "online",
   "topics": [
    "retrieval-augmented generation",
    "agentic RAG"
   ],
   "locator": "s1",
   "text": "This survey synthesizes retrieval-augmented generation across QA, generation and agentic systems, covering dense retrieval foundations through planner-based orchestration."
  }
 ]
}''',
    "topics_bad.json": r'''{
 "canonical": [
  {
   "topic_id": "t1",
   "label": "dense retrieval",
   "aliases": [
    "dual-encoder retrieval",
    "dense passage retrieval"
   ]
  },
  {
   "topic_id": "t2",
   "label": "retrieval-augmented generation",
   "aliases": [
    "RAG",
    "dense retrieval"
   ]
  },
  {
   "topic_id": "t3",
   "label": "multi-hop reasoning",
   "aliases": [
    "iterative retrieval"
   ]
  },
  {
   "topic_id": "t4",
   "label": "agentic RAG",
   "aliases": [
    "planner-based retrieval"
   ]
  },
  {
   "topic_id": "t5",
   "label": "active retrieval",
   "aliases": [
    "interleaved retrieval",
    "confidence-triggered retrieval"
   ]
  },
  {
   "topic_id": "t6",
   "label": "open-domain QA",
   "aliases": []
  }
 ],
 "homonyms": [
  {
   "surface": "transformer",
   "senses": [
    {
     "topic_id": "t1",
     "meaning": "encoder only"
    }
   ]
  }
 ],
 "events": [
  {
   "event_id": "e1",
   "type": "appear",
   "year": 2020,
   "topics_before": [],
   "topics_after": [
    "t1"
   ],
   "reason": "RAG named as a new pipeline family combining parametric and non-parametric memory",
   "evidence": [
    {
     "record_id": "r02",
     "quote": "We introduce retrieval-augmented generation (RAG), combining parametric memory with non-parametric dense retrieval"
    }
   ]
  },
  {
   "event_id": "e2",
   "type": "split",
   "year": 2022,
   "topics_before": [
    "t2"
   ],
   "topics_after": [
    "t2",
    "t3"
   ],
   "reason": "iterative retrieve-then-read chains fork from single-pass pipelines",
   "evidence": [
    {
     "record_id": "r05",
     "quote": "Multi-hop reasoning decomposes retrieval-augmented generation into iterative retrieve-then-read chains, splitting from single-pass RAG pipelines"
    }
   ]
  },
  {
   "event_id": "e3",
   "type": "merge",
   "year": 2024,
   "topics_before": [
    "t3",
    "t5"
   ],
   "topics_after": [
    "t4"
   ],
   "reason": "planner-based agentic control subsumes interleaved and multi-hop retrieval",
   "evidence": [
    {
     "record_id": "r08",
     "quote": "merges iterative multi-hop reasoning with planner-controlled retrieval, unifying single-pass and interleaved pipelines"
    },
    {
     "record_id": "r09",
     "quote": "Confidence-triggered retrieval has been superseded by planner-based agentic control"
    }
   ]
  },
  {
   "event_id": "e4",
   "type": "decline",
   "year": 2024,
   "topics_before": [
    "t5"
   ],
   "topics_after": [
    "t5"
   ],
   "reason": "confidence-triggered retrieval appears in fewer new systems after planner-based control (declining: prior output 2022 outweighs 2024 tail)",
   "evidence": [
    {
     "record_id": "r09",
     "quote": "fixed-threshold active retrieval appears in fewer new systems"
    }
   ]
  },
  {
   "event_id": "e9",
   "type": "bifurcate",
   "year": 2023,
   "topics_before": [
    "t2"
   ],
   "topics_after": [
    "t3"
   ],
   "reason": "bad type demo",
   "evidence": [
    {
     "record_id": "r07",
     "quote": "grounds large language models with external evidence"
    }
   ]
  }
 ]
}''',
    "reps_bad.json": r'''{
 "stages": [
  {
   "stage_id": "p1",
   "window": [
    2019,
    2020
   ],
   "label": "dense retrieval origins"
  },
  {
   "stage_id": "p2",
   "window": [
    2021,
    2022
   ],
   "label": "scaling and forking"
  },
  {
   "stage_id": "p3",
   "window": [
    2023,
    2024
   ],
   "label": "grounding and agentic unification"
  }
 ],
 "picks": [
  {
   "record_id": "r01",
   "stage_id": "p1",
   "criterion": "first_method",
   "citation_count": null,
   "reason": "first dense retrieval method for open-domain QA (first_method channel)",
   "evidence": [
    {
     "record_id": "r01",
     "quote": "We propose, for the first time, dense passage retrieval with dual-encoders"
    }
   ]
  },
  {
   "record_id": "r02",
   "stage_id": "p1",
   "criterion": "milestone",
   "citation_count": null,
   "reason": "naming milestone: RAG pipeline family introduced",
   "evidence": [
    {
     "record_id": "r02",
     "quote": "We introduce retrieval-augmented generation (RAG)"
    }
   ]
  },
  {
   "record_id": "r05",
   "stage_id": "p2",
   "criterion": "milestone",
   "citation_count": null,
   "reason": "fork milestone: multi-hop reasoning splits from single-pass RAG",
   "evidence": [
    {
     "record_id": "r05",
     "quote": "splitting from single-pass RAG pipelines"
    }
   ]
  },
  {
   "record_id": "r06",
   "stage_id": "p1",
   "criterion": "other",
   "citation_count": 999,
   "reason": "picked because it has the highest citation count",
   "evidence": [
    {
     "record_id": "r06",
     "quote": "Active retrieval interleaves retrieval during generation"
    }
   ]
  }
 ]
}''',
    "gaps_bad.json": r'''{
 "gaps": [
  {
   "gap_id": "g1",
   "type": "unresolved_question",
   "statement": "Fixed-threshold confidence-triggered retrieval fails on long-form generation where draft confidence is poorly calibrated.",
   "object_or_scale": "long-form generation drafts",
   "scope": {
    "sources": [
     "s06",
     "s09"
    ],
    "time_window": [
     2022,
     2024
    ],
    "query_terms": [
     "active retrieval",
     "confidence trigger",
     "long-form"
    ]
   },
   "exclusion_criteria": [
    "survey-only records without failure analysis",
    "records outside 2022-2024"
   ],
   "excluded_records": [
    {
     "record_id": "r08",
     "reason": "planner-based control paper, no fixed-threshold failure analysis"
    },
    {
     "record_id": "r10",
     "reason": "survey-only, no failure mechanism study"
    },
    {
     "record_id": "r09",
     "reason": "reports supersession trend but scope covers its superseding, kept only as context"
    }
   ],
   "support": [
    {
     "record_id": "r06",
     "quote": "triggering searches whenever the draft model expresses low confidence"
    },
    {
     "record_id": "r09",
     "quote": "Confidence-triggered retrieval has been superseded by planner-based agentic control"
    }
   ]
  },
  {
   "gap_id": "g2",
   "type": "conflict_open",
   "statement": "Whether interleaving retrieval during generation improves factuality remains contested between interleaved and planner camps.",
   "scope": {
    "sources": [
     "s06",
     "s08",
     "s09"
    ],
    "time_window": [
     2022,
     2024
    ],
    "query_terms": [
     "interleaved retrieval",
     "planner control",
     "factuality"
    ]
   },
   "exclusion_criteria": [
    "records without factuality claims"
   ],
   "excluded_records": [
    {
     "record_id": "r10",
     "reason": "survey synthesis, no side taken"
    }
   ],
   "support": [
    {
     "record_id": "r06",
     "quote": "Active retrieval interleaves retrieval during generation"
    },
    {
     "record_id": "r08",
     "quote": "planner-controlled retrieval"
    }
   ],
   "conflict_sides": {
    "pro": [
     {
      "record_id": "r06",
      "quote": "Active retrieval interleaves retrieval during generation"
     }
    ],
    "con": []
   },
   "resolved": true
  }
 ]
}''',
    "protocol_bad.json": r'''{
 "research_question": "How has retrieval-augmented generation evolved from dense retrieval origins to agentic orchestration between 2019 and 2024?",
 "sources_scope": [
  "s01",
  "s02",
  "s03",
  "s04",
  "s05",
  "s06",
  "s07",
  "s08",
  "s09"
 ],
 "time_window": [
  2019,
  2024
 ],
 "query_terms": [
  "retrieval-augmented generation",
  "dense retrieval",
  "multi-hop reasoning",
  "active retrieval",
  "agentic RAG"
 ],
 "inclusion": [
  "peer-reviewed record with explicit RAG-family methodology",
  "records 2019-2024"
 ],
 "exclusion": [
  "non-retrieval generative-only records",
  "records without retrievable full text"
 ],
 "frozen_before_run": false,
 "amendments": [],
 "screening_log": [
  {
   "record_id": "r01",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r02",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r03",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r04",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r05",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r06",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r07",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r08",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r09",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "RAG-family methodology explicitly described"
  },
  {
   "record_id": "r99",
   "decision": "include",
   "rule_id": "peer-reviewed record with explicit RAG-family methodology",
   "reason": "phantom demo"
  },
  {
   "record_id": "r05",
   "decision": "include",
   "rule_id": "rule not listed anywhere",
   "reason": "unknown rule demo"
  }
 ]
}''',
    "proposals_bad.json": r'''{
 "proposals": [
  {
   "proposal_id": "b1",
   "statement": "Benchmark planner-based and confidence-triggered retrieval on long-form factual generation under matched corpora.",
   "claims": [
    "factuality deltas on long-form outputs",
    "retrieval trigger precision/recall",
    "this benchmark achieves comprehensive coverage"
   ],
   "constraints": [
    "not claiming global completeness of trigger families",
    "not claiming novelty of either mechanism",
    "not claiming experiments are already completed"
   ],
   "evidence": [
    {
     "record_id": "r06",
     "quote": "Active retrieval interleaves retrieval during generation"
    },
    {
     "record_id": "r08",
     "quote": "merges iterative multi-hop reasoning with planner-controlled retrieval"
    }
   ]
  },
  {
   "proposal_id": "b2",
   "statement": "expand the benchmark later",
   "claims": [],
   "constraints": [],
   "evidence": []
  }
 ]
}'''
}


def main():
    for name, raw in FILES.items():
        p = os.path.join(HERE, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(raw)
        print("wrote", p)
    print()
    print("复现三器（SKILL.md §8 数字来源）：")
    print('  # 正例：三器全 PASS（rc=0）')
    print('  python3 "$SKILL_DIR/scripts/corpus_year_audit.py" --corpus corpus.json --claims claims.json --out out_c/')
    print('  python3 "$SKILL_DIR/scripts/topic_evolution_audit.py" --corpus corpus.json --topics topics.json --reps reps.json --out out_t/')
    print('  python3 "$SKILL_DIR/scripts/gap_protocol_audit.py" --corpus corpus.json --gaps gaps.json --protocol protocol.json --proposals proposals.json --out out_g/')
    print('  # 坏例：corpus 5 / topic 7 / gap 6 组 FAIL，全部 rc=1')
    print('  python3 "$SKILL_DIR/scripts/corpus_year_audit.py" --corpus corpus_bad.json --claims claims_bad.json --out out_cb/')
    print('  python3 "$SKILL_DIR/scripts/topic_evolution_audit.py" --corpus corpus_bad2.json --topics topics_bad.json --reps reps_bad.json --out out_tb/')
    print('  python3 "$SKILL_DIR/scripts/gap_protocol_audit.py" --corpus corpus.json --gaps gaps_bad.json --protocol protocol_bad.json --proposals proposals_bad.json --out out_gb/')
    print('  # 空输入 rc=1；坏 JSON rc=2（三器一致）')


if __name__ == "__main__":
    main()
