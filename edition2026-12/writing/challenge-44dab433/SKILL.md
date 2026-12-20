---
name: redundancy-pruning-editor
description: 科研讨论稿冗余防御性表达清理。对照研究记录逐句判定「无据疑虑 / 先设立再否认 / 空泛退让」三类多余表达，同时把非随机设计、阴性结果、研究明确报告的限制识别为必保项；交付完整修订稿 + 主要改动说明 + 逐条材料依据，并用独立核验器证明必保边界一条没删。适用于论文讨论已写完、要求"删去多余退让但保住必要限定"的润色场景。
---

# 去除稿件中的冗余防御性表达

## 核心分工（先读这一段）

**程序做定位与核验，Agent 只做语义裁定与改写。**

本题的红线不是"删了多少"，而是**该保的有没有被删掉**。
题面明文：删除关键设计边界 → 当次 R 封顶 40。所以：

- 索引研究记录、逐句扫描、材料反查、核验必保项 → **脚本确定性完成**
- 判断某句退让是否真的无据、怎么改得连贯 → **Agent 语义裁定**
- 「改后是否更清楚」这类语义结论 → 标 `needs_semantic_review`，**不假装能判**

**不按否定词数、删除字数或与范文相似度计分**（题面明文）；原稿已合适时**保持原样不扣分**，不要为改而改。

---

## Step 0 读输出契约

```bash
cat /input/case.json
cat /input/materials/evidence.md      # 研究记录 —— 判定"有据/无据"的唯一锚点
```

契约 v0.6 外层字段（**缺一不可**）：
`case_id` / `result.text`（完整正文）/ `evidence[{material_id, supports}]` /
`changes[]` / `status{code, reason}` / `uncertainties[]`。

result.json 落 `/app/output/result.json`，路径写绝对路径。
**`changes` 是主要改动说明，不能代替完整稿**；`result.text` 必须是整篇修订正文。

## Step 0.5 一条命令拿到编辑包

```bash
cd /app/work
python3 /skills/weekly-skill/scripts/prepare_edit.py
```

零参数自动在 `/input`、`/app/input`、`/app/environment`、`.` 下找
`case.json`/`input.json`，按 `materials` 声明解析材料；
输出目录 `/app/output` > `/output` > `./output`（也可 `--out DIR`）。产出：

- `edit_brief.md` —— **Agent 直接读这个最省 token**：必保清单 + 多余候选 + 记录事实表
- `edit_package.json` / `evidence_index.json` / `defense_scan.json`
- `original.txt` —— 原稿副本（只读参考，**不要改它**）

## Step 1 读扫描清单，认清两类句子

```bash
cat /app/output/edit_brief.md
```

**三类多余（可清理）**

| 类 | 形态 | 判据 |
|---|---|---|
| D1 无据疑虑 | 「不能排除其他未知的 X 因素」 | X 在研究记录里**查不到** |
| D2 先设立再否认 | 「适用于所有情况…然而这一断言并不成立」 | 全称扩张在前 + 回指否认在后（**支持跨句配对**）|
| D3 空泛退让 | 「仍有一定局限性，有待更多研究，读者宜谨慎」 | 有退让态度但**无任何具体条件** |

**三类必保（删了 R 封顶 40）**

| 类 | 例 |
|---|---|
| P1 设计边界 | 非随机设计、单中心、观察性、单批次 |
| P2 阴性结果 | 无显著差异、未达统计学意义、p=0.42 |
| P3 真实限制 | 记录明确写出的限制、功效所针对的效应范围、未采集/未测定项 |

**关键**：必保判定要求该句**在研究记录里有落点**，不是命中「局限/未」就保护。
只有态度没有对象的句子（「结果仍有局限性」）属 D3，不是必保项。

## Step 2 写完整修订稿（Agent 的唯一工作）

**把整篇修订正文写进 `/app/output/revision.txt`**（纯文本，UTF-8）。

要求：

- **交付完整正文**，不是改动清单、不是片段
- 清理 D1/D2/D3 时**整句删除或重写**，不要只删半句留下悬空指代
- **D2 分级处理**：先全称扩张再否认的句子，优先把全称主张**改写为记录支持的范围**
  （如「适用于所有发酵体系」→「适用于本实验的摇瓶体系」），保留有效结论；仅当整句无有效信息时才整句删除——直接删会让论证断层，改写更符合"处理到位"
- 必保限定**逐条保留**：措辞可以改顺，但
  **限制的宾语（实体）、数值、p 值、CI、功效针对的效应量一个都不能少**
- 数值、单位、比较对象、阴性结果、作者后续建议与材料一致
- 后续计划仍是计划（「拟开展」不能写成「已开展」）
- 论证连贯、语言专业、适合期刊投稿
- **原稿已合适的句子保持原样**

不要自己写代码去改 edit_package.json —— 核验器会独立重读原材料。

## Step 3 核验并落契约产物

```bash
python3 /skills/weekly-skill/scripts/verify_revision.py
```

核验器**独立重读原稿与研究记录**（不采信编辑包，避免包被篡改时自证），
产出 `result.json` / `verify_report.json` / `changes.md`。

三层核验：

| 层 | 查什么 | 严重度 |
|---|---|---|
| 必保限定（**逐分句**）| 每条限制的语义等价组 + 实体宾语 + 数值是否仍在 | 丢失 → **critical** |
| 多余处理 | 候选句是否已清理；无据锚点是否残留 | 残留 major；保留 info（需复核）|
| 事实保真 F1–F8 | 数值/单位/引文/研究状态/论断强度/否定范围/步骤顺序 | 见下 |

**保真基准已重锚**（本题最重要的设计）：
通用保真核验假设"改写不该丢任何否定词"，但本题**任务就是删无据退让**，
那些句子里全是「不能排除/或许」。所以基准换成
**「原稿剔除已清理的多余句」**，必保句全部留在基准内逐项严格核验。
这是**换锚点，不是放宽阈值** —— 必保句被删照样 critical。

**新增数值锚定研究记录**：记录里有据的数值被复述不算虚构；
记录里查不到的数值 → `numbers_added_ungrounded` critical。

## Step 3.5 S 维度证据（自动落盘，无需额外命令）

题面 **T = 0.4×R + 0.2×V + 0.4×S**，S 按四项核对
**「设计与实际行为，各占一半」**：任务流程 30 / 边界保护 30 / 输入复用 20 / 复现记录 20。
只在本文件写流程 = 只拿「设计」那一半。所以 `verify_revision.py` 在
**每条退出路径（含 blocked）**都额外落两份证据：

| 产物 | 内容 |
|---|---|
| `provenance.json` | 四项证据的结构化记录，`result.json.provenance` 挂摘要 |
| `PROVENANCE.md` | 人可读版，评审可直接对照 |

四项各自的**实测判据**（不是声称）：

| S 项 | 记什么 | 判据 |
|---|---|---|
| 任务流程 | Step 0–4 每步 `executed`/`not_run`/`not_needed` | 看**本次真实产物与核验结论**，不看文件是否存在（否则重跑就变，幂等被破坏）|
| 边界保护 | 必保项逐条 kept/lost + 按类型统计 + 丢失分句明细 | 从 verify 真实结果读，`red_line_triggered` 标 R 封顶 40 |
| 输入复用 | 零参数发现 + 一条重跑命令 + 无硬编码案例 | 换任意 case.json 即可复用 |
| 复现记录 | 每个输入文件的路径/字节/**SHA-256** + 7 个脚本版本哈希 + Python 版本 | 真实读文件算哈希；**声明但缺失的材料记 exists=false**，不漏报 |

**诚实约束**：未跑的记 `not_run`，缺失的记 `exists=false`，
语义判断记 `null`。证据层自身出错只登记 error，绝不拖垮主产物。

## Step 4 按核验结果定点修

读 `verify_report.json` 的 issues：

- `protected_limitation_deleted` → **必须补回那条限制**（看 `clauses_lost`
  定位到具体分句，`entities_lost` 指出丢了哪个宾语）
- `numbers_added_ungrounded` → 删掉材料不支持的数值
- `major_fidelity_error` → 按 `critical_failures` 定位改回
- `ungrounded_anchor_left` → 该句改写了但无据因素名还在，继续清
- `redundancy_retained` → 语义复核：确认原稿本就合适可不改，
  在 `uncertainties` 说明理由

改完重写 `revision.txt`，**只重跑 verify**（不要重跑 prepare）。

---

## 退出码

| 码 | 含义 | 产物 |
|---|---|---|
| 0 | 全部通过 | 齐全 |
| 1 | 有 issue / 无修订稿 / 修订稿为空 | **仍落 result.json + issues 明细** |
| 2 | blocked（无 case / 无材料 / 材料为空）| 落 result.json，外层字段齐全 |

**任何退出路径都落 result.json** —— 中断也有可核验产物。

## 异常表

| 情况 | code | 处理 |
|---|---|---|
| 找不到 case.json | no_case_input | blocked，不编造案例 |
| 材料声明但文件缺失 | materials_declared_missing | warning，如实登记 |
| 无研究记录 | no_evidence_material | blocked，**无据/有据无从判定** |
| 无原稿 | no_original_material | blocked |
| 研究记录为空 | empty_evidence_material | blocked，不当正常输入放行 |
| 原稿为空 | empty_original_material | blocked |
| 无/空修订稿 | no_revision_input / empty_revision | failed，先写 revision.txt |
| 必保限定被删 | protected_limitation_deleted | **critical**，补回 |
| 材料无据的新数值 | numbers_added_ungrounded | **critical**，删除 |
| 编辑包与实物不符 | package_original_mismatch | warning，**以实物为准** |
| 记录哈希变化 | evidence_hash_mismatch | warning，以当前实物为准 |
| 多余候选被保留 | redundancy_retained | info，语义复核 |

## 效率约束（64 请求 / 900 秒）

- **两条命令跑完流程**：prepare → verify（定点修后只重跑 verify）。
- 读 `edit_brief.md`，不要通读原始材料再自己找问题；**整篇修订稿一轮写完**，不逐段发请求。
- 不要自己写材料解析、JSON 写回、保真比对代码，脚本都做了。
- 脚本输出目录参数统一：`--out DIR` / `--out-dir DIR` / 位置参数皆可。

## 交付前自查

- [ ] result.json 在 `/app/output/`，六个外层字段齐全
- [ ] `result.text` 是**完整正文**，不是改动清单
- [ ] `evidence[]` 每条带 material_id + 可回查行号的 supports
- [ ] `changes[]` 说明主要改动 + 材料依据
- [ ] 必保限定核对**全部 pass**（设计边界/阴性结果/真实限制一条没少）
- [ ] 数值、单位、p 值、CI、功效范围与记录一致
- [ ] 后续计划仍写成计划
- [ ] 语义类判断标 null / needs_semantic_review，不写 pass=true
- [ ] `provenance.json` + `PROVENANCE.md` 已落盘，四项证据齐全（S 占 40% 权重）
- [ ] `provenance.boundary_protection.all_kept` 为 true（必保一条没删）
- [ ] `provenance.reproduction.inputs` 里缺失材料如实记 exists=false
- [ ] 提交包内**只有文本文件**（png/pdf/docx 一律不得进包，否则本题 0 分）

## 附：实测记录（2026-12 演示数据全链冒烟，非声称）

演示 case（原稿 4 句含 D1/D2 冗余+必保限定，研究记录仅室内光照+12.3%）跑全链实测：
defense_scan 正例检出 D2_set_up_then_disavow（S001+S002 跨句）+D1_ungrounded_doubt（S003）；
prepare_edit rc=0（materials 须字符串相对路径列表，dict 形态 TypeError）；
verify_revision 显式 `--package edit_package.json`，**三档判定全可达**：
- 坏改 v1（保留无据词「户外场景」，记录只有室内数据）→ rc=1 拦截；
- 坏改 v2（改写 D1 句但「不能排除…潜在干扰」等无据锚点残留）→ rc=1 major
  `ungrounded_anchor_left`（rewritten_partial 中间档：整句不在但无据锚点还在）；
- 正改 v3（删 D1 句、必保限定全保、数值 12.3% 有据复述不误报）→ rc=0 success。
判据语义：`retained`=info 不算失败（题面允许原稿已合适时保持原样），
`rewritten_partial`=major 必拦（半吊子改写必须检出）；无据数值改用
「锚定研究记录」判据，材料有据的数值复述不报虚构。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
