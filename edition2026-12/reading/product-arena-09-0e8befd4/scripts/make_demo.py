#!/usr/bin/env python3
"""make_demo.py — 阅读14 Nanopublication 演示数据生成器（仅本地实测，非正式案例答案）

领域：钙钛矿太阳能电池湿度稳定性（真实科研语境，数据为自造演示）。
生成：source 原文（6 段，含作者/年份/DOI 元数据句）、正例 assertions/evidence/nanopubs、
坏例 4 组（粒度/对齐/出处/导出）+ 空输入。random.seed(42) 固定，跨哈希种子可复现。
"""
import json
import os
import random
import shutil
import tempfile

random.seed(42)
BASE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_a09_demo_')
if os.path.exists(DEMO):
    shutil.rmtree(DEMO)  # 仅重建本脚本自建的演示目录
os.makedirs(DEMO)

PARAS = [
    "Zhang Wei, Li Na and Chen Yu (2023). Humidity stability of formamidinium-based "
    "perovskite solar cells with a phenethylammonium iodide passivation layer. "
    "Journal of Demo Photovoltaics, 12(4), 301-315. DOI: 10.1234/jdp.2023.0412. Version v2.",
    "The reference device without passivation retained 62% of its initial power conversion "
    "efficiency after 500 hours at 65% relative humidity and 25 degrees Celsius.",
    "With the phenethylammonium iodide passivation layer, the device retained 89% of its "
    "initial efficiency after 500 hours under the same humidity and temperature conditions.",
    "X-ray diffraction showed that the passivated film suppressed the delta-to-alpha phase "
    "transition only when the annealing temperature was below 150 degrees Celsius.",
    "The authors attribute the improvement to reduced moisture ingress at grain boundaries; "
    "this mechanism is inferred from contact angle measurements rather than directly observed.",
    "No outdoor field data were reported; all stability tests were conducted in a controlled "
    "chamber, and the sample size was five devices per condition.",
]
SOURCE = "\n\n".join(PARAS)

# 正例：6 条单一断言（复合句已拆、条件保留）
ASSERTIONS = [
    {"np_id": "a01",
     "text": "The reference device retained 62% of its initial efficiency after 500 hours at 65% relative humidity.",
     "source_span": PARAS[1],
     "subject": "reference device", "relation": "measured_as",
     "object": "62% retention after 500 h",
     "qualifiers": ["at 65% relative humidity", "25 degrees Celsius"],
     "confidence_basis": "原文第2段直接陈述，数字逐字命中"},
    {"np_id": "a02",
     "text": "The passivated device retained 89% of its initial efficiency after 500 hours.",
     "source_span": PARAS[2],
     "subject": "passivated device", "relation": "measured_as",
     "object": "89% retention after 500 h",
     "qualifiers": ["under the same humidity and temperature conditions"],
     "confidence_basis": "原文第3段直接陈述，数字逐字命中"},
    {"np_id": "a03",
     "text": "The passivation layer suppressed the delta-to-alpha phase transition.",
     "source_span": PARAS[3],
     "subject": "passivation layer", "relation": "reduces",
     "object": "delta-to-alpha phase transition",
     "qualifiers": ["only when the annealing temperature was below 150 degrees Celsius"],
     "split_from": PARAS[3],
     "confidence_basis": "原文第4段，条件限定完整保留"},
    {"np_id": "a04",
     "text": "The improvement is attributed to reduced moisture ingress at grain boundaries.",
     "source_span": PARAS[4],
     "subject": "improvement", "relation": "derived_from",
     "object": "reduced moisture ingress at grain boundaries",
     "qualifiers": ["mechanism inferred, not directly observed"],
     "confidence_basis": "原文第5段明示为推论（inferred），按间接证据处理"},
    {"np_id": "a05",
     "text": "All stability tests were conducted in a controlled chamber.",
     "source_span": PARAS[5],
     "subject": "stability tests", "relation": "limited_to",
     "object": "controlled chamber",
     "qualifiers": ["no outdoor field data reported"],
     "confidence_basis": "原文第6段直接陈述；All 有原文对应全称表述"},
    {"np_id": "a06",
     "text": "The sample size was five devices per condition.",
     "source_span": PARAS[5],
     "subject": "sample size", "relation": "reported_as",
     "object": "five devices per condition",
     "qualifiers": [],
     "confidence_basis": "原文第6段直接陈述"},
]

# 正例：证据绑定（a04 为 indirect 带推理链；char_start/end 由真实索引计算）
def span_locator(quote):
    cs = SOURCE.index(quote)
    return {"paragraph": PARAS.index(quote) + 1 if quote in PARAS else None,
            "page": None, "char_start": cs, "char_end": cs + len(quote)}

BINDINGS = []
for i, a in enumerate(ASSERTIONS, 1):
    q = a["source_span"]
    kind = "indirect" if a["np_id"] == "a04" else "direct"
    b = {"np_id": a["np_id"], "evidence_id": f"e{i:02d}", "quote": q,
         "locator": span_locator(q), "kind": kind, "supports": True}
    if kind == "indirect":
        b["inference_basis"] = ("原文以 contact angle measurements 推断 moisture ingress 减少，"
                                "属间接推论：接触角增大→疏水性增强→水分侵入减少，非直接观测")
    BINDINGS.append(b)

PUBINFO = {"paper_id": "p1",
           "title": "Humidity stability of formamidinium-based perovskite solar cells with a phenethylammonium iodide passivation layer",
           "authors": ["Zhang Wei", "Li Na", "Chen Yu"], "year": 2023, "version": "v2",
           "doi": "10.1234/jdp.2023.0412", "metadata_source": "content"}

NANOPUBS = []
for a, b in zip(ASSERTIONS, BINDINGS):
    NANOPUBS.append({"np_id": a["np_id"],
                     "assertion": {k: a[k] for k in ("text", "subject", "relation", "object", "qualifiers")},
                     "provenance": {"evidence_id": b["evidence_id"], "quote": b["quote"],
                                    "locator": b["locator"]},
                     "publication_info": dict(PUBINFO)})

def dump(name, obj):
    with open(os.path.join(DEMO, name), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

dump('assertions.json', {"source_text": SOURCE, "assertions": ASSERTIONS})
dump('evidence.json', {"source_text": SOURCE, "paragraphs": PARAS, "bindings": BINDINGS})
dump('nanopubs.json', {"source_text": SOURCE, "nanopubs": NANOPUBS})

# ---- 坏例 1：粒度（整段塞字段/复合未拆/条件丢失/主体混淆/过宽/词表外/重复 id）----
bad_a = json.loads(json.dumps({"source_text": SOURCE, "assertions": ASSERTIONS}))
bad_a['assertions'][0] = {"np_id": "a01",
    "text": ("The reference device retained 62% of its initial efficiency after 500 hours; "
             "the passivated device retained 89% and the passivation layer improved stability "
             "and reduced moisture ingress, which shows the method increases performance."),
    "source_span": PARAS[1], "subject": "reference device", "relation": "measured_as",
    "object": "62%", "qualifiers": [], "confidence_basis": "整段照抄"}
bad_a['assertions'][2]['qualifiers'] = []          # 条件丢失（split_from 含 only when）
bad_a['assertions'][2]['text'] = "The passivation layer suppressed the delta-to-alpha phase transition."
bad_a['assertions'][4]['text'] = "All perovskite devices always degrade under any humidity."  # 过宽
bad_a['assertions'][4]['subject'] = "quantum dots"  # 主体混淆
bad_a['assertions'][5]['relation'] = "proves"       # 词表外
bad_a['assertions'][5]['confidence_basis'] = ""
bad_a['assertions'].append(json.loads(json.dumps(bad_a['assertions'][5])))  # 重复 np_id a06
dump('assertions_bad.json', bad_a)

# ---- 坏例 2：对齐（quote 不逐字/定位错/整段当证据/indirect 无依据/无绑定）----
bad_e = json.loads(json.dumps({"source_text": SOURCE, "paragraphs": PARAS, "bindings": BINDINGS}))
bad_e['bindings'][0]['quote'] = "The reference device retained 99% of its initial efficiency."  # 篡改数字
bad_e['bindings'][1]['locator']['char_start'] = 0
bad_e['bindings'][1]['locator']['char_end'] = 40   # 切片不一致
bad_e['bindings'][2]['quote'] = SOURCE             # 整篇当证据
bad_e['bindings'][3]['inference_basis'] = ""       # indirect 无依据
bad_e['bindings'] = [b for b in bad_e['bindings'] if b['np_id'] != 'a06']  # a06 无绑定
dump('evidence_bad.json', bad_e)

# ---- 坏例 3：出处（作者无据/年份无据/missing 却填值/元数据不一致/重复未合并/链路断）----
bad_p = json.loads(json.dumps({"source_text": SOURCE, "nanopubs": NANOPUBS}))
bad_p['nanopubs'][0]['publication_info']['authors'] = ["Zhang Wei", "Einstein Albert"]
bad_p['nanopubs'][1]['publication_info']['year'] = 1999
bad_p['nanopubs'][2]['publication_info']['metadata_source'] = 'missing'
bad_p['nanopubs'][2]['publication_info']['missing_reason'] = ''   # missing 无原因且字段仍填值
bad_p['nanopubs'][3]['publication_info']['title'] = "A completely different paper title"  # 同 p1 不一致
bad_p['nanopubs'][4]['provenance']['evidence_id'] = ''            # 链路断
bad_p['nanopubs'][5]['publication_info']['paper_id'] = ''
dup = json.loads(json.dumps(bad_p['nanopubs'][5]))
dup['np_id'] = 'a07'                                              # 同主关客重复未合并
bad_p['nanopubs'].append(dup)
dump('nanopubs_bad.json', bad_p)

# ---- 坏例 4：导出可读性（非 snake_case 键 / 嵌套标量 / NaN）----
bad_x = json.loads(json.dumps({"source_text": SOURCE, "nanopubs": NANOPUBS[:2]}))
bad_x['nanopubs'][0]['assertion']['text'] = {"nested": "not a string"}
bad_x['nanopubs'][1]['AssertionLayer'] = bad_x['nanopubs'][1].pop('assertion')  # 非 snake 键+层缺失
with open(os.path.join(DEMO, 'nanopubs_badexport.json'), 'w', encoding='utf-8') as f:
    txt = json.dumps(bad_x, ensure_ascii=False, indent=2)
    txt = txt.replace('"year": 2023', '"year": NaN', 1)  # 非有限常量
    f.write(txt)

# ---- 空输入 ----
dump('assertions_empty.json', {"source_text": "", "assertions": []})
dump('evidence_empty.json', {"source_text": SOURCE, "paragraphs": PARAS, "bindings": []})
dump('nanopubs_empty.json', {"source_text": SOURCE, "nanopubs": []})
with open(os.path.join(DEMO, 'broken.json'), 'w') as f:
    f.write('{not valid json')

print('demo written:', DEMO)
print('paras:', len(PARAS), 'assertions:', len(ASSERTIONS), 'bindings:', len(BINDINGS),
      'nanopubs:', len(NANOPUBS))