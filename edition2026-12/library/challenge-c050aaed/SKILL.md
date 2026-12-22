---
name: annotation-library-provenance
description: |
  阅读批注与知识沉淀（真实文件库修复版）。批注逐条逐字回链原文页与位置，笔记论断必须有
  独立于引文的判断与支撑锚点，关联必须有可核验依据并拦过度连接，沉淀条目必须被真实问句
  检索到并回链原文。同时修复文件库：哈希清点、别名归并、管理性版本血缘、跨版本批注迁移、
  跨机器可复现 diff。全部判定由捆绑脚本真实执行产出 CSV/JSON 对账产物；材料不足诚实降级，
  绝不虚构文件内容、版本修订或运行结果。
---

# 阅读批注与知识沉淀 — 文件库溯源版 Skill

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

## 0. 运行契约（最高优先，先做再想）

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`。result.json 的字段名与嵌套
   结构**逐字段原样落实**，一个不缺；`case_id` 从 case.json **原样读取**，禁止自造。
   若 output_contract 未给某字段，不得擅自增删其已定义字段。
2. 过程文件写 `/app/work/`；最终产物写 `/app/output/`（result.json + 全部对账 CSV/JSON）。
3. **先 `ls -la /input/` 再读真实内容**。不依据文件名/领域标签猜测材料。
   PDF 必须读真实 PDF（无预抽答案层）；抽不到文本就如实标无文本层。
4. 预算 **64 请求 / 900 秒 / 单响应 16384 token**：
   **先落盘最小可用 result.json（status=partial），再逐步增强**。中断也要有诚实部分产物。
5. 不虚构数据、文献、实验状态、软件状态。材料外内容标 `unverifiable` / `gap`。
   可编辑 Office/图形产物须附**真实渲染** PDF/PNG 预览。

## 1. 输入识别：两条路，先判形态再动手

本期组织方授权的实际输入是**真实文件库修复**（约 9 份文档 + 别名 + 管理性版本注记 +
元数据 + 检索问题 + 恢复/索引操作），并明确**不发明原始 PDF、私有 Zotero 账户、
出版社修订或语义金标准**。因此：

| 输入形态 | 判据 | 走哪条路 |
|---|---|---|
| **A 文件库型**（本期主路） | `/input/` 有多份文档 + 目录层级 + 重复副本/别名/版本注记 | §2 全流程，重点 Step 1/2/6/7 |
| **B 批注材料型** | 给了带批注的 PDF/docx/网页剪藏 + 批注清单 | §2 全流程，重点 Step 3/4/5 |
| **A+B 混合** | 两者都有 | 全流程七步都跑 |

**绝不做的事**：输入里没有 PDF 批注层时，不得凭空"提取批注"；没有版本注记时，
不得编造版本先后；没有颜色图例时，不得臆造颜色含义。

```bash
ls -la /input/ && cat /input/case.json && cat /input/task.md
find /input -type f | head -50
```

## 2. 执行流水线（七步，每步真实执行并留痕）

每步执行后把 **命令 / 输入 / 输出摘要 / 计数 / 退出码** 追加到 `/app/work/run_log.md`。

### Step 1 文件库清点（真实哈希 + 权限 + 类型）
```bash
python3 "$SKILL_DIR/scripts/library_inventory.py" --root /input --out /app/work \
    [--aliases aliases.json] [--versions version_notes.json]
```
按**真实字节头**判类型（不信扩展名）：`%PDF-` / `PK\x03\x04` / OLE2。
读 PDF 页数与元数据（pypdf，缺失时字节粗读并标 `byte_scan_approx` 精度受限）。
产物：`inventory.csv`（每文件 sha256/字节/权限/可读性/类型/元数据）。
**权限不足、加密、损坏容器一律如实登记进 `recovery_plan.csv`，不猜内容。**

### Step 2 别名归并与版本血缘
同一脚本产出 `aliases.csv` + `version_lineage.csv`。三条硬纪律：
- **同 sha256** 才判重复下载并归并；**哈希不同一律不归并**，按版本差异保留独立。
- canonical **必须是真实文件，不能是软链接别名**（否则主记录指向链接，交接即断）。
- 版本注记是 **administrative 管理性证据**：只登记注记原文与出处，
  **绝不据此声称内容层面的科学修订**。注记类型越界（如 publisher_revision）脚本直接阻断。
- 无注记且无日期 → 版本先后标 `unknown`，**不以 mtime 定论**（mtime 随复制而变）。

### Step 3 批注锚点回链（题面头号失分点）
```bash
python3 "$SKILL_DIR/scripts/annotation_anchor.py" --annotations annotations.json \
    --sources /input --out /app/work [--color-legend legend.json]
```
每条批注登记 `{anno_id, file, page, type, color, quote(逐字), comment}`。
**七级锚点判定**：`exact / whitespace / cross_page / truncated / wrong_page /
paraphrase / mismatch`（另有 `missing / too_short / no_source_text / ocr_low_confidence`）。
- 声明页找不到但别页找到 → `wrong_page` **阻断**（这就是锚点错位）。
- **逐字命中也要查右边界**：片段未以句末标点收尾且原文还有续文 → `truncated` 阻断。
  （前缀合法但句子被切断，是最隐蔽的锚点残缺。）
- 转述冒充原文（词覆盖 ≥0.80 但非逐字）→ `paraphrase` 阻断。
- OCR 置信度 < 0.85 → 强制降级，**不得判 exact**。
- 类型必须落在 `highlight/underline/strikeout/margin_note/handwritten/web_clip/
  free_text/sticky_note`；笼统写 `annotation/note/批注` 判**类型丢失**阻断。
- 颜色语义**只在给了图例时**解释；无图例标 `no_legend`，图例中无定义标 `unmapped`。

### Step 4 笔记结构化（防退化为摘抄）
每条笔记 `{kid, question|method|conclusion|reusable|doubt, support_anno_ids, tags, quote}`。
（完整 schema 见包内 `schema/note_schema.json` 可复用资源，字段约定与判定规则一致。）
- 必须有 schema 槽位 **且** 至少一个支撑 anno_id，该锚点在 Step 3 中**非 blocking**。
- **判词必须独立于引文**：某槽位有 ≥30% 自有内容（不在引文里）才算真判断。
  把原文照抄进 `conclusion` 槽只是套 schema 壳，仍判 `degraded` 阻断。
- 材料外联想标 `external` + `external_reason`，不入库为事实。

### Step 5 知识关联（拦过度连接）+ 真实检索
```bash
python3 "$SKILL_DIR/scripts/note_link_retrieve.py" --notes notes.json --links links.json \
    --anchors /app/work/anchors.csv --questions questions.json --out /app/work
```
- 每条边给 `basis_kind`（supports/contradicts/extends/shares_entity/same_source）+ 依据。
- `shares_entity` 类必须有 **≥2 个非停用共享实体**，否则判 `over_link` 阻断。
  停用域含**路径碎片**（papers/pdf/notes）与英文虚词——否则所有同源 PDF 笔记
  会因共享 `papers/pdf` 连成一片，那是换个形式的过度连接。
- 声明的共享实体必须在两端**实体域（正文+标签+来源+引文）**真实出现，防编造依据。
- `contradicts` 必须标 `needs_review` 待人工确认。
- 过度连接双判据：**平均度 > 6** 为主，密度阈值随图规模自适应（n<12 放宽至 0.60，
  因为 5 节点一棵树密度就 0.4，固定阈值会误报）。
- 检索走**词形/标签 + 中文 2-gram 双通道**（中文问句检索英文标签必需）。
  每问记 `hit_kids / traceable_kids / recall / state`；
  零召回记 `recall_gap`、命中无原文支撑记 `false_recall`，并写明处置方式。

### Step 6 跨版本批注归并（防版本串味）
```bash
python3 "$SKILL_DIR/scripts/version_merge_repro.py" merge --annotations annotations.json \
    --sources /input --target-file <新版相对路径> --out /app/work
```
三档裁定，**全部基于逐字片段在目标版本的实际命中**：
- `carried` 同页仍在 → 可迁移；`moved` 仍在但页码变 → 迁移并**重映射页码**；
- `lost` 目标版本找不到 → **不迁移**，标 `lost_in_target` 待人工确认。
**绝不因"同一文献"就无条件把批注搬到新版**——那正是版本串味。
目标版本无文本层 → 全部标 `unverifiable`，退出码 3，交付须标 `merge.status=cannot_verify`。

### Step 7 可复现性核验（防换机器结果不同）
```bash
python3 "$SKILL_DIR/scripts/version_merge_repro.py" repro --run-a <runA> --run-b <runB> --out /app/work
```
逐文件 sha256 + 逐行 diff，四档分类：
`identical / volatile_only（仅时间戳与结构标点）/ changed（实质差异）/ presence_mismatch`。
并核对两次运行的 `script_version` 是否一致。
**确定性纪律（实测踩过坑）**：所有集合遍历必须 `sorted()`；schema 槽位用**有序元组**
不用 `set`——Python 哈希随机化会让 `set` 遍历顺序跨进程变化，产物就不一致。

### Step 8 四件套交付
`result.json` + 全部对账 CSV + `run_log.md` + `scoring_sheet.csv`。

## 3. 输出契约

result.json 顶层必须包含 case.json `output_contract` 的**全部字段**（原样字段名），
`case_id` 原样，并追加以下对账与诚实性字段：

```json
{
  "case_id": "<从 /input/case.json 原样读取>",
  "status": "success | partial | failed",
  "deliverables": {
    "inventory": "inventory.csv", "aliases": "aliases.csv",
    "version_lineage": "version_lineage.csv", "recovery_plan": "recovery_plan.csv",
    "anchors": "anchors.csv", "type_matrix": "type_matrix.csv",
    "notes_audit": "notes_audit.csv", "links_audit": "links_audit.csv",
    "retrieval_log": "retrieval_log.csv", "version_merge": "version_merge.csv",
    "reproducibility": "reproducibility.csv", "run_log": "run_log.md",
    "scoring_sheet": "scoring_sheet.csv"
  },
  "reconciliation": {"checks": 0, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```
（示意结构；正式字段以 case.json 的 output_contract 为准。）

## 4. 数字门槛（交付前必须全部通过，脚本退出码为准）

| # | 门槛 | 验收方式 |
|---|---|---|
| 1 | canonical 数 + 归并文件数 = 真实文件数 | `library_inventory.py` 断言 |
| 2 | canonical 不是软链接；无自映射别名行 | 同上 |
| 3 | 别名声明与内容哈希冲突数 = 0 | 同上 |
| 4 | 版本注记越界（非 administrative）数 = 0 | 同上 |
| 5 | 批注 blocking 数 = 0；anno_id 唯一 | `annotation_anchor.py` |
| 6 | 笼统批注类型数 = 0 | 同上 |
| 7 | 笔记 blocking 数 = 0（含套壳摘抄） | `note_link_retrieve.py` |
| 8 | 过度连接数 = 0；平均度 ≤ 6 | 同上 |
| 9 | 检索零召回 = 0；误召回 = 0 | 同上 |
| 10 | lost 片段被误迁移数 = 0 | `version_merge_repro.py merge` |
| 11 | 实质差异文件数 = 0；脚本版本一致 | `version_merge_repro.py repro` |

任一门槛未过：能修则修；不能修则在 `gaps`/`needs_review` **显式登记**并把 status
降为 `partial`，**不得带病宣称 success**。FAIL 行保留在对账 CSV 里，不删不掩盖。

**空输入纪律**：文件库为空 / 批注为空 / 两次运行目录都空 → 脚本退出 1 且
`status_hint=empty_input`，**绝不因为"没有失败项"就报 ALL PASS**。

## 5. 异常处理

| 情况 | 处置 | 退出码 |
|---|---|---|
| 输入目录不存在 / JSON 不可解析 | 报错并登记，不产出假结果 | 2 |
| 权限不足 / IO 错误 | 登记路径与权限位，跳过不猜内容 | 0（记 recovery） |
| 加密 PDF | 登记加密事实，不破解；元数据标 unavailable | 0（记 recovery） |
| 损坏容器（PK 头但 zip 无效） | 登记 corrupt_container，需重新获取 | 0（记 recovery） |
| 无文本层扫描件 | 走 OCR 并带置信度；低置信强制降级 | 0/1 |
| 悬空别名 | 登记不强行归并，不参与归并计数 | 0（记 recovery） |
| 同名不同哈希 | 保留独立版本，记 version_divergence | 0（记 recovery） |
| 目标版本无文本层 | 迁移全部标 unverifiable，须披露 cannot_verify | 3 |
| 缺 pypdf | PDF 页数走字节粗读并标 byte_scan_approx | 0 |
| 计数对账 FAIL | 定位差异来源，修复或显式登记 | 1 |
| 预算不足 | 按流水线顺序优先落盘已完成步骤，标 partial 并列明未完成步骤 | — |
| 材料冲突 | 冲突双方逐字登记，标 needs_review，不擅自取舍 | — |

## 6. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 先 `ls /input/` 判形态（文件库型/批注型），没去找不存在的批注层？
3. [ ] 11 条数字门槛逐条跑过？退出码与 CSV 一致？FAIL 已显式登记？
4. [ ] 每条批注有逐字锚点 + **真实页码** + 具体类型？边界完整（无中途截断）？
5. [ ] 每条笔记论断有独立判词 + 非阻断支撑锚点？没有套 schema 壳的照抄？
6. [ ] 每条关联有真实依据？共享实体不是路径碎片/虚词？矛盾已标 needs_review？
7. [ ] 每个检索问题有命中且可回链原文？零召回/误召回已写处置？
8. [ ] 跨版本迁移只搬逐字仍在的？lost 一律没搬？
9. [ ] 可复现性比对跑过？集合遍历都 sorted？无 set 顺序不确定？
10. [ ] run_log.md 记录真实命令/输出/退出码？status 诚实（partial 不冒充 success）？
11. [ ] 资源 ≤50 个 UTF-8 文本文件 / 单文件 500KB / 总 2MB？无符号链接？无 `__pycache__`？
12. [ ] GITHUB_URL.txt 第一行是可匿名打开的作品直链？

## 7. 效率约束

- 清点/哈希/比对/统计**一律脚本执行**，不手算大表，不用模型请求做机械抽取。
- 单步产物落盘后再进下一步；同一文件的文本抽取在脚本内缓存，不重复解析。
- 模型请求优先用于**判定与写作**（笔记判词、关联依据、冲突裁定）。
- 先跑 Step 1 拿到全局计数，再决定后续步骤的深度，避免预算耗尽在中途。

## 8. 最小调用示例（示意，非正式案例结果）

输入：`/input/case.json`（含 output_contract）+ 真实文件库。
```bash
python3 "$SKILL_DIR/scripts/library_inventory.py" --root /input --out /app/work
python3 "$SKILL_DIR/scripts/annotation_anchor.py" --annotations /app/work/annotations.json \
        --sources /input --out /app/work
python3 "$SKILL_DIR/scripts/note_link_retrieve.py" --notes /app/work/notes.json \
        --links /app/work/links.json --anchors /app/work/anchors.csv \
        --questions /input/questions.json --out /app/work
python3 "$SKILL_DIR/scripts/version_merge_repro.py" repro --run-a /app/work/r1 --run-b /app/work/r2 \
        --out /app/work
```
示意输出片段（**仅示意接口，不是任何真实案例答案**）：
```json
{"case_id":"demo","status":"partial",
 "reconciliation":{"checks":11,"all_pass":false},
 "gaps":["示例：某扫描件无文本层，锚点未核验"]}
```

## 附：捆绑脚本（scripts/，纯标准库为主，真实可运行）

**可复用资源 `schema/`（生态交付项）**：`note_schema.json`（笔记结构化统一
schema：批注类型 8 类受控枚举/笔记槽位与判词独立性判据/关联五类依据与
过度连接拦截/七级锚点判定与 blocking 判据）+ `schema/README.md`（四类
对象字段约定说明）。按 schema 产出的 notes.json / links.json / anchors.csv
可被本包三器直接核验入库，也可作为其他文献管理工具的导入格式复用。

| 脚本 | 作用 | 关键产物 |
|---|---|---|
| `library_inventory.py` | 哈希清点/类型嗅探/别名归并/版本血缘/恢复计划 | inventory / aliases / version_lineage / recovery_plan CSV + inventory_stats.json |
| `annotation_anchor.py` | 七级锚点判定/类型颜色保真/双栏串行警告 | anchors / type_matrix CSV + anchor_stats.json |
| `note_link_retrieve.py` | 笔记结构验收/关联依据与过度连接/双语检索 | notes_audit / links_audit / retrieval_log CSV + knowledge_stats.json |
| `version_merge_repro.py` | 跨版本批注迁移三档裁定 + 可复现 diff 四档 | version_merge / reproducibility / repro_diff CSV + merge_stats / repro_stats.json |

依赖：Python 3 标准库；PDF 可选 `pypdf`（缺失时字节粗读并标精度受限）。
退出码统一：**0 通过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用（诚实降级）**。
所有脚本产物写 `--out` 指定目录，最终移入 `/app/output/`。
- `scripts/make_demo.py` — 本地实测演示数据生成器（9 文档库+批注/笔记/关联/问句+坏例+空输入；仅本地复跑用，评测不依赖；运行时生成物写在脚本旁，验证须在临时目录执行，勿污染提交包）

本地实测（13 文件库）：正例清点 10 canonical 断言全 PASS+批注 7 条锚点全 exact blocking=0
（6 类型 5 颜色+图例）+笔记 5 条 4 边 over_link=0 密度 0.4 自适应+81 索引词 5 问句全命中
无 false_recall+merge moved 5/lost 2 显式登记（rc=1 诚实语义）+repro 12 文件四档全 PASS；
坏例全检出（批注 6 blocking/知识 over_link=1+false_recall=4/清点 rc=1/repro changed+版本不一致 rc=1），
空输入退 1、坏 JSON 退 2、无文本层退 3，PYTHONHASHSEED=1/999 产物 SHA256 一致。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
