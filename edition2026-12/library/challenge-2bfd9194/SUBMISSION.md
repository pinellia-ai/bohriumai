# SUBMISSION — 科研资料库与文件管理（challenge-2bfd9194）

## 好任务

课题结题交接是科研流程里最容易断链的一环：几百个文件混着仪器原始数据、扫描件、补充材料、旧版本分析稿和改过名的备份；目录按人/按时间/按项目各建一套，元数据只存在于某个人的记忆里。现有 Agent 的典型失败模式是：给分类建议但不动手落库；移动文件不留清单哈希日志；同名覆盖导致版本链断裂；按文件名猜版本关系。本 Skill 把"整理完反而更不可信"变成"整理完可复跑、可核对、可交接"。

## 好作品

`SKILL.md` + 4 个纯标准库 Python 审计器（零第三方依赖、无网络），按流水线真实执行：

1. **library_inventory.py** — 全量清点：逐文件哈希/字节/权限位/可读性；别名软链归并 canonical（内容哈希不同一律不归并——那是版本差异不是重复下载）；10 项计数断言；无权限/损坏/加密如实登记 recovery。
2. **version_chain_audit.py** — 版本链重建（V1-V8）：duplicate 组哈希全等、version_chain 组哈希互异；**同基名不同哈希⇒必须版本链，同哈希不同名⇒必须重复**（filename_based_grouping 双向拦截）；链方向 mtime 递增/无环/无分叉；管理性版本注记只登记原文+出处，否定语境（"not a publisher revision"）合规，肯定性越权声称 FAIL；hash_only 证据不得断言具体改动。
3. **batch_ops_audit.py** — 批量操作：delete 一律禁止（去重只能 archive）；每条操作 reversible+inverse；沙箱真实执行 move/rename/archive→哈希对照→回滚→哈希回原值逐条核验；幂等重跑第二次全 no_op；failed/skipped 必须 reason+recovery。
4. **archive_handoff_audit.py** — 归档交接（A1-A7）：归档包真实打开，entries 与包内 namelist 一一对应；**三方哈希对照**（包内重哈希==清单 sha256==源文件重哈希）；retention/access/provenance 六类要素合法必填；metadata_source=content 时元数据在源文件文本命中，=missing 时 null+reason；replay.steps 他人可复跑。

**输入**：/input/case.json（output_contract 逐字段落实）+ 真实文件库。**输出**：/app/output/result.json（含 case_id）+ 18 个对账产物（inventory/version/ops/archive 四类 CSV+JSON）+ run_log.md。

## 好效果（本地实测，演示数据由 scripts/make_demo.py 一键生成）

- **正例全绿**：清点 12 文件 10 断言全 PASS（canonical 10 实体、别名归并 2、重复组 2、1 个无权限文件如实登记）；版本链 2 组 1 边 blocking=0；批量操作 3 条全部回滚成功（3/3）+ 幂等重跑 3/3 no_op；归档 9 条目 10 检查 blocking=0（2 条 recovery：中文名跨平台+受限文件）。
- **坏例全检出**：版本链坏例 6 blocking+2 fail（含按文件名分组双向拦截）；归档坏例 9 blocking+6 fail（三方哈希不符/幻影条目/越权声称）；操作坏例 3 处（delete 禁止/移动改内容/不可回滚）全检出，退出码 rc=1。
- **退出码分层**：空输入 rc=1（EMPTY_INPUT，不报假 ALL PASS）；坏 JSON rc=2（INPUT_UNUSABLE）。
- **跨种子可复现**：PYTHONHASHSEED=1 与 999 全产物 SHA256 一致；make_demo.py random.seed(42) 固定、mtime/zip 时间戳固定，一键重建后四器复跑结果逐字节一致。
- **诚实性**：inventory 对 1 个 unreadable 文件 status_hint=partial 但 10 断言全 PASS；无权限文件不猜测内容；管理性注记只登记不越权。
