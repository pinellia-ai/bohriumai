---
name: library-version-archive-handoff-audit
description: |
  科研资料库与文件管理：真实清点-内容哈希版本链-批量操作回滚-归档交接四类可执行审计 Skill。
  按内容而非文件名判断重复与版本关系，管理性版本注记只登记不声称科学修订，移动/改名/归档
  沙箱真实执行+回滚验证+幂等重跑，归档包三方哈希对照（包内/清单/源文件）+保存期限/权限/来源
  六类要素+复跑记录。全部计数与判定脚本真实产出 CSV/JSON 对账产物，难处理文件如实登记
  不静默跳过，绝不虚构元数据与操作结果。
---

# 科研资料库与文件管理 — 版本链与归档交接审计版 Skill（p5 v1）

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
3. 只依据 `/input/` 实际文件执行；先 `ls /input/` 再读真实内容，**不依据错误的领域标签补造数据**。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token：**先落盘最小可用 result.json（status=partial），再逐步增强**。
5. 不虚构文件、哈希、元数据、操作结果；**不静默跳过**超大/深层/中文名/无权限文件——逐一登记处置与恢复方式。

## 1. 输入识别与组织方修订口径

`ls /input/` → case.json、task.md 与真实文件库。**本题组织方修订段（题面内嵌，权威口径）**：
> Organizer-authorized actual 9-document library repair with real files, aliases, administrative version notes, metadata, searches/questions and actual recovery/index operations. No original PDF/private Zotero account/publisher revision or semantic gold answer is invented. Old placeholder/native populations are not this new input profile.

四条硬约束：
1. 输入是**真实 9 文档库**（含别名/软链、管理性版本注记、元数据、检索问题、真实恢复/索引操作）；旧占位/旧原生群体不是本期输入身份，不得套用旧口径。
2. **版本注记是 administrative（管理性）证据**——只登记注记原文与出处，绝不据此声称出版社修订或科学修订。
3. 不虚构原始 PDF、私有 Zotero 账户、出版社修订、语义金标准答案。
4. 题面三判据：**落库目录树与元数据清单与约定一致；重复与版本按内容判断而非文件名；全过程可被他人按记录复跑核对**。

## 2. 执行流水线（真实执行，逐步留痕）

### Step 1 全量清点（library_inventory.py，已验证复用）
```bash
python3 "$SKILL_DIR/scripts/library_inventory.py" --root /input/library --aliases aliases.json --versions version_notes.json --out /app/work
```
逐文件登记 path/哈希/字节/权限位/可读性/类型/元数据；别名软链归并 canonical（**内容哈希不同一律不得归并**——那是版本差异不是重复下载）；无权限/损坏/加密如实登记 recovery。产出 inventory.csv / aliases.csv / version_lineage.csv / recovery_plan.csv / inventory_stats.json，10 项计数断言全 PASS 才进下一步。

### Step 2 版本链重建审计（version_chain_audit.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/version_chain_audit.py" --chain version_chain.json --out /app/work
```
V1-V8 判据：duplicate 组成员哈希必须全等；version_chain 组成员哈希必须互异；**同基名不同哈希⇒必须版本链，同哈希不同名⇒必须重复**（filename_based_grouping 双向拦截）；链方向 mtime 递增、无环、无分叉、连通；admin_note 必须 note_quote 逐字+note_source，**否定语境（not a publisher revision/非科学修订）是合规诚实标注不误报**，肯定性越权声称才 FAIL；hash_only 证据不得断言具体改动（diff_overclaim）；keep 必须在组内、保留旧版须说明；同目录同基名不同哈希未分组⇒ungrouped_name_collision（静默覆盖风险）。产出 version_audit.csv / chain_edges.csv / version_summary.json。

### Step 3 批量操作执行与回滚（batch_ops_audit.py，已验证复用）
```bash
python3 "$SKILL_DIR/scripts/batch_ops_audit.py" --ops ops.json --ops-rerun ops_rerun.json --sandbox /app/work/sandbox_run --out /app/work
```
每条操作 {op_id, kind, src, dst, sha256_before/after, reversible, inverse}；**delete 一律禁止**（去重只能 archive）；移动/改名不得改内容；同名不同哈希覆盖必须 conflict 登记；沙箱真实执行 move/rename/archive→哈希对照→inverse 回滚→哈希回原值逐条核验；幂等重跑第二次必须全 no_op；failed/skipped 必须 reason+recovery。产出 ops_audit.csv / rollback_verify.csv / idempotency.csv / failed_items.csv / ops_reconciliation.csv。

### Step 4 归档交接审计（archive_handoff_audit.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/archive_handoff_audit.py" --manifest archive_manifest.json --out /app/work
```
A1-A7 判据：归档包真实打开（zipfile），entries 与包内 namelist 一一对应（漏登记/幻影条目）；**三方哈希对照**——包内重哈希==清单 sha256==源文件重哈希（损坏/篡改不得静默）；retention/access/provenance 六类要素枚举合法必填；metadata_source=content 时 title/authors/year 在源文件文本命中，=missing 时 null+reason 不得填值；replay.steps 每步 cmd+expected_output+script_versions（他人可复跑）；中文名/空格/深层路径登记跨平台兼容 recovery；confidential+permanent 须解密计划。产出 archive_audit.csv / integrity_verify.csv / handoff_summary.json / handoff_recovery.json。

### Step 5 检索索引与四件套交付
按 index.json 建 题名/作者/年份/项目号/路径 索引，抽样 5 条查询验证命中率记入 run_log.md。findings.json + 全部审计 CSV + run_log.md + scoring_sheet.csv。四器 blocking 合计>0 ⇒ status=partial 列明，不得带病宣称 success。

## 3. 输出契约

result.json 顶层必须包含 case.json `output_contract` 的**全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<从 /input/case.json 原样读取>",
  "status": "success | partial | failed",
  "deliverables": {"inventory": "inventory.csv", "aliases": "aliases.csv",
    "version_lineage": "version_lineage.csv", "version_audit": "version_audit.csv",
    "chain_edges": "chain_edges.csv", "ops_audit": "ops_audit.csv",
    "rollback_verify": "rollback_verify.csv", "idempotency": "idempotency.csv",
    "archive_audit": "archive_audit.csv", "integrity_verify": "integrity_verify.csv",
    "recovery_plan": "recovery_plan.csv", "index": "index.json",
    "findings": "findings.json", "run_log": "run_log.md", "scoring_sheet": "scoring_sheet.csv"},
  "reconciliation": {"inventory_checks": 10, "version_blocking": 0,
    "ops_blocking": 0, "archive_blocking": 0, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```
（示意结构；正式字段以 output_contract 为准，上述为追加对账与诚实性字段。）

## 4. 数字门槛（交付前必须全部通过）

1. inventory 行数 = 真实文件数（含软链）；canonical+merged = files；每个可读文件有 sha256
2. duplicate 组哈希全等；version_chain 组哈希互异；按内容分组不按文件名（双向拦截）
3. 链方向 mtime 递增、无环无分叉、成员全在链上；admin_note 有逐字注记+出处
4. 管理性注记不得肯定性声称出版社修订/科学修订（否定免责语境合规）
5. hash_only 证据不得断言具体改动内容；diff_summary 与 diff_evidence 匹配
6. 操作日志 delete=0；移动/改名前后哈希一致；reversible+inverse 齐全；沙箱回滚哈希回原值
7. 幂等重跑全 no_op；failed/skipped 全部 reason+recovery；覆盖冲突显式登记
8. 归档 entries 与包内 namelist 一一对应；三方哈希一致；retention/access/provenance 合法必填
9. metadata_source=content 元数据原文命中；=missing 字段 null+reason
10. replay.steps 每步 cmd+expected_output；script_versions 非空

任一门槛未过：能修则修（修数据/修操作，**不放宽判据**）；不能修则 gaps/needs_review 显式登记 + status=partial。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 无权限目录/文件 | 登记路径+权限位+恢复方式（需授权重跑），不猜测内容，不静默跳过 |
| 扫描件无文本层 | metadata_source=missing+reason，字段 null 待人工补录 |
| 加密 PDF | 登记加密事实不破解，元数据标 unavailable |
| 损坏容器（PK 头但 zip 无效） | corrupt_container 登记，需重新获取 |
| 同名不同哈希 | 必须 version_chain 分组+conflict 登记，不得静默覆盖 |
| 同哈希不同名 | duplicate 组，保留正位副本，其余 archive 不删除 |
| 别名软链悬空 | dangling_alias 登记，不纳入元数据统计 |
| 哈希不符（归档/源） | hash_mismatch 显式 FAIL，定位损坏环节，不静默放行 |
| 中文名/空格/深层路径 | 登记跨平台兼容 recovery，迁移前验证编码 |
| 上传中断/续跑 | failed_items 登记 reason+recovery，续跑只处理未完成项 |
| 存储空间不足 | 如实登记 partial，不虚构归档完成 |
| 空输入 | 各器退 1 + empty_input summary，不报 ALL PASS |
| 坏 JSON/文件缺失 | 退 2 INPUT_UNUSABLE；zip 不可读退 3 CAPABILITY_UNAVAILABLE |
| 预算不足 | 按流水线优先落盘已完成步骤，result.json=partial 列明未完成步骤 |

## 6. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 四器真实跑过？blocking 合计=0（或 FAIL 已显式登记+partial）？
3. [ ] 重复/版本按内容哈希判断？无按文件名分组？
4. [ ] 管理性注记只登记原文+出处？无科学修订越权声称？
5. [ ] 每条操作可回滚？沙箱真实执行+回滚哈希核验？delete=0？
6. [ ] 幂等重跑全 no_op？failed/skipped 有 reason+recovery？
7. [ ] 归档三方哈希一致？entries 与包内一一对应？
8. [ ] retention/access/provenance 齐全？元数据有据或 missing+reason？
9. [ ] replay 记录他人可复跑？script_versions 登记？
10. [ ] 难处理文件（无权限/扫描件/中文名/深层）全部显式登记不静默跳过？status 诚实？

## 7. 效率约束

- 清点/哈希/比对/计数一律脚本执行（scripts/ 已捆绑），不手算大表、不手估文件数。
- 单步产物落盘后再进下一步；重复读取同一文件用缓存摘要。
- 模型请求优先用于分类决策与元数据补录判断，机械核验交给脚本。
- 四器均纯 Python3 标准库（hashlib/zipfile/csv/json/re/stat），无第三方依赖、无网络。

## 8. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ 真实 9 文档库（含别名/版本注记/元数据）。
调用：按 §2 流水线执行 → `/app/output/result.json` + 四器审计 CSV + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","reconciliation":{"inventory_checks":10,"version_blocking":0,"ops_blocking":0,"archive_blocking":1,"all_pass":false},"gaps":["扫描件元数据待人工补录"]}`（仅示意接口，不是任何真实案例答案）。

## 附：捆绑脚本（scripts/，真实可运行）

- `scripts/library_inventory.py` — 全量清点/别名归并/版本血缘/恢复可行性（10 项计数断言）
- `scripts/version_chain_audit.py` — 版本链重建审计 V1-V8（按内容判断/链方向/管理性注记边界）
- `scripts/batch_ops_audit.py` — 批量操作/沙箱回滚/幂等重跑/失败续跑审计
- `scripts/archive_handoff_audit.py` — 归档交接审计 A1-A7（三方哈希/六类要素/复跑记录）
- `scripts/make_demo.py` — 本地实测演示数据生成器（random.seed(42) 固定；仅本地复跑用，评测不依赖）

脚本均 UTF-8 Python3 纯标准库；用法与判据以脚本头部 docstring 为准；产物写入 --out 目录后移入 /app/output/。本地实测（12 文件库+1 软链）：正例清点 12 文件 10 断言全 PASS（canonical 10 实体、别名归并 2、重复组 2、1 unreadable 如实登记）+版本链 2 组 1 边 blocking=0+归档 9 条目 10 检查 blocking=0+操作 3 条回滚 3/3 幂等 3/3，18 个对账产物；坏例 3 组全检出（版本 6 blocking/归档 9 blocking/操作 3 项，rc=1），空输入退 1、坏 JSON 退 2，PYTHONHASHSEED=1/999 产物 SHA256 一致，make_demo 一键重建后四器复跑逐字节一致。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
