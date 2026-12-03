# slide-gen-editor-iterative — 学术 PPT 生成与编辑 Skill（可迭代、可回退）

## 用途

学术页面的生成、内容编辑、图表插入与演示稿迭代。核心是**取舍与重排**：哪些结果单独占页、方法压到几条、图几先出现、一页几个要点。

本题与"论文转 PPT"的区别在于**编辑迭代**：不是产出一份静态 deck，而是要求**每一轮改动可追溯、每个版本可回退、母版没被动**。因此审计分两层：

- **工单与内容层 W1–W6**：requested mode / total slide count / source preservation / template inheritance 四要素逐项实测核对；
- **迭代与回退层 E1–E5 + F1**：编辑史三要素、每轮对应真实快照、交付版明确、**每个版本回退路径真实可用**、术语跨版本锁定、PDF 页数一致。

不负责：论文精读与文献综述、科研绘图可视化算法、文字润色、PPT 软件开发。

## 触发语句示例

- "按这份工单把 starting-deck 适配到 target-template，总页数 12 页，源内容保留方法细节与关键数值。"
- "把第 3 页压缩成 3 个要点、第 2 页换成评审版口径，每轮存版本快照，改坏了能退回去。"
- "帮我核验母版是不是真的没被动、是不是真用了占位符而不是文本框堆砌。"

## 输入清单（本期三件套）

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract` | 必需 |
| `/input/material.json` | 源材料 | status=failed |
| `/input/artifacts/slide-workorder.json` | **工单四要素** | 无法逐项核对，登记 |
| `target-template.pptx` | 目标模板（真实文件，python-pptx 原生打开） | `template_adapt` 模式判 FAIL |
| `starting-deck.pptx` | 编辑起点（建立变更前基线） | `edit`/`template_adapt` 模式判 FAIL |
| `edit_history.csv` | 列 `round,version,page,change,reason,term_kept` | 编辑模式判 FAIL |
| `versions/` | `v1/ v2/ …` 每个子目录含**真实非空快照文件** | E2/E4 判 FAIL |
| `terms.json`（可选） | `{"locked": [...], "numbers": {...}}` | E5 标 WARN，一致性未校验 |

**不凭文件名猜测内容**——模板与起点一律真实打开读取母版/版式/占位符。

## 调用步骤

1. **Step 0**：`ls /input/` → 读三件套，记录 `case_id`、受众/时长/页数约束；工单四要素逐项登记到 plan。编辑任务先记录原 deck 基线（页数/结构/内容摘要）。
2. Step 1 页面生成（每页叙事角色 + 唯一主张，outline 先落盘）→ Step 2 四类编辑指令（压缩/扩写/换受众/换语言，术语表锁定）→ Step 3 图表插入（区分可重绘 vs 只能引用原图）→ Step 4 每轮版本快照 + 回退路径。
3. Step 5 模板约束内成稿（**改页不改母版**）+ 导出 PDF。
4. Step 6 真实运行 `edit_track_audit.py` + `reconcile.py`。
5. **存在 FAIL 即不得宣称可交付**（退出码 1）→ 修完重跑。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `edit_track_audit.py` | `python3 scripts/edit_track_audit.py workorder.json --history edit_history.csv --versions versions/ --pptx presentation.pptx [--baseline starting-deck.pptx] [--template target-template.pptx] [--pdf presentation.pdf] [--terms terms.json] [--min-font 14]` | `edit_audit.csv`、`edit_summary.json`、`counts.json` | **有 FAIL → 1**；输入缺失/列错位 → **2** |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` | 有 FAIL → 1；无可核项 → 2 |

审计脚本只读 OOXML（`zipfile` + `ElementTree` + `hashlib`），**无第三方依赖**；生成 pptx 用 python-pptx（评测环境预装）。

### 工单与内容层 W1–W6

| 规则 | 检查点 | 判级 |
|---|---|---|
| W1 | requested_mode 合法；edit/template_adapt 必须有真实可读起点文件 | FAIL |
| W2 | **实测** `ppt/slides/slideN.xml` 页数 vs 工单 `total_slide_count` | 不符 FAIL |
| W3 | content_map 每页有 `source_locator`；`must_keep` 项**在成稿正文实测命中** | FAIL |
| W4 | **slideMaster SHA256 与模板/起点比对** + 每页真实存在 `p:ph` 占位符 | FAIL |
| W5 | 遍历 `a:rPr/@sz` 取**实测最小字号** | < 下限 FAIL |
| W6 | `notesSlides` 文本非空条数 ≥ 页数 | FAIL |

### 迭代与回退层 E1–E5 + F1

| 规则 | 检查点 | 判级 |
|---|---|---|
| E1 | edit_history 每轮 `page/change/reason` 三要素齐全 | FAIL |
| E2 | **每轮编辑都有对应 `versions/<v>/` 真实非空快照** | 缺失/空目录 FAIL |
| E3 | `delivery_version` 已声明且其快照真实可用 | FAIL |
| E4 | **每个版本目录都含有效快照文件 → 回退路径真实可用** | 不可回退 FAIL |
| E5 | `locked` 术语在成稿与各版本快照中一致 | 成稿丢失 FAIL / 历史漂移 WARN |
| F1 | PDF 真实页数（数 `/Type /Page`）与 pptx 一致 | 不符 FAIL |

### 关键防呆（本地实测发现并修复的真实缺陷）

`_rels` 链接 slideLayout 是 python-pptx **无条件写入**的——把占位符全删、改用文本框后，layout 链接**仍然存在**。初版判据 `无 p:ph 且未链接 layout` 因此放过了纯文本框堆砌（坏例 W4 误判 PASS）。

**定稿改为只认 `p:ph` 真实存在**，layout 链接不足以证明模板继承。修复后坏例 W4 正确判 FAIL。

## 本地实测行为（演示数据，非正式案例答案）

用 python-pptx 真实生成的模板/起点/成稿端到端跑通：

- **正例**（4 页、20pt、有备注、v1/v2 真实快照）：**12 项检查 11 PASS + 1 WARN**（未提供 PDF），`deliverable_ready=true`，退出码 0。W4 实测 `4/4 页真实使用 p:ph`，母版 SHA256 与 target-template 一致。
- **坏例**（5 页 vs 工单 4 页、10pt、0 备注、纯文本框、v3 空快照、术语丢失）：**9 个 FAIL 全部精准检出** —— W2 页数不符、W3 must_keep 未命中、W4 无占位符、W6 备注 0 条、W5 字号 10pt、E2 快照缺失、E3 交付版快照为空、E4 v3 不可回退、E5 锁定术语丢失；退出码 1。
- **对账**：正例 `reconcile` **ALL PASS**；坏例 `slides_measured(5) == workorder.total_slide_count(4)` 判 **FAIL**，退出码 1。

## 输出契约速览

**本期根字段**（以运行时 `output_contract` 为准，一个不缺）：`case_id` / `status` / `editable_source` / `export_artifact` / `content_map` / `compliance_checks` / `exceptions`。

- `editable_source` → **`/app/output/presentation.pptx`**（本期指定文件名，原生可编辑）
- `export_artifact` → `/app/output/presentation.pdf`（真实导出）
- `content_map` → 每页内容→源材料定位映射
- `compliance_checks` → 工单四要素逐项 PASS/FAIL + 证据（实际页数 vs 要求页数等）
- `exceptions` → 缺失、冲突、字体替换等异常登记

**审计字段**（Step 6 脚本产出）：`edit_audit_file` / `audit_counts` / `pptx_measured`（slides、placeholder_slides、textboxes_only_slides、min_font_pt、notes_nonempty、masters）/ `pdf_measured_pages` / `versions_found` / `deliverable_ready` / `blocking_failures` / `reconciliation`。

另交付 plan、claim-source、time、change 四类记录文件于 `/app/output/`；`edit_history` 与 `versions` 快照一一对应。

## 异常速查

| 情况 | 处置 |
|---|---|
| 源材料与指令冲突（要求扩写但无材料） | 按最小扩写处理并登记 |
| 图表只有截图无数据 | 引用原图，标 `original_image`，**不伪造重绘** |
| 编辑改坏母版 | 立即回退版本快照，重新隔离改动（W4 会抓出哈希变化） |
| edit_history 缺列/行错位 | 脚本**退出 2**，先修输入再跑 |
| 未提供 pptx/PDF/快照 | 相应规则标 WARN/FAIL 说明，**不凭声明判 PASS** |
| 存在 FAIL | `deliverable_ready=false` + `blocking_failures` 列明，不得宣称可交付 |
| 预算不足 | outline + 核心页落盘 partial，编辑史随改随记 |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 复用说明

`workorder.json` + `edit_history.csv` + `versions/` 这套结构可迁移到任何**需要版本审计的文档编辑场景**（合同修订、报告多轮评审、设计稿迭代）。**母版 SHA256 比对 + `p:ph` 占位符实测 + 快照可用性校验**可独立用作文档交付前的"改动范围与回退能力"体检工具，无需安装 Office。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流与本期三件套契约基础上**新增本题专属 `edit_track_audit.py` + `reconcile.py`**（W1–W6 工单实测 + E1–E5 编辑迭代与回退核验 + F1 PDF 页数），把原先描述性的"版本可比对可回退"改为读真实文件、逐规则可核对的审计表；并在实测中发现并修复了"layout 链接冒充模板继承"的判据缺陷。自查清单见 SKILL.md §6（12 条）。