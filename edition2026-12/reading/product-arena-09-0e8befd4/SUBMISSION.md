# SUBMISSION — Nanopublication Granularity-Evidence-Provenance Audit（阅读14）

赛题：`product-arena-09-0e8befd4`（reading 赛道：Nanopublication 四问审计）

## 好任务

**面向的任务**：围绕真实论文关键结论做 Nanopublication 四问——**拆得细**
（一段结论拆成若干条各自可判断真假的断言，不把整段塞进一个字段）、**对得上**
（每条断言绑定最小充分证据片段且原文位置可指出）、**追得回**（断言/证据/论文/
作者/年份/版本链路完整，他人可回原文）、**读得懂**（导出结构合约定字段与序列
化形态，下游程序直接解析）。正对应题面第 1 节四问的可执行化。

**为什么值得做**：Nanopublication 生成的高频失败是「断言过宽不可判真假」
（复合句并列因果不拆）、「证据跨图表定位模糊」（quote 不可逐字复验）、
「来源元数据凭印象」（作者/年份不在材料内也硬填）、「导出字段漂移」（snake_case
不一致、roundtrip 解析失败）。本题把四问全部做成**可执行判据**（G1–G8 粒度 /
E1–E6 对齐 / P1–P8 溯源与导出），三个独立审计器硬核验，Agent 只做拆解与绑定。

**明确不处理**：材料内不存在的元数据不编造（missing 必须 null+reason）；
无最小充分证据的断言标 unverifiable 不硬绑；间接推论必带 inference_basis；
不做全文翻译与综述。

## 好作品

**分工**：程序做确定性核验（quote 逐字命中/char 偏移切片复算/链路闭合/
snake_case 与 roundtrip 检查），Agent 只做断言拆解与证据绑定裁决。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约（包定位 + output_contract Step 0）+ 四问判据表 + 五步流水线 + 输出契约 + 自查清单 |
| `scripts/assertion_granularity_audit.py` | 拆得细：复合句并列/条件/全称量词拆分判据、长度门槛、split_suggestions 复原建议 |
| `scripts/evidence_alignment_audit.py` | 对得上：quote 逐字命中、char_start/end 切片==quote、quote≤400 最小性、indirect 带 inference_basis、覆盖率高亮 unbound |
| `scripts/provenance_export_audit.py` | 追得回+读得懂：三层齐全+五要素、id 链路闭合、content 来源 authors/year/doi 原文命中、missing=null+reason、snake_case、JSON roundtrip |
| `assertion_samples.json` / `vocab_and_fields.json` | 断言示例与 15 项受控 relation 词表+字段定义（可直接复用资源） |

**主要判断规则**

- **拆得细**：relation ∈ 15 项受控词表；复合并列（；/并且/同时/and 等）与条件
  限定（在…条件下/仅/当）须拆分或保留 scope；全称量词（所有/总是/always）过宽
  即提示；text_len 超门槛给 split_suggestions。
- **对得上**：quote 逐字命中材料文本；char_start/end 切片==quote 或
  paragraph/page 包含 quote 至少一种可复算；quote≤400（evidence_not_minimal
  拦截）；indirect 必带 inference_basis；每断言至少一绑定（unbound 即 FAIL）。
- **追得回**：np_id/evidence_id/paper_id 链路闭合；metadata_source 三态如实
  标注（content/derived/filename）；content 来源的 authors/year/doi 逐个原文
  命中；同论文元数据一致；多版本必填 version。
- **读得懂**：assertion/provenance/publication_info 三层齐全+断言五要素
  （text/subject/relation/object/qualifiers）；全字段 snake_case；JSON roundtrip
  （dumps→loads→allow_nan=False）可解析。

**v3 对账三件套（已下沉脚本，agent 无需手填）**：三审计器 summary 自动含
`artifacts`（同目录产物绝对路径映射，排除 summary 自身）+ `sources`（输入与
artifacts 的 SHA256）+ `evidence`（计数/分布/定位核验通过数等同源统计）；
空输入分支同样落含三件套的最小产物（status=empty_input，不虚报）。组装
result.json 时合并进顶层即可。

## 好效果

**实际做过的验证**（纯标准库三审计器；合成演示材料由
`p5/data/demo_09_0e8befd4/make_demo.py` 生成，非官方基准分数）：

- **正例三器全 PASS**：溯源 `nanopubs=6 papers=1 blocking=0 recovery=0`；
  粒度 `assertions=6 pass=6 blocking=0`；对齐 `bindings=6 covered=6 unbound=0
  blocking=0`。
- **坏例全检出退 1**（三器各有坏例埋点：元数据编造/quote 不命中/复合句不拆等）。
- **空输入退 1 并落含三件套的最小产物**（status=empty_input，不得声称
  ALL PASS）；坏 JSON 退 2。
- **跨哈希种子 PYTHONHASHSEED=1 vs 999 + 根目录转发壳/scripts 双入口**：产物
  字节一致。
- **v3 三件套断言**：artifacts 全绝对路径真实存在、summary 自身不入映射、
  sources.artifacts 键数与 artifacts 一致、空输入落盘含 sources/evidence。

## v4 增补（2026-12-20）：make_demo 收编进包（SELFTEST_OUT 纪律）

演示生成器收编为 `scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，
包内零二进制），收编版复测：good 三器 rc=0（A 器 assertions=6 pass=6；
E 器 bindings=6 covered=6 unbound=0；P 器 nanopubs=6 blocking=0）；
bad 三器分层退码（A/E 器 rc=1 全检出；P 器坏导出 rc=2 输入不可用）。
最小调用示例随包交付。
