# SUBMISSION — 文献与资料自动分类（challenge-666fefb0）

## 好任务

文献分类不是"把文件拖进文件夹"：边界模糊的文献归属哪里、缺失字段的文件叫什么、重复下载与预印本/正式版怎么区分，现有 Agent 给出的分类建议往往不落库、不留清单、按文件名猜版本。本 Skill 把分类动作变成可审计的落库流程：每份文件归属可用原文核对，每次操作可回滚，换批重跑结果一致。

## 好作品

`SKILL.md` + 4 个纯标准库 Python 审计器（零第三方依赖、无网络）：

1. **extract_texts.py** — 文本抽取：真实读取（文本型 PDF 层提取/纯文本/伪 docx 容器），加密、扫描件、损坏文件如实降级登记，extraction_log.csv 逐文件记录方法与状态。
2. **library_inventory.py** — 全量清点：哈希/字节/权限/可读性，别名软链归并 canonical（哈希不同不归并），10 项计数断言。
3. **classify_naming_audit.py** — 分类归属与命名审计：taxonomy 受控词表内归属；凭空补值拦截（字段值必须出现在抽取文本中或标 missing+reason）；命名降级规则（特殊字符/超长/缺失字段）显式登记 name_degraded；uncertain 不硬归类。
4. **batch_ops_audit.py** — 批量操作审计：delete 禁止（去重只能 archive）；移动/改名内容哈希前后一致；reversible+inverse 齐全；沙箱真实执行→哈希对照→inverse 回滚→哈希回原值；幂等重跑全 no_op（rerun 幻影/重复操作检出）；failed/skipped 必须 reason+recovery。

**输入**：/input/case.json + 文件库。**输出**：result.json（含 case_id）+ 20 个对账产物。

## 好效果（本地实测，演示数据由 scripts/make_demo.py 一键生成）

- **正例全绿**：清点 11 文件 10 断言全 PASS；抽取 10/10（含 1 扫描件降级+1 加密登记）；分类 10 文件 8 归类+2 uncertain（不硬归）、受控标签 8、2 条命名降级显式登记，10 项对账全 PASS（files_eq_rows 等）FAIL=0；批量操作 3 条回滚 3/3、幂等 3/3 no_op。
- **坏例全检出**：分类坏例 4 blocking（凭空补值/越词表/降级未登记/uncertain 硬归）；操作坏例 3 blocking（delete 禁止+不可回滚+rerun 异常），rc=1 优雅判定不崩溃。
- **退出码分层**：空输入 rc=1、坏 JSON rc=2；跨种子 PYTHONHASHSEED=1/999 产物 SHA256 一致。
- **脚本健壮性实测**：inverse=null 的坏操作曾触发 NoneType 裸 traceback，已修复为优雅 FAIL 判定（`inv = o.get('inverse') or {}`），坏例检出从崩溃变分层 rc=1。
