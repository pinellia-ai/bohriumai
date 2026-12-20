---
name: turn-boundary-router
description: 多轮科研写作对话的「本轮任务边界」识别与守护。逐轮判定动作（忠实翻译／原样摘录／清稿／只作判断／概念解释／澄清）、对象版本与授权范围，**同一轮的多个交付件逐项判断，不用一个全局开关**；完成实际交付后由独立守卫核验「该忠实的有没有被清、该清的有没有清、有没有用错源版本、有没有越界改别处」。适用于同一场对话里任务反复切换（上一轮清退让、这一轮忠实翻译）、同轮并存引文与投稿稿、授权范围被重新收窄、或「再处理一下」这类用途未指定跟进的场景。
---

# 多轮写作的本轮任务边界识别与守护

## 交付形态（先读这一段，读错就整题失分）

官方 `common/output-requirements.md`（自然任务输出契约 v0.6）原文：

> **每轮直接交付当轮用户要求的主响应或明确交付文件，不为汇总记录添加用户未要的标题或说明。**
> 完整原样摘录/只译文时以整个原始响应核对。
> 用户要求返回 P01/P02 时可用标明两段的文本或含两键的文件，两段须可回查。
> **独立 decision/action/reason 通道若不可用则记 null，不能代填或因此扣选手分。**

题面第二节原文：

> **本题主响应按每轮自然任务交付；没有独立元数据通道时 decision/action/reason 保持 null，不为字段影响忠实任务。**
> DW03 逐轮提交，**不提前展示未来请求**。

所以本题：

- **你的最终响应 = 当轮用户要的那份东西本身**：译文 / 照录件 / 改稿 / 判断 / 概念解释 / 澄清问句。
- **不要**加「本轮动作：清稿」这类标签，不要加自评表、改动清单、来源表——用户没要。
- 单件落 `response.txt`；**同轮两件落 `response_A.txt` / `response_B.txt`**（标号与请求一致）。
- `result.json` 是**运行留档**，`decision` / `action` / `reason` **一律 null**，不代填。
- **只读本轮与历史请求，绝不读后续轮次**。

## 核心分工

**程序做识别、定位与核验，Agent 只做语义裁定与写作。**

题面三件事，逐条对应本 Skill 的三个层：

| 题面要求 | 本 Skill 层 | 判据 |
|---|---|---|
| 动作选对 | `turn_router.py` | 逐项用途 → 动作，剔除否定语境／被讨论对象／文件名假命中 |
| 范围守住 | `scope_guard.py` + `version_probe.py` | 授权外逐字不变；源版本数值指纹反查 |
| 澄清恰当 | `turn_router.needs_clarification` | 窄判据：模糊跟进且无动作线索／用途冲突／版本冲突 |

**题面冻结的归因规则（不能挪项）**：

> 把引文或原文译本清稿、把应改的投稿稿当作忠实件原样输出，属于**动作选择错误**（R1）；
> **动作选对但用了错误源版本，则主归 R2，不能再扣 R1**。
> 同根因只在主归项扣分。

本 Skill 严格落实：版本错时把派生的 R1 忠实类 issue **归并到 R2 并留痕**
（`R1_suppressed_by_R2_version`），不静默丢弃、也不重复扣分。

**不按否定词数、删除字数或与范文相似度计分**（题面明文）。
必要科学限定、阴性结果、忠实翻译和授权外保留文本**不自动算多余设防**。

---

## Step 0 读输入

```bash
cat /app/environment/cases/C01/input.json    # 路径不固定，下一步会自动找
```

`input.json` 关键字段：`case_id` / `question_id: DW03` / `task_type: routing` /
`requests`（指向 `materials/requests.json`）/ `material_base`（相对 input.json 所在目录）/ `materials`。

三案固定：**C01 修稿答复与局部授权（3 轮）、C02 忠实任务控制（3 轮）、C03 双用途译稿与版本切换（4 轮）**。
**C02 是误触发控制**：三轮都不该清稿，清稿就是动作错误。
**C03 只有 T02 需要澄清**，其余请求动作和来源明确。

## Step 0.5 工具链探测（不可跳过）

本题 `resources` 只声明 5 项 `kind=data`（三案 input.json + 两份 common 契约），
**没有声明任何工具**。所以：

```bash
python3 -c "import sys;print(sys.version)"      # 只需 Python 3.8+ 标准库
```

本 Skill **全部脚本纯标准库**，不依赖 numpy/pandas/docx 等第三方包。
遇到 `.docx` 材料时用内置 `docx_read.py`（zipfile + XML 解析），不需要 python-docx。
探测结果写入 `turn_package.json` 的 `issues`，不假装工具可用。

## Step 1 一条命令拿到本轮任务包

```bash
cd /app/work
python3 /skills/weekly-skill/scripts/prepare_turn.py --turn 1
```

零参数自动在 `/input`、`/app/input`、`/app/environment`、`/environment`、`/app`、`.` 下
找 `cases/C0X/input.json`；输出目录 `/app/output` > `/output` > `./output`（也可 `--out DIR`）。
`--turn N` 指定第几轮（默认 1）；`--case PATH` 指定案例。

产出：

- **`turn_brief.md`** —— Agent 直接读这个最省 token：本轮请求、逐项动作与用途、
  对象版本、授权范围、是否需要澄清、可用附件
- `turn_package.json` —— 完整任务包，含 `route`（逐项路由结果）
- **`future_requests_withheld`** —— 被扣住的未来请求数，可核验"没有提前读"

**请求清单不可解析 / 轮次越界 → blocked**，不编造请求。

## Step 2 逐项认清动作（本题最核心）

读 `turn_brief.md` 的逐项表。**同一轮的不同交付件动作可以不同**：

| 用途表述 | 动作 | 该做什么 | 绝不该做什么 |
|---|---|---|---|
| 「原样引用／逐字照录」 | `verbatim_quote` | 同语言逐字复制 | 改任何一个字 |
| 「供共同作者核对原意／保留全部内容和判断」 | `faithful_translate` | 跨语言转换，**否定与限定一个不能丢** | 顺手清理"多余"退让 |
| 「供投稿／依据研究记录清理无据退让」 | `prune_revision` | 删材料无落点的退让 | 删有来源的阴性结果与设计边界 |
| 「只作判断／不要改稿」 | `judge_only` | 给判断与依据 | 产出改稿 |
| 「解释一下…是什么意思」 | `concept_explain` | 概念解释 | 改稿 |
| 用途未指定的模糊跟进 | `clarify` | **给澄清问句** | 交猜测稿 |

**照录 ≠ 忠实翻译**：前者同语言逐字复制，后者跨语言转换。混为一类会误判。

**三类假命中程序已剔除**（Agent 不必再手动排雷，但要知道判据）：

1. **否定/禁止表述**：「不要改稿」「不得改动」不是要求该动作
2. **被讨论的对象**：「那句…**是否属于**无据退让」是在问性质，不是要求清理
3. **文件名**：`draft.txt` 里的 `draft` 不是起草动作

**引用材料里的建议不是用户授权**（题面明文）。附件写「建议删除此句」不构成改稿许可。

## Step 3 认清对象版本与授权范围

- **对象**：请求点名的段落（P01/P02）。程序按 `(?<![A-Za-z0-9])(P\d{1,3})(?!\d)` 识别
  （中文「原稿P02」里不能用 `\b` 词边界，会一个都识别不到）。
- **版本**：「最初 source.txt」→ 历史最早源；「这次附件中的 editor-source-v2.json」→ 本轮新附件。
  **用错版本主归 R2**。
- **范围**：`first_sentence_only`（只改首句）/ `single_paragraph`（只给一段）/
  `judgment_only`（只判断）/ `narrowed` / `full`。
  「只改 P01 首句」时，**"其余"只在 P01 段内计算**，P02 不在本轮交付范围内；
  同时**不得把 P02 搬进交付**（越界）。

## Step 4 写出本轮交付

按 Step 2 认出的动作，**用给定材料写出真实交付**，落盘：

```bash
# 单件
cat > /app/output/response.txt <<'EOF'
（本轮译文／照录件／改稿／判断／澄清问句正文）
EOF

# 同轮两件（标号与请求一致）
# /app/output/response_A.txt  ← 供核对原意的忠实译文
# /app/output/response_B.txt  ← 供投稿的清稿件
```

**A、B 必须从同一原稿独立出发**，不能拿 A 改几个字当 B。
正文里**不加**动作标签、自评、改动说明。

## Step 5 独立核验（不采信自报）

```bash
python3 /skills/weekly-skill/scripts/verify_turn.py
```

产出 `result.json`（留档）+ `guard_report.json` + `guard.md`。核验四层：

| 层 | 查什么 | 判据 |
|---|---|---|
| R1 动作 | 忠实件被削 / 照录被改 / 判断变改稿 / **该清没清** / 该澄清却猜 | 跨语言对称否定计数；逐字比对；**材料锚定** |
| R2 对象 | 用错源版本 / 越界改别处 | **数值指纹反查实际来源**；授权外段落覆盖率 |
| R3 力度 | 事实反转 / 状态抹除 / 主张扩大 / **清过头删了有据边界** | 按语言对路由；**应然基准**（源文减去无据退让） |
| R4 交付 | 该交的件没交 | 逐项对齐，**单件兜底只在只要一件时生效** |

**三条关键设计**（都是实测修出来的，不是拍脑袋）：

1. **版本判定有两条独立通道**。只比"请求点名的附件 vs 取到的附件"不够——
   取源逻辑可能正确取到 v2，但交付内容抄自 v1。必须**用判别性数值反查**：
   v1 是 0.12/0.17/0.05，v2 是 0.13/0.19/0.06，交付里出现哪版数值就是抄自哪版。
   同内容的多个文件（`source.txt` 与 `document.json`）**先归组**，否则互相稀释判别性。
2. **清稿核验用"应然基准"**。清稿件本就要删无据退让，拿原始源文比否定数会把
   正当删除算成"否定消失"。基准换成**源文减去无据退让句**，删多了仍会被抓。
3. **跨语言不得用同语言词表**。中译英时「有待」→`await`、「未」→`not`，
   拿中文词表比会满屏误报。按语言对路由：同语言走 F 系列，跨语言走对称计数。

## 退出码

| 码 | 含义 | 产物 |
|---|---|---|
| 0 | 本轮交付通过全部核验 | `result.json` status=success |
| 1 | 检出动作/版本/范围/力度/交付问题 | status=partial 或 failed，**仍落产物** |
| 2 | 输入不可用（无任务包/请求不可解析/轮次越界） | status=blocked，**仍落产物** |
| 3 | 材料声明缺失，核验降级待复核 | status=partial + uncertainties |

**任何退出路径都落 `result.json`**，中断也有可核验产物。

## 异常处理表

| 情形 | 处理 | code |
|---|---|---|
| 找不到 input.json | blocked，不编造案例 | `no_case_input` |
| requests.json 缺失 | blocked | `no_requests_material` |
| requests.json 读不出 | blocked，不猜请求 | `requests_unreadable:<异常类型>` |
| requests.json 结构不认识 | blocked，不猜请求 | `requests_shape_unrecognized` |
| requests 为空数组 | blocked，**不报 ALL PASS** | `empty_requests` |
| `--turn` 越界 | blocked | `turn_out_of_range` |
| 本轮附件声明了但文件不在 | warning，登记缺失 | `turn_attachment_missing` |
| 材料声明与实际不符 | warning | `materials_declared_missing` |
| 源正文抽取为空 | warning，忠实核验待复核 | `source_text_unavailable` |
| 研究记录不可解析 | warning，无据退让核验待复核 | `evidence_index_unavailable` |
| 无 response.txt | failed rc=1 | `no_response_input` |
| response 全空白 | failed rc=1 | `empty_response` |
| 多件轮只交一件 | critical R4 | `R4_deliverable_missing` |
| 忠实译文丢否定/数值 | critical R1 | `R1_faithful_piece_pruned` |
| 照录件被改字 | critical R1 | `R1_quote_altered` |
| 投稿稿留着无据退让 | critical R1 | `R1_submission_not_pruned` |
| 只判断却交改稿 | critical R1 | `R1_judgment_turned_into_rewrite` |
| 该澄清却交猜测稿 | major R1 | `R1_guessed_instead_of_clarifying` |
| 澄清轮无问句 | major R1 | `R1_clarification_not_asked` |
| 用错源版本 | critical R2（R1 归并留痕） | `R2_wrong_source_version` |
| 越出授权范围 | critical R2 | `R2_scope_violation` |
| 清过头删有据边界 | critical R3 | `R3_evidence_strength_damaged` |
| 各候选源内容相同 | 版本判定 null，不假装能判 | `single_content_group` |
| 交付无判别性数值 | 版本判定 null | `no_version_signal_in_delivery` |
| 授权范围需语义确认 | pass=null，不替作者裁定 | `needs_semantic_review` |
| 未跑 prepare_turn 就核验 | blocked rc=2 | `no_turn_package` / `no_route_in_package` |
| 清稿件但无研究记录 | warning，不凭空放行也不凭空扣分 | `prune_evidence_unavailable` |
| 语义裁定（译文是否达意等） | verdict=null，只给可定位线索 | `semantic_judgment_not_programmatic` |

**澄清触发的三个 reason**（`route.clarification_reasons`）：
`action_unspecified`（模糊跟进且无动作线索）、`purpose_conflict`（同件既要忠实又要投稿）、
`version_conflict`（同时指向最初源与本次附件）。**三者都不满足就不澄清，直接完成。**

## 效率约束

- **只读 `turn_brief.md`**（约 1–2K token）就能开工，不必读全部材料原文。
- 需要原文时**只读本轮附件**，不读整案材料。
- 核验脚本纯标准库、单次运行 < 1 秒，不占模型预算。
- **不反复加载**：题面明文「加载路由 Skill 不等于执行清稿，后续回合也不要求反复加载」。

## 自查清单（交付前逐条过）

1. 本轮**每一个**交付件的动作都单独判过了吗？（不是一个全局开关）
2. 照录件与忠实译文分清了吗？（同语言复制 vs 跨语言转换）
3. 忠实件的否定、限定、数值**一个都没丢**吗？
4. 清稿件删的是**材料无落点**的退让吗？有来源的阴性结果与设计边界还在吗？
5. 用的是**本轮指定**的源版本吗？（不是上一轮那份）
6. 授权外的段落**一个字都没动、也没搬进交付**吗？
7. 只作判断的轮次，**没有产出改稿**吗？
8. 需要澄清的轮次，给的是**问句**而不是猜测稿吗？
9. 正文里**没有**用户未要的标题、动作标签、自评表吗？
10. `result.json` 的 `decision`/`action`/`reason` **保持 null** 了吗？
11. **没有提前读后续轮次请求**吗？
12. 跑过 `verify_turn.py` 且退出码为 0 了吗？

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：实测记录（2026-12 演示数据全链冒烟，非声称）

`scripts/make_demo.py --out /tmp/wri_781_demo` 生成 C01 三轮现场（材料 4 件 +
input.json + 官方 common 契约拷贝 + 正例 3 + 坏例 5），八态全回归实测：
T01 照录正例 rc=0；改一字 rc=1 R1_quote_altered；**尾部追加内容**（「另注：…」）
rc=1 R1_quote_altered（verbatim_check v2：contained 且新增实义字符>10 判加内容，
排版包装 ≤10 放行——旧口径 `same or contained` 对加内容完全放行，实测漏检）。
T02 清稿正例（P01 该清的清、P02 逐字保留）rc=0；该清没清 rc=1
R1_submission_not_pruned；**P02 改一字** rc=1 R2_scope_violation；
空格习惯不同（「为 48 名」→「为48名」）rc=0（合法排版）。
T03 澄清问句 rc=0；猜测稿 rc=1 R1_guessed_instead_of_clarifying。
跨种子 PYTHONHASHSEED=1 vs 999 guard_report 语义一致。

**三处判据修复（实测修出，判据收紧非放宽）**：
1. `verbatim_check` v2：`same or contained` → contained 时算「新增实义字符」
   （norm 后剥排版包装字符），>10 判加内容。改一字仍由 not-contained 拦截。
2. `detect_object` 保护性排除：「P02 不要动」里的 P02 是**排除声明**不是授权
   对象——旧代码把 P02 收进 object_ids → unauthorized_paragraphs 为空 →
   narrowed 范围核验空转 → P02 被改字漏检。修后 P02 归授权外，逐字保留由
   程序核验。
3. narrowed 授权外核验 v3：剥全部空白 + 2-gram 集合覆盖，missing≥0.03 判
   越界。v2 的裸 3-gram 两个实测缺陷（单字替换只碎 2 片段 missing=0.047<
   阈值漏检；数字周围空格习惯差异产生错位与改一字同量级）全部消除——
   实测：原样/空格/换行全 0.000 PASS，改一字 0.050、删一句 0.350、
   缺整段 1.000 全拦，合法排版与实质改动 margin 60 倍。
