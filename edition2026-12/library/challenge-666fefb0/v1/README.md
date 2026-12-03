# library-classify-rollback-audit — 文献与资料自动分类（可回滚审计版）

波尔产品周赛第 5 期 `challenge-666fefb0`（library 赛道）参赛作品。
基线为第 4 期 63.0 分版（SKILL.md 84 行、**零脚本**）；本版按本期组织方修订口径逐题重做。

## 用途

把混杂科研文件库（期刊 PDF/预印本/会议/学位论文/补充材料/数据集/扫描件/加密/损坏）
整理为可复核的结构化资料库：分类归属、元数据补齐、受控标签、规范命名、去重归档、批量操作。
核心立场：题面三问（归属标签可用原文核对 / 操作可回滚 / 换批重跑一致）全部做成**可执行判据**，
题面点名的三种失败（分类停在聊天建议、凭空补元数据、改名去重不可逆）都是脚本拦截项。

## 本期输入口径（组织方修订，硬约束）

- **9 文档真实文件库**：真实文件 + 别名（软链/重复下载）+ **管理性版本注记**（administrative）+ 元数据 + 真实恢复/索引操作。
- 不发明原 PDF 页码、私有 Zotero 账户、出版社修订或语义金标准答案。
- 版本注记只登记原文与出处，**不据此声称内容层面的科学修订**。
- 哈希不同一律不归并（版本差异 ≠ 重复下载）；旧占位/原生群体是不同输入身份。
- 原始 16 项评分口径不变。

## 触发语句

「文献分类/资料整理/自动命名/去重」「文件库盘点与版本关系」「批量整理要可回滚」
「元数据缺失不许猜」「标签词表归一」等，或平台加载本题固定案例时。

## 文件清单

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 运行契约 + 输入口径 + 三问对策表 + 5 步流水线 + 10 条数字门槛 + 14 行异常表 + 12 项自查 |
| `scripts/library_inventory.py` | 字节头类型嗅探/sha256/别名软链归并（真实文件优先）/版本候选组/管理注记登记/恢复计划，10 断言 |
| `scripts/extract_texts.py` | 真实文本抽取：text 直读乱码登记 / docx OOXML / pdf pypdf 文本层；加密/扫描/损坏诚实降级 |
| `scripts/classify_naming_audit.py` | 分类逐字证据/无文本硬分拦截/元数据 provenance 三态/受控标签词表/命名降级与冲突登记，6 断言 |
| `scripts/batch_ops_audit.py` | delete 禁止/哈希前后对照/inverse 可逆/**沙箱真实回滚验证**/幂等重跑/失败续跑，7 断言 |

纯 Python3 标准库为主；PDF 文本层用 pypdf（环境预装），缺失时 no_extractor 诚实降级，不虚构。

## 契约速览（result.json 追加字段）

```json
{
  "case_id": "<原样>", "status": "success|partial|failed",
  "identity": {"files_walked": 11, "canonical_documents": 9, "alias_merged": 2,
               "dup_groups": 1, "version_candidates": 1},
  "reconciliation": {"checks": 23, "all_pass": true},
  "deliverables": {"inventory": "inventory.csv", "...": "共 17 类"},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```

正式字段以 `/input/case.json` 的 `output_contract` 为准，逐字段原样落实。

## 关键判据（创新点）

1. **凭空补值拦截**：元数据 provenance=content 的值必须在该文件抽取文本中逐字命中
   （authors 分号串逐个命中）；有值但命中失败 ⇒ FAIL。缺失 null+missing 合法。
2. **无文本硬分拦截**：抽取文本为空却给出确定分类 ⇒ hard_classified_without_text FAIL，
   不依赖自报 uncertain 标志（坏例把 uncertain 改 false 也拦得住）。
3. **文件名猜类别拦截**：basis quote 只命中文件名不命中内容 ⇒ filename_only_basis FAIL。
4. **受控标签**：词表外标签须 new_term 登记（定义+上位词）；同义强制归并；≤8 个/文件防爆炸。
5. **命名冲突按去序号基名检测**：加 _1 后缀的目标名仍属同一冲突组，须登记 conflict_group
   （直接比完整目标名会让"加后缀"永远检不到冲突——开发中实测修出的缺陷）。
6. **delete 一律禁止**：去重只能 archive；每条 FILE_OPS 必须有 inverse + 前后哈希一致。
7. **沙箱真实回滚**：不是结构核验口号——在 --sandbox 真实执行 move/rename/archive，
   再执行 inverse，逐条核验回滚后哈希==before、路径==src。
8. **幂等重跑**：第二轮对首轮 done 项必须全 no_op；failed/skipped 允许续跑（失败可续）。
9. **版本注记 administrative 纪律**：只登记原文+出处，不声称科学修订；哈希不同不归并。

## 异常与退出码

| 退出码 | 含义 |
|---|---|
| 0 | 全部断言通过 |
| 1 | 有阻断项，或空输入（empty_input 不得报 ALL PASS） |
| 2 | 输入不可用（文件缺失/JSON 损坏） |
| 3 | 能力不可用（sandbox 不可写/依赖缺失，降级人工清点） |

加密/扫描件/损坏 zip/乱码/权限不足/同名不同版本/重复下载/元数据全缺/标签歧义/
文献量爆炸/预算不足等 14 类处置见 SKILL.md §6。

## 实测记录（演示数据，示意非正式案例答案）

演示：钠电/锂金属领域 9 文档库（期刊 PDF×2 版本对、预印本、会议、学位论文 docx、
补充材料 docx、数据集 CSV、扫描件无文本层、加密 PDF）+ 软链别名 + 重复下载副本 = 11 文件。

| 测试 | 结果 |
|---|---|
| 清点器正例 | files=11 canonical=9 alias_merged=2 dup_groups=1 version_candidates=1，10 断言全 PASS |
| 抽取器 | 11 文件 ok=9 degraded=2（加密 encrypted / 扫描 no_text_layer 如实登记） |
| 分类审计正例 | files=10 classified=8 uncertain=2 tags=19，6 断言全 PASS，blocking=0 |
| 操作审计正例 | ops=3 沙箱回滚 3/3 PASS（真实执行+inverse 回滚哈希对照），幂等重跑 3/3 no_op，7 断言全 PASS |
| 坏例分类 | 凭空补 DOI（10.9999/fake 命中失败）+ 文件名猜类别 + 标签爆炸 10>8 + GNN/ML 同义未归并 + 4 个词表外标签 + 扫描件硬分 ⇒ 全检出退出 1 |
| 坏例操作 | delete_forbidden + not_reversible + 重跑重复 move（rerun_repeated_op）⇒ 全检出退出 1 |
| 空输入 | classified_empty / ops_empty 均退出 1 不报 ALL PASS |
| 坏输入 | 缺失文件退出 2 |
| 可复现 | PYTHONHASHSEED=1 vs 999：17 产物 SHA256 完全一致 |

## 开发中修出的缺陷（真实记录）

1. **命名冲突检测失效**：原按完整目标名比较，加 _1 后缀后名字不同⇒冲突永远检不到；改按去序号基名+扩展名比较。
2. **坏例硬编码索引错位**：classified_bad 按 files[7] 定位扫描件，新增重复副本条目后索引漂移，坏例没打中目标；改按 path 字典定位。
3. **uncertain 自报标志可被绕过**：坏例把 uncertain 改 false 即绕过硬分检查；新增"抽取文本为空却硬分"独立判据，不依赖自报。
4. **演示生成器 zip 时间戳不确定**：zipfile 默认当前时钟⇒同一 docx 每轮字节不同⇒跨轮哈希对照失败（跨种子验证抓出 inventory.csv sha256 差异）；固定 date_time=(1980,1,1) 后 17 产物一致。
5. 演示数据两处自身不合规被审计器抓出：补充材料 journal 字段原文无据（凭空补值）、命名 na 占位未注明降级——修数据不放宽判据。
6. 沙箱 op3 归档源与 op1 移动源同文件导致 src_missing；改为独立重复副本源文件（演示设计缺陷，非脚本缺陷）。

## 复用方式

1. 换文件库：`library_inventory.py --root <目录>` 自动清点；别名/注记可选 JSON 增强。
2. `extract_texts.py` 产出 texts.json 供分类审计回核。
3. 按 README 契约准备 classified.json / taxonomy.json / ops.json / ops_rerun.json。
4. 沙箱回滚：预置源文件到 --sandbox 目录（相对路径与 ops.src 一致），脚本真实执行并回滚。
5. 全部 CSV 可直接进 Excel/pandas 复核；summary JSON 含 status_hint 与 recovery 清单。

## 边界与不适用

- 不负责单篇精读/全文翻译/写作润色/文献检索发现（题面明确排除）。
- 不联网：元数据只从真实文件抽取，缺失不猜；不发明 Zotero/出版社状态。
- 扫描件 OCR 不在本包内（环境有 tesseract 时可另走并标置信度）；无文本层一律 uncertain。
- 整理操作默认映射登记/沙箱执行；对真实用户目录的写操作须用户显式确认（本 Skill 不主动删除任何原文件）。
