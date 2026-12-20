---
name: nanopub-granularity-evidence-provenance-audit
description: |
  Nanopublication 断言拆解-证据绑定-来源链-导出四类可执行审计 Skill。围绕题面四问
  （拆得细/对得上/追得回/读得懂）提供 3 个纯标准库审计器：断言粒度（长度/复合句/条件保留/
  主体一致/过宽量词/受控词表）、证据对齐（逐字命中/定位复算/最小充分性/直接vs间接/覆盖率）、
  来源与导出（三层闭合/元数据有据/去重合并/机器可读 round-trip）。全部计数与判定脚本真实
  产出 CSV/JSON 对账产物，材料不足诚实标注，绝不虚构断言、证据或元数据。
---

# 阅读14｜Nanopublication — 四问可执行审计版 Skill（p5 v1）

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），
**当前工作目录通常不是包目录**，因此直接写 scripts/xxx.py 这样的相对路径会失败。

先确定包根 `SKILL_DIR` = 本 SKILL.md 所在目录：

```bash
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
```

之后**所有脚本一律用绝对路径调用**（包根与 scripts/ 下都有同名入口，二者等价）：

```bash
python3 "$SKILL_DIR/scripts/<脚本名>.py" <参数...>
python3 "$SKILL_DIR/<脚本名>.py" <参数...>      # 等价
```

本文档后续示例中的 `$SKILL_DIR` 均指上面确定的包根。

## 0. 运行契约（最高优先）

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`——result.json 的字段名与嵌套结构**逐字段原样落实**，一个不缺；`case_id` 从 case.json 原样读取，禁止自造。
2. 过程文件写 `/app/work/`；最终产物写 `/app/output/`（含 result.json 与全部对账产物）。
3. 只依据 `/input/` 实际文件执行；先 `ls /input/` 再读真实内容，**不依据错误的领域标签补造数据**。PDF 收到的是真实 PDF，无预抽取答案层。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token：**先落盘最小可用 result.json（status=partial），再逐步增强**；中断也有诚实部分产物。
5. 不虚构断言、证据、文献、作者、年份、DOI；材料外内容标 `unverifiable/gap`；无法判断不被写成事实。

## 1. 输入识别与四问对策

`ls /input/` → case.json、task.md 与科研材料（PDF/docx/文本）。读 task.md 确认任务动作；记录材料形态（文本层/扫描件/图表），决定抽取路径。

| 题面四问 | 基线病灶 | 本 Skill 可执行判据 | 审计器 |
|---|---|---|---|
| **拆得细** | 「复合句拆分并记录」纯文字要求 | 长度≤220；≥2谓词+连接词⇒compound_not_split；split_from 条件词必须进 qualifiers；subject 必须在断言/证据中；全称量词须原文**同范围**对应；relation 受控词表 15 项 | assertion_granularity_audit.py |
| **对得上** | 「无证据标 unverifiable」无最小性判据 | quote 逐字命中；char_start/end 切片==quote、paragraph/page 包含 quote 至少一种可复算；quote≤400 否则 evidence_not_minimal；indirect 必带 inference_basis；每断言至少一绑定 | evidence_alignment_audit.py |
| **追得回** | 「作者/年份(材料内可得)」无据核验 | 三层齐全+五要素；np_id/evidence_id/paper_id 链路闭合；content 来源的 authors/year/doi 逐个原文命中；missing 必须 null+reason；同论文元数据一致；version 多版本必填 | provenance_export_audit.py |
| **读得懂** | 无序列化校验 | JSON 严格解析（拒 NaN/Infinity）；键 snake_case；text/quote/title 字符串标量；dumps→loads round-trip 不变；同(主,关,客)重复必须 merge_of | provenance_export_audit.py |

## 2. 执行流水线（真实执行，逐步留痕）

### Step 1 材料清点与文本抽取
读真实材料，按段落切分建立 `paragraphs[]`（或 `pages{}`），记录每段字符偏移。扫描件无文本层⇒OCR 并标置信度；仍缺⇒gap 登记 + partial，不反推内容。产出 `source_inventory.json`（段落数/字符数/抽取路径/置信度）。

### Step 2 断言拆解（assertions.json）
逐段拆成单一可判断真假的断言：复合句按连接词/谓词拆分并记 `split_from`；条件限定（only when/在…下/at/with）必须进 `qualifiers`；每条配 subject/relation（受控词表）/object/confidence_basis。**先落盘再审计**：
```bash
python3 "$SKILL_DIR/scripts/assertion_granularity_audit.py" --assertions assertions.json --out /app/work
```
产出 granularity_audit.csv / granularity_summary.json / split_suggestions.json。FAIL 项按建议重拆，**不得放宽判据**。

### Step 3 证据绑定（evidence.json）
每条断言配最小充分证据：quote 逐字≤400 字符；locator 用真实字符偏移（`source_text.index(quote)` 计算，不手数）；直接证据 kind=direct，推论 kind=indirect + inference_basis 推理链；冲突显式 conflict_with。
```bash
python3 "$SKILL_DIR/scripts/evidence_alignment_audit.py" --evidence evidence.json --assertion-ids <全部np_id逗号分隔> --out /app/work
```
产出 alignment_audit.csv / locator_verification.csv / alignment_summary.json / trim_suggestions.json。

### Step 4 三元组序列化（nanopubs.json）
assertion/provenance/publication_info 三层组装；元数据只从材料正文/文件名取，metadata_source 三态如实标注；缺失字段 null+missing_reason；同(主,关,客)重复合并记 merge_of。
```bash
python3 "$SKILL_DIR/scripts/provenance_export_audit.py" --nanopubs nanopubs.json --out /app/work
```
产出 provenance_audit.csv / export_readability.csv / provenance_summary.json / version_recovery.json。

### Step 5 四件套交付与总对账
findings.json、assertions/evidence/nanopubs 三件 + 全部审计 CSV、run_log.md、scoring_sheet.csv。每步命令/输入/输出摘要/计数追加 `/app/work/run_log.md`。三器 blocking 合计>0 ⇒ status=partial 并列明，不得带病宣称 success。

## 3. 输出契约

result.json 顶层必须包含 case.json `output_contract` 的**全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<从 /input/case.json 原样读取>",
  "status": "success | partial | failed",
  "deliverables": {"assertions": "assertions.json", "evidence": "evidence.json",
    "nanopubs": "nanopubs.json", "granularity_audit": "granularity_audit.csv",
    "alignment_audit": "alignment_audit.csv", "provenance_audit": "provenance_audit.csv",
    "export_readability": "export_readability.csv", "findings": "findings.json",
    "run_log": "run_log.md", "scoring_sheet": "scoring_sheet.csv"},
  "reconciliation": {"granularity_blocking": 0, "alignment_blocking": 0,
    "provenance_blocking": 0, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```
（示意结构；正式字段以 output_contract 为准，上述为追加对账与诚实性字段。）

## 4. 数字门槛（交付前必须全部通过）

1. 断言 text ≤220 字符；复合句（≥2 谓词+连接词）必须拆分并记 split_from
2. split_from 含条件词 ⇒ text 或 qualifiers 必须保留条件（qualifier_dropped=0）
3. 全称量词（所有/always/all/never）须原文**同范围**对应，不得「别处有全称词」放行
4. relation ∈ 15 项受控词表；np_id/evidence_id 全局唯一；confidence_basis 非空
5. quote 逐字命中原文；char 切片==quote 或 paragraph/page 包含 quote（至少一种可复算）
6. quote ≤400 字符；indirect 必带 inference_basis；每断言至少一条绑定（unbound=0）
7. 三层齐全+断言五要素；paper_id/evidence_id 链路闭合；同论文元数据一致
8. metadata_source=content ⇒ authors/year/doi 逐个原文命中；=missing ⇒ 字段 null+reason
9. JSON 严格解析无 NaN；键 snake_case；标量字符串；round-trip 不变；重复断言 merge_of 登记

任一门槛未过：能修则修（修数据/修拆解，**不放宽判据**）；不能修则 gaps/needs_review 显式登记 + status=partial。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 扫描件无文本层 | OCR 标置信度；仍缺⇒gap+partial，不反推内容 |
| 原文无法访问 | 只用已提供材料；缺失元数据 metadata_source=missing+reason，字段 null |
| 证据跨图表 | locator 标 figure/table 编号+caption 逐字；无法定位⇒needs_review |
| 断言找不到支撑片段 | 显式 unverifiable，不补造证据；supports=false 必须 conflict 登记 |
| 断言与证据冲突 | 双方逐字登记 conflict_with，needs_review，不擅自取舍 |
| 复合句条件丢失 | qualifier_dropped FAIL⇒把条件补回 qualifiers 重审 |
| 全称量词过宽 | overbroad_quantifier FAIL⇒缩范围到原文同范围表述 |
| 元数据无据 | author/year/doi_not_in_source FAIL⇒改 missing+reason 或删值 |
| 重复断言 | duplicate_assertion_unmerged⇒合并记 merge_of 或差异化 qualifiers |
| 导出含 NaN/嵌套标量 | 严格解析退 2⇒修序列化，不得人工清洗冒充 |
| 空输入 | 三器均退 1 并写 empty_input summary，不报 ALL PASS |
| 坏 JSON/文件缺失 | 退 2 INPUT_UNUSABLE，明确报错 |
| 脚本依赖不可用 | 本 Skill 纯标准库无第三方；仍失败⇒逐条人工清点+run_log 说明口径 |
| 预算不足 | 按流水线优先落盘已完成步骤，result.json=partial 列明未完成步骤 |

## 6. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 三器真实跑过？blocking 合计=0（或 FAIL 已显式登记+partial）？
3. [ ] 每条断言单一可判真假？复合句已拆？条件限定保留？
4. [ ] 每条 quote 逐字+定位可复算（char 切片由 index 计算非手数）？
5. [ ] indirect 全部带推理链？direct/indirect 区分如实？
6. [ ] authors/year/doi 全部原文有据？missing 字段 null+reason？
7. [ ] 三层链路闭合？np_id/evidence_id/paper_id 无断裂？
8. [ ] JSON round-trip 通过？键 snake_case？无 NaN？
9. [ ] run_log.md 记录真实命令与输出？四件套齐全？
10. [ ] status 诚实（partial 不冒充 success）？无法判断不写成事实？

## 7. 效率约束

- 计数/比对/定位/统计一律脚本执行（scripts/ 已捆绑），不手算大表、不手数字符偏移。
- 单步产物落盘后再进下一步；重复读取同一文件用缓存摘要。
- 模型请求优先用于断言拆解与推理链写作，机械核验交给脚本。
- 三器均纯 Python3 标准库（json/csv/re/argparse），无第三方依赖、无网络。
- v3 对账三件套已下沉脚本（agent 无需手填）：三审计器 summary 自动含 `artifacts`（同目录产物绝对路径映射，排除 summary 自身）+ `sources`（输入与 artifacts 的 SHA256）+ `evidence`（计数/分布/定位核验通过数等同源统计）；空输入分支同样落含三件套的最小产物（status=empty_input，不虚报）。组装 result.json 时合并进顶层即可（§附）。

## 8. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ 科研材料 PDF/文本。
调用：按 §2 流水线执行 → `/app/output/result.json` + 三器审计 CSV + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","reconciliation":{"granularity_blocking":0,"alignment_blocking":1,"provenance_blocking":0,"all_pass":false},"needs_review":["a04 证据跨图表待人工定位"]}`（仅示意接口，不是任何真实案例答案）。

## 附：捆绑资源（真实可运行/可复用）

- `scripts/assertion_granularity_audit.py` — 断言粒度审计（G1-G8）
- `scripts/evidence_alignment_audit.py` — 证据对齐审计（E1-E7）
- `scripts/provenance_export_audit.py` — 来源链+导出审计（P1-P6）
- `vocab_and_fields.json` — 关系受控词表 15 项 + kind/metadata_source 词表 + 字段字典
- `assertion_samples.json` — 20 条断言样例（6 正例 + 4 坏例教学 + 10 关系模式示例，标注预期判定与教训）
- `README.md` — 用途/触发/契约速览/实测记录/缺陷清单/复用/边界

脚本均 UTF-8 Python3 纯标准库；用法与判据以脚本头部 docstring 为准；产物写入 --out 目录后移入 /app/output/。本地实测：正例 6 断言/6 绑定/6 nanopubs 三器全 PASS（18 项检查、11 个对账产物），坏例 4 组全检出（粒度 11/对齐 9/出处 14 blocking，NaN 导出退 2），空输入退 1、坏输入退 2，跨哈希种子 11 产物 SHA256 一致。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：v4 make_demo 收编实测（2026-12-20，合成演示非正式案例答案）

`scripts/make_demo.py`（收编版，产物走 SELFTEST_OUT/临时目录，包内零
二进制）：6 断言/6 绑定/6 nanopub + bad/empty 变体。good 三器 rc=0；
bad 分层（A/E rc=1 全检出，P 坏导出 rc=2）。最小调用示例随包交付。
