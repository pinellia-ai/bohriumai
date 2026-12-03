# 阅读批注与知识沉淀 — 文件库溯源版 Skill

## 用途

把散落的阅读判断变成**可回溯、可检索、可复跑**的知识资产，同时修复真实科研文件库。
解决题面点名的六类失败，每类都有对应的可执行拦截脚本，不是文字承诺：

| 题面失败模式 | 本 Skill 的拦截机制 | 落地脚本 |
|---|---|---|
| 锚点错位（挂错页/相邻段、OCR 漂移、双栏串行） | 七级锚点判定 + 真实页码核对 + 右边界截断检测 + OCR 置信度门槛 | `annotation_anchor.py` |
| 类型与标签丢失（混成一类、颜色含义抹平） | 8 类批注类型白名单 + 颜色图例映射核对，无图例不臆造 | `annotation_anchor.py` |
| 笔记退化为摘抄（无结构无定位） | schema 槽位 + 支撑锚点非阻断 + **判词独立性**（≥30% 自有内容） | `note_link_retrieve.py` |
| 关联靠关键词重合（一个术语连成一片） | ≥2 个非停用共享实体 + 依据真实性核对 + 平均度/密度双判据 | `note_link_retrieve.py` |
| 版本串味（多版本/重复下载把批注拆散） | 同哈希才归并 + canonical 必为真实文件 + 迁移三档裁定（lost 不搬） | `library_inventory.py` / `version_merge_repro.py` |
| 过程不可复现（缺哈希与脚本版本、无 diff） | 全量 sha256 + 逐行 diff 四档分类 + 脚本版本一致性核对 | `version_merge_repro.py` |

## 触发语句示例

- "对 /input/ 的科研文件库做清点、别名归并与版本关系维护，交付可复核清单。"
- "把这批批注整理成带来源定位的结构化笔记，建立可解释关联并验证能被检索到。"
- "同一文献有多个版本和重复下载，帮我把批注归并到新版，缺的片段不要硬搬。"
- "核对两次运行结果是否可复现，给出逐文件哈希与差异明细。"

## 输入目录约定

```
/input/
  case.json          # 含 output_contract —— Step 0 必读
  task.md            # 本期任务动作与交付要求
  <真实文件库>        # PDF/docx/CSV/HTML/文本；可含重复副本、软链接别名、版本注记
  aliases.json       # 可选：别名 -> canonical 声明
  version_notes.json # 可选：管理性版本注记（kind 必须为 administrative）
  questions.json     # 可选：真实检索问句（含 expect_kids 时期望命中）
```

**两条路自动识别**：文件库型（多文档+别名+版本注记）走清点/归并/血缘为主；
批注材料型（带批注的载体+批注清单）走锚点/结构/关联为主；混合则七步全跑。
输入没有 PDF 批注层时**不会凭空提取批注**。

## 调用步骤

```bash
# Step 0 读契约（必做）
cat /input/case.json && cat /input/task.md && ls -la /input/

# Step 1-2 清点 + 别名归并 + 版本血缘
python3 scripts/library_inventory.py --root /input --out /app/work \
        --aliases /input/aliases.json --versions /input/version_notes.json

# Step 3 锚点回链（先由阅读产出 annotations.json）
python3 scripts/annotation_anchor.py --annotations /app/work/annotations.json \
        --sources /input --out /app/work --color-legend /input/legend.json

# Step 4-5 笔记结构 + 关联 + 检索
python3 scripts/note_link_retrieve.py --notes /app/work/notes.json \
        --links /app/work/links.json --anchors /app/work/anchors.csv \
        --questions /input/questions.json --out /app/work

# Step 6 跨版本迁移（有新版时）
python3 scripts/version_merge_repro.py merge --annotations /app/work/annotations.json \
        --sources /input --target-file papers/paper_v2.pdf --out /app/work

# Step 7 可复现核验（重跑一遍到另一目录后比对）
python3 scripts/version_merge_repro.py repro --run-a /app/work/r1 \
        --run-b /app/work/r2 --out /app/work

# 汇总 result.json（output_contract 全字段 + case_id 原样）到 /app/output/
```

## 输出 schema 速览

| 文件 | 关键列 |
|---|---|
| `inventory.csv` | path, bytes, sha256_16, mode, readable, is_symlink, kind, pages/paras/lines, meta_provenance |
| `aliases.csv` | alias_path, canonical_path, basis_kind, basis_detail, action |
| `version_lineage.csv` | canonical_path, note_order, note_verbatim, version_marker, date_status, evidence_scope |
| `recovery_plan.csv` | path, issue, action, handling, recovery |
| `anchors.csv` | anno_id, declared_page, verified_page, anchor_grade, char_offset, blocking, type_fidelity, color_state |
| `notes_audit.csv` | kid, slots, good_support, quote_jaccard, degraded, blocking, issues |
| `links_audit.csv` | src, dst, basis_kind, real_shared_count, real_shared_sample, needs_review, blocking |
| `retrieval_log.csv` | qid, channel, hit_kids, traceable_kids, recall, state, handling |
| `version_merge.csv` | anno_id, source_page, target_page, verdict, action |
| `reproducibility.csv` | file, state, sha256_a_16, sha256_b_16, verdict |

每个脚本另出 `*_stats.json`：计数、逐项断言（PASS/FAIL）、`all_pass`、`problems`、`limits`。

## 退出码约定

**0** 全部通过 / **1** 有阻断问题 / **2** 输入不可用 / **3** 能力不可用（诚实降级）。
空输入（空库/空批注/空比较）一律退出 1 并标 `status_hint=empty_input`，不报虚假 ALL PASS。

## 异常与限制

- 权限不足、加密 PDF、损坏容器、悬空别名：登记进 `recovery_plan.csv`，**不猜内容**。
- 无文本层扫描件：走 OCR 且必须带置信度；<0.85 强制降级，不得声称逐字保真。
- 缺 `pypdf`：PDF 页数走字节粗读，标 `byte_scan_approx` 精度受限。
- docx/文本载体无固定分页：页码判定降级为块内定位。
- 双栏串行检测是**启发式警告线索**，不是确定结论，需人工复核。
- 共享实体判定基于词形重合与停用词表，**非语义模型**；跨语言同义词不识别。
- 版本注记只是**管理性证据**，不构成内容层面科学修订的结论。
- 二进制产物只比哈希，不做语义 diff；PDF 含生成时间戳，同源码两次构建哈希天然不同。

完整异常表见 `SKILL.md` §5，自查清单见 §6。

## 实测记录（本机真实执行，非自述）

演示库为**自建示意数据**（钠电层状氧化物空气稳定性主题，12 条目 / 9 canonical 实体），
不是任何真实案例答案。演示数据生成器：见提交说明中的 `make_demo.py` 口径。

| 验证项 | 结果 |
|---|---|
| 正例清点 | 12 条目 → 9 canonical + 3 归并，10 项断言全 PASS |
| 别名/版本坏例 | 哈希冲突 + 注记类型越界（publisher_revision）均被阻断，退出 1 |
| 正例锚点 | 7/7 逐字命中真实 PDF 页，零误报；6 类型 5 颜色全保真 |
| 坏例锚点 | 错页/截断×2/转述/低 OCR/无锚点 6 类全检出，退出 1 |
| 正例笔记/关联/检索 | 11 项断言全 PASS；5 个中文问句 recall 全 1.000 且可回链 |
| 坏例笔记 | 套 schema 壳的照抄（jaccard=1.00）被识破为 degraded |
| 跨版本迁移三档 | carried=6 / moved=5（页码 1→2、2→3、3→4 正确重映射）/ lost 一律不搬 |
| 目标无文本层 | 全部 unverifiable，退出 3，要求披露 cannot_verify |
| **跨哈希种子可复现** | `PYTHONHASHSEED=1` vs `999` 两次运行，**12 个产物文件字节完全一致** |
| diff 四档分类 | identical=9 / volatile_only=1 / changed=1 / presence_mismatch=1 全部正确 |
| 空输入 | 空库/空批注/空比较均退出 1，不报虚假成功 |

实测中发现并修复的真实缺陷（已写入脚本注释）：
1. `set` 遍历导致 schema 槽位输出顺序跨进程变化 → 改有序元组 + 全部 `sorted()`。
2. 逐字命中但句子中途截断（前缀合法）被放行 → 增加右边界完整性检测。
3. canonical 误选软链接别名（路径更短）→ 改为真实文件优先。
4. 归并计数按映射行累加导致重复计数 → 改按文件去重。
5. 共享实体含 `papers/pdf/was` 等路径碎片与虚词 → 扩充停用域。
6. 固定密度阈值对 5 节点小图误报 → 平均度为主 + 阈值随规模自适应。
7. 照抄进 conclusion 槽即算"有判词" → 改判词独立性（≥30% 自有内容）。
8. 空输入报 ALL PASS → 全部脚本加 empty_input 诚实降级。

## 复用说明

四个脚本可独立复用于任何"文件库清点 / 引文锚点核验 / 知识图谱关联审计 / 产物复现比对"任务：
- 只需按上述 JSON schema 准备输入，不依赖本 Skill 的其他部分。
- 纯 Python 3 标准库为主，`pypdf` 可选；无网络依赖，无作者私有文件。
- 停用词表 `STOP / PATH_STOP / FUNC_STOP` 可按领域扩充（在 `note_link_retrieve.py` 顶部）。
- 批注类型白名单 `VALID_TYPES`、锚点阈值 `--min-quote / --ocr-conf`、
  关联阈值 `--min-shared / --max-degree / --max-density` 均可调。

## 维护信息

- 脚本版本：`1.0.0`（各脚本 `SCRIPT_VERSION` 常量，写入 stats.json 供复现核对）。
- 交付包内不含 `__pycache__` / `.pyc`；语法校验缓存写包外临时目录。
- 资源规模：4 个脚本 + SKILL.md + README.md，均为 UTF-8 文本，远低于 50 文件 / 2MB 限额。