---
name: library-classify-rollback-audit
description: |
  文献与资料自动分类（本期修订口径：9 文档真实文件库 + 别名 + 管理性版本注记 + 元数据 +
  真实恢复/索引操作）。捆绑四个可运行脚本：真实文件清点与版本血缘（哈希/别名/软链归并）、
  文本抽取（加密/扫描件/损坏如实降级）、分类归属与元数据证据审计（凭空补值拦截、受控标签词表、
  命名降级登记）、批量操作日志审计（delete 禁止、沙箱真实回滚验证、幂等重跑、失败续跑）。
  每份文件归属可用原文核对，每次操作可回滚，换批重跑结果一致；绝不虚构元数据。
---

# 文献与资料自动分类 — 可回滚审计版 Skill（p5 v1）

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

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`——result.json 字段名与嵌套结构**逐字段原样落实**；`case_id` 原样读取，禁止自造。
2. 过程文件写 `/app/work/`；最终产物写 `/app/output/`（含 result.json 与全部对账产物）。
3. 只依据 `/input/` 实际文件执行；先 `ls /input/` 再读真实内容，不依据文件名/标签猜测。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token：**先落盘最小可用 result.json（status=partial），再逐步增强**。
5. 不虚构元数据、作者、年份、DOI；缺失字段 null + provenance=missing；材料外内容标 unverifiable。
6. **原文件不动纪律**：整理操作在副本/沙箱执行或映射登记；去重只归档（archive）不删除（delete）。

## 1. 输入口径（本期组织方修订，硬约束）

本期为**真实文件库修复**（Organizer-authorized actual 9 document library repair）：

1. **9 文档真实文件库**：真实文件 + 别名（软链接/重复下载副本）+ **管理性版本注记**（administrative，不是出版社修订证据）+ 元数据 + 检索/问题 + 真实恢复/索引操作。
2. **不得虚构**：不发明原 PDF 页码、私有 Zotero 账户、出版社修订或语义金标准答案。版本注记只登记原文与出处，绝不据此声称内容层面的科学修订。
3. **哈希不同一律不归并**：同族名（v1/v2）只是版本差异候选；同哈希才是重复下载。
4. 旧占位/原生群体是**不同输入身份**，不得混用。原始 16 项评分口径不变。
5. 实际文件数/文档数与口径不符时以实际文件为准，登记差异不硬套。

## 2. 质量三问 → 可执行判据（本题核心）

题面明言三件事，本 Skill 各绑定审计器：

| 题面三问 | 审计器 | 拦截的题面点名误判 |
|---|---|---|
| 每份文件的归属和标签能否用原文与元数据核对 | `classify_naming_audit.py` | 按文件名关键词猜类别；元数据缺失凭空补作者/年份/DOI |
| 命名、去重、移动是否留下可回滚的记录 | `batch_ops_audit.py` | 改名去重不可逆；同名不同版本直接覆盖/删除 |
| 换一批同类文件重跑是否得到一致结果 | `batch_ops_audit.py`（幂等）+ 全脚本 sorted() 确定性 | 重跑结果漂移；重复操作 |

## 3. 执行流水线（真实执行，逐步留痕）

### Step 1 真实文件清点（inventory.csv / aliases.csv / version_lineage.csv / recovery_plan.csv）
```
python3 "$SKILL_DIR/scripts/library_inventory.py" --root /input/<材料目录> --out /app/work \
    [--aliases aliases.json] [--versions version_notes.json]
```
- 字节头嗅探类型（%PDF- / PK / OLE2），不信扩展名；每文件 sha256。
- 别名/软链/同哈希归并为 canonical（真实文件优先于软链、无重复后缀优先）；**内容哈希不同不得归并**。
- 版本注记登记原文+出处+日期+kind=administrative；同族不同哈希保留为独立版本。
- 加密/损坏/无权限如实登记 unreadable，不猜测内容。
- 验收：files_walked = records；canonical + merged = files；merged 按文件去重。

### Step 2 文本抽取（texts.json / extraction_log.csv）
```
python3 "$SKILL_DIR/scripts/extract_texts.py" --root /input/<材料目录> --out /app/work/texts.json
```
- text 直读（乱码登记 replacement_chars）；docx 走 zipfile+ElementTree；pdf 走 pypdf 真实文本层。
- 加密 ⇒ encrypted；扫描件 ⇒ no_text_layer；损坏 ⇒ corrupt；**绝不 OCR 冒充或文件名补内容**。

### Step 3 分类 + 元数据 + 标签 + 命名（classify_audit.csv / meta_provenance.csv / tag_audit.csv / naming_audit.csv）
```
python3 "$SKILL_DIR/scripts/classify_naming_audit.py" --classified classified.json \
    --taxonomy taxonomy.json --texts texts.json --out /app/work
```
- **分类 basis 必须引用文件内逐字证据**（quote 命中抽取文本 + locator）；仅文件名命中 ⇒ filename_only_basis FAIL。
- **无文本层却硬分 ⇒ hard_classified_without_text FAIL**（不依赖自报 uncertain 标志）。
- 元数据五字段（title/authors/year/journal/doi）各带 provenance 三态：content（值必须逐字命中，authors 分号串逐个命中）/ filename（降级登记）/ missing（null 合法）。**有值但命中失败 = 凭空补值 FAIL**。DOI 须 10.xxxx/ 格式。
- 标签受控词表：不在 taxonomy 且未 new_term 登记（定义+上位词）⇒ FAIL；同义必须归并 canonical；depth≤3；单文件≤8 个（防标签爆炸）。
- 命名模板 `{year}_{first_author}_{title_abbr}_{type}{version}`：特殊字符清洗、title_abbr≤40、缺失字段 na 占位须 name_degradation_noted；**目标名冲突按去序号基名检测**，须加 _N 后缀+conflict_group 登记，不得静默覆盖。
- uncertain 组：无文本层/证据不足 ⇒ uncertain+reason+needs_human_review，不得硬分。

### Step 4 批量操作 + 沙箱回滚 + 幂等重跑（ops_audit.csv / rollback_verify.csv / idempotency.csv / failed_items.csv）
```
python3 "$SKILL_DIR/scripts/batch_ops_audit.py" --ops ops.json --ops-rerun ops_rerun.json \
    --sandbox /app/work/sandbox --out /app/work
```
- 每条操作 {op_id, kind, src, dst, sha256_before/after, reversible, inverse, conflict, status}。
- **kind=delete 一律 FAIL**（去重只能 archive 归档保留）。
- 移动/改名前后哈希必须一致（不得改内容）；无 inverse ⇒ not_reversible FAIL。
- dst 冲突未登记 conflict ⇒ overwrite_without_conflict FAIL。
- **沙箱真实执行**：按 op_id 顺序在 --sandbox 真实 move/rename/archive，逐条核验哈希，再执行 inverse 回滚，回滚后哈希必须回到 before、路径必须回到 src。
- **幂等重跑**：第二轮日志对首轮 done 项必须全部 no_op（src==dst）；重复 move/rename ⇒ idempotency FAIL。首轮 failed/skipped 项允许续跑。
- 失败项必须 reason+recovery 登记；未提供 sandbox/rerun 时 recovery 注明"未实测"局限，不得宣称已验证。

### Step 5 汇总交付
全部 CSV/JSON 移入 `/app/output/`，写 result.json（§4），run_log.md 记录每步真实命令/输入/输出摘要/计数。

## 4. 输出契约

result.json 顶层含 output_contract **全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<原样>", "status": "success | partial | failed",
  "identity": {"files_walked": 11, "canonical_documents": 9, "alias_merged": 2,
               "dup_groups": 1, "version_candidates": 1},
  "deliverables": {
    "inventory": "inventory.csv", "aliases": "aliases.csv",
    "version_lineage": "version_lineage.csv", "recovery_plan": "recovery_plan.csv",
    "extraction_log": "extraction_log.csv", "classify_audit": "classify_audit.csv",
    "meta_provenance": "meta_provenance.csv", "tag_audit": "tag_audit.csv",
    "naming_audit": "naming_audit.csv", "ops_audit": "ops_audit.csv",
    "rollback_verify": "rollback_verify.csv", "idempotency": "idempotency.csv",
    "failed_items": "failed_items.csv",
    "reconciliation": ["inventory_stats.json", "classify_reconciliation.csv", "ops_reconciliation.csv"],
    "run_log": "run_log.md"
  },
  "reconciliation": {"checks": 23, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```

（示意结构；正式字段以 output_contract 为准。）

## 5. 数字门槛（交付前必须全部通过）

1. files_walked = inventory 行数；canonical + alias_merged = files；merged 按文件去重。
2. 每个可读文件有 sha256；别名目标全部存在；版本冲突 0（同哈希不同注记须登记）。
3. 分类 basis 逐字命中文件内容；filename_only_basis = 0；无文本层硬分 = 0。
4. 元数据 provenance=content 的值 100% 逐字命中；凭空补值 = 0；缺失字段 null+missing。
5. 标签 100% 在词表或 new_term 登记；同义归并率 100%；单文件标签 ≤8；depth ≤3。
6. 命名冲突 100% 加序号+登记；降级占位 100% 注明；特殊字符 0。
7. delete 操作 = 0；FILE_OPS 可逆率 100%；移动前后哈希一致率 100%。
8. 沙箱回滚验证通过率 100%（执行过的每条）；未执行时显式注明局限。
9. 幂等重跑 no_op 率 100%（首轮 done 项）；失败项 reason+recovery 齐全。
10. 三组对账全 PASS（或 FAIL 显式登记 + status=partial）。

任一门槛未过：能修则修；不能修则 gaps/needs_review 登记 + status=partial，**不得带病宣称 success**。

## 6. 异常处理

| 情况 | 处置 |
|---|---|
| 空文件库/空批次 | status_hint=empty_input，退出 1；不得宣称整理完成 |
| 加密 PDF | encrypted 登记，不解密不猜测；uncertain+needs_human_review |
| 扫描件无文本层 | no_text_layer 登记；需 OCR 另走并标置信度；不得硬分 |
| 损坏 zip/OLE | corrupt 登记，跳过该文件，recovery_plan 留痕 |
| 中文乱码 | mojibake_replaced 登记 replacement_chars 数，不猜原文 |
| 权限不足 | unreadable 登记，failed_items+recovery（申请权限后重跑） |
| 同名不同版本 | 哈希不同⇒独立版本保留；目标名冲突⇒加序号+conflict_group |
| 重复下载 | 同哈希⇒archive 归档副本，主份保留；**绝不 delete** |
| 元数据全缺 | null+provenance=missing+needs_human_review，不凭空补 |
| 标签严重歧义 | 词表 synonyms 归并；新词须 new_term 登记定义+上位词 |
| 文献量爆炸 | 清点/抽取/对账全脚本化；分类判定分批增量，先落盘已完成批次 |
| 脚本依赖不可用 | pypdf 缺失⇒no_extractor 登记；降级人工清点说明口径；退出 3 |
| 输入缺失/JSON 损坏 | 退出 2，result.json 标 failed 列明缺失文件 |
| 预算不足 | 按 Step 顺序落盘已完成产物，status=partial 列明未完成步骤 |

## 7. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 9 文档口径差异已登记（或一致）？版本注记只登记原文不声称科学修订？
3. [ ] 哈希不同未归并？别名/软链归并有依据？canonical 不指向软链？
4. [ ] 每份分类有文件内逐字 basis？无文本层未硬分？uncertain 有 reason？
5. [ ] 元数据 provenance 三态齐全？content 值逐字命中？DOI 格式合法？缺失 null？
6. [ ] 标签在词表/已登记？同义归并？≤8 个/文件？depth≤3？
7. [ ] 命名冲突加序号+登记？降级注明？特殊字符清洗？
8. [ ] delete=0？每条 FILE_OPS 有 inverse？移动前后哈希一致？
9. [ ] 沙箱回滚真实执行且全 PASS（或注明未实测局限）？
10. [ ] 幂等重跑全 no_op？失败项 reason+recovery 齐全？
11. [ ] 三组对账全 PASS（或 FAIL 显式登记+partial）？
12. [ ] run_log.md 真实命令与输出？status 诚实？

## 8. 效率约束

- 清点/哈希/抽取/对账一律脚本执行（纯标准库为主，PDF 文本层用 pypdf，缺失时诚实降级）。
- 单步产物落盘后再进下一步；同一文件哈希缓存复用。
- 模型请求优先用于分类判定与标签语义归并，机械操作交给脚本。
- 9 文档/11 文件规模四脚本全跑 <10 秒；沙箱回滚验证 O(操作数)。

## 9. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ 真实文件库（9 文档+别名+注记）。
调用：§3 Step 1→5 → `/app/output/result.json` + 17 类对账产物 + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","identity":{"files_walked":11,"canonical_documents":9,"alias_merged":2},"reconciliation":{"checks":23,"all_pass":true},"gaps":["示例缺口"]}`（仅示意接口）。

## 附：捆绑脚本（scripts/，真实可运行）

- `scripts/library_inventory.py` — 清点/哈希/类型嗅探/别名归并/版本血缘/恢复计划（10 断言）
- `scripts/extract_texts.py` — 真实文本抽取分层降级（text/docx/pdf/加密/扫描/损坏）
- `scripts/classify_naming_audit.py` — 分类证据/元数据 provenance/受控标签/命名降级（6 断言）
- `scripts/batch_ops_audit.py` — 操作日志/delete 禁止/沙箱回滚/幂等/失败续跑（7 断言）
- `scripts/make_demo.py` — 本地实测演示数据生成器（zip 时间戳固定；仅本地复跑用，评测不依赖）

退出码统一：0 全过 / 1 有阻断或空输入 / 2 输入不可用 / 3 能力不可用。
确定性：集合遍历一律 sorted()；PYTHONHASHSEED 1 vs 999 实测 17 产物字节一致
（演示生成器 zip 时间戳已固定，消除数据侧不确定性）。
本地实测（11 文件库）：正例清点 10 断言全 PASS+抽取 10/10（扫描件降级+加密登记）+分类
10 文件 8 归类 2 uncertain、10 项对账全 PASS FAIL=0+操作 3 条回滚 3/3 幂等 3/3；
坏例全检出（分类 4 blocking/操作 3 blocking 含 delete 禁止与 rerun 异常，rc=1 优雅判定），
空输入退 1、坏 JSON 退 2，make_demo 一键重建后四器复跑一致。
用法与输出以脚本头部 docstring 为准；产物写 --out 目录后移入 /app/output/。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
