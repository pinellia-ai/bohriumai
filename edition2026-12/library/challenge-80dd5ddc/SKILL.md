---
name: kb-qa-citation-backlink-uncertainty-audit
description: |
  科研知识库问答：检索范围-引用回链-不确定性分级-复跑一致性四类可执行审计 Skill。
  每个论断落到具体文件/版本/段落（quote 逐字+定位可复算），重复副本归并不重复计数，
  版本语境匹配，管理性注记不得引为科学修订证据；零召回敢说没有并说明缺什么；
  复跑记录锁定输入身份（corpus_digest）+产物 digest 对照。全部计数与判定脚本真实产出
  CSV/JSON 对账产物，不编通顺答案，引用错位零容忍。
---

# 科研知识库问答 — 引用回链与不确定性审计版 Skill（p5 v1）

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
5. 不虚构引用、文件、版本、段落；**知识库里没有依据就明说「没有」并说明缺什么**，不编通顺答案。

## 1. 输入识别与组织方修订口径

`ls /input/` → case.json、task.md 与真实知识库。**本题组织方修订段（题面内嵌，权威口径）**：
> Organizer-authorized actual 9-document library repair with real files, aliases, administrative version notes, metadata, searches/questions and actual recovery/index operations. No original PDF/private Zotero account/publisher revision or semantic gold answer is invented. Old placeholder/native populations are not this new input profile.

四条硬约束：
1. 输入是**真实 9 文档库**（含别名、管理性版本注记、元数据、检索问题、真实恢复/索引操作）；旧占位/旧原生群体不是本期输入身份。
2. **管理性版本注记（administrative）不是出版社修订证据**——不得引为「科学修订/方法改进」的支撑。
3. 不虚构原始 PDF、私有 Zotero 账户、出版社修订、语义金标准答案。
4. 题面三判据：**每个关键论断落到具体文件/版本/段落；无依据敢说没有并说明缺什么；他人拿记录可重走同样问答**。

## 2. 执行流水线（真实执行，逐步留痕）

### Step 1 知识库清点（library_inventory.py，已验证复用）
```bash
python3 "$SKILL_DIR/scripts/library_inventory.py" --root /input/library --out /app/work
```
逐文件登记 path/哈希/字节/权限/可读性/类型/元数据；别名归并；无权限/扫描件/加密如实登记 recovery。10 项计数断言全 PASS 才进下一步。

### Step 2 索引与检索范围（kb_index_retrieval.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/kb_index_retrieval.py" --corpus kb_corpus.json --out /app/work
```
R1-R6 判据：readable 文件必须进索引（固定 200 字符分块，确定性无随机）；不可读必须 unreadable_reason 且计入检索范围声明；**同 sha256 重复副本归并 canonical，命中不重复计数**（duplicate_hit_inflation）；同基名多版本各自独立索引块，version 必填；问题 version_context（最新⇒链末端 / 指定 vN⇒该版本）命中必须匹配；score=命中词数/问题词数，hits 按 (-score, path, chunk_id) 排序；**零召回问题登记 no_evidence_candidate，不得硬答**。产出 kb_index.csv / retrieval_hits.csv / retrieval_scope.json / no_evidence.json。

### Step 3 带引用作答与回链审计（citation_backlink_audit.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/citation_backlink_audit.py" --answers answers.json --no-evidence no_evidence.json --out /app/work
```
C1-C9 判据：每论断至少 1 引用；引用文件真实存在且 version 匹配（citation_file_unknown / citation_version_mismatch）；**quote 逐字命中该文件文本**；定位可复算（char_start/end 切片==quote 或 paragraph 包含，至少一种；char 通过时 paragraph 不匹配不强加 FAIL）；**论断数字支持按 claim 级综合全部引用 quote+被引文件全文**（版本标识 v1/v2 中的数字先剥离，不当测量值）；supports 非空；**管理性注记不得引为科学修订证据**（admin_note_misuse，否定免责语境合规）；零召回问题出现在 answers⇒hard_answer_without_evidence；unanswered 必须 reason+searched；conflicts 双方 quotes 逐字并列+note；confidence 枚举合法+basis 非空，high 必须全部回链通过。产出 citation_audit.csv / backlink_verify.csv / citation_summary.json。

### Step 4 不确定性分级与复跑（uncertainty_replay_audit.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/uncertainty_replay_audit.py" --uncertainty uncertainty.json --out /app/work
```
U1-U8 判据：no_evidence⇒level∈(high,blocked)+missing 非空（**敢说没有还须说明缺什么**）；partial⇒missing 非空+level≥medium；unreadable⇒missing 含具体文件与原因；answered+none⇒missing 必须空（有缺口应降 partial）；每问题 searched_scope 必填；**replay.steps 每步 cmd+inputs+expected_output + script_versions + corpus_digest（锁定输入身份，换库不得冒充同结果）**；replay_rerun 提供时同 cmd 产物 digest 必须一致（replay_digest_mismatch），未提供登记「仅结构核验」局限；question_id 唯一。产出 uncertainty_audit.csv / replay_verify.csv / uncertainty_summary.json / uncertainty_recovery.json。

### Step 5 四件套交付
findings.json + 全部审计 CSV + run_log.md + scoring_sheet.csv。四器 blocking 合计>0 ⇒ status=partial 列明，不得带病宣称 success。

## 3. 输出契约

result.json 顶层必须包含 case.json `output_contract` 的**全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<从 /input/case.json 原样读取>",
  "status": "success | partial | failed",
  "answers": [{"question_id": "q1", "answer_text": "...",
    "claims": [{"claim_id": "q1c1", "text": "...",
      "citations": [{"file": "...", "version": "v2",
        "locator": {"paragraph": 1, "char_start": 40, "char_end": 110},
        "quote": "原文短句逐字", "supports": "如何支撑"}]}],
    "confidence": "high|medium|low", "confidence_basis": "..."}],
  "unanswered": [{"question_id": "q3", "reason": "知识库无依据", "searched": "检索范围"}],
  "conflicts": [],
  "deliverables": {"kb_index": "kb_index.csv", "retrieval_hits": "retrieval_hits.csv",
    "retrieval_scope": "retrieval_scope.json", "no_evidence": "no_evidence.json",
    "citation_audit": "citation_audit.csv", "backlink_verify": "backlink_verify.csv",
    "uncertainty_audit": "uncertainty_audit.csv", "replay_verify": "replay_verify.csv",
    "findings": "findings.json", "run_log": "run_log.md", "scoring_sheet": "scoring_sheet.csv"},
  "reconciliation": {"inventory_checks": 10, "retrieval_blocking": 0,
    "citation_blocking": 0, "uncertainty_blocking": 0, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```
（示意结构；正式字段以 output_contract 为准，上述为追加对账与诚实性字段。）

## 4. 数字门槛（交付前必须全部通过）

1. inventory 行数=真实文件数；每个可读文件有 sha256；不可读全部 reason+recovery
2. readable 文件全进索引；version 必填；重复副本归并 canonical 命中不重复计数
3. version_context 命中匹配（最新⇒链末端；vN⇒该版本）；零召回登记 no_evidence 不硬答
4. 每论断≥1 引用；引用文件+版本真实；quote 逐字；定位至少一种可复算
5. 论断数字全部有引用支撑（claim 级综合；版本标识数字剥离）
6. 管理性注记不得引为科学修订证据（否定免责语境合规）
7. unanswered 有 reason+searched；conflicts 双方并列逐字；high confidence 全回链通过
8. no_evidence⇒high/blocked+missing；partial⇒≥medium+missing；searched_scope 每问题必填
9. replay.steps 完整+script_versions+corpus_digest；rerun digest 一致（或注明仅结构核验）

任一门槛未过：能修则修（修引用/修分级，**不放宽判据**）；不能修则 gaps/needs_review 显式登记 + status=partial。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 文件不可读（权限/扫描件/损坏） | unreadable_reason 登记，计入检索范围声明，不猜测内容 |
| 引用文件幻影/版本错 | citation_file_unknown / version_mismatch FAIL，回改引用 |
| quote 篡改/不逐字 | quote_not_verbatim FAIL，回原文重取 |
| 定位错（char/paragraph） | 重算真实偏移（text.index），不手数 |
| 论断数字无据 | number_not_supported FAIL，补引用或删数字 |
| 管理性注记引为科学修订 | admin_note_misuse FAIL，改引正文证据或删论断 |
| 零召回硬答 | hard_answer_without_evidence FAIL，改 unanswered+missing |
| 证据冲突 | conflicts 双方 quotes 逐字并列+note，不擅自取舍 |
| 部分可答 | status=partial+missing 清单+level≥medium |
| 版本语境不明 | 默认最新版并说明；指定 vN 严格匹配 |
| 空输入 | 各器退 1+empty_input summary，不报 ALL PASS |
| 坏 JSON/文件缺失 | 退 2 INPUT_UNUSABLE |
| 预算不足 | 数值类问题优先（易核对），按流水线落盘已完成步骤，partial 列明 |

## 6. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 四器真实跑过？blocking 合计=0（或 FAIL 已显式登记+partial）？
3. [ ] 每论断有引用且 quote 逐字+定位可复算？
4. [ ] 重复副本归并？版本语境匹配？管理性注记未引为科学修订？
5. [ ] 零召回问题敢说没有+说明缺什么+检索范围？
6. [ ] 冲突双方并列？partial 有 missing 清单？
7. [ ] confidence 与回链结果一致（high 全通过）？
8. [ ] replay 记录他人可重走？corpus_digest 锁定输入？rerun digest 一致？
9. [ ] run_log.md 记录真实命令与输出？四件套齐全？
10. [ ] status 诚实（partial 不冒充 success）？不编通顺答案？

## 7. 效率约束

- 索引/检索/哈希/比对/计数一律脚本执行（scripts/ 已捆绑），不手算大表。
- 分块固定 200 字符窗口、评分确定性（命中词数/问题词数），无随机，跨哈希种子产物一致。
- 模型请求优先用于论断拆解与作答，机械回链核验交给脚本。
- 四器均纯 Python3 标准库（hashlib/csv/json/re），无第三方依赖、无网络。

## 8. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ 真实 9 文档知识库 + 问题清单。
调用：按 §2 流水线执行 → `/app/output/result.json` + 四器审计 CSV + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","reconciliation":{"inventory_checks":10,"retrieval_blocking":0,"citation_blocking":0,"uncertainty_blocking":1,"all_pass":false},"unanswered":[{"question_id":"q3","reason":"知识库无户外现场数据","searched":"11文件全量索引"}]}`（仅示意接口，不是任何真实案例答案）。

## 附：捆绑脚本（scripts/，真实可运行）

- `scripts/library_inventory.py` — 知识库清点/别名归并/版本血缘/恢复可行性（10 项计数断言）
- `scripts/kb_index_retrieval.py` — 索引与检索范围审计 R1-R6（确定性分块/重复归并/版本语境/零召回）
- `scripts/citation_backlink_audit.py` — 引用回链审计 C1-C9（逐字/定位复算/数字支持/管理性注记边界/硬答拦截）
- `scripts/uncertainty_replay_audit.py` — 不确定性分级与复跑审计 U1-U8（敢说没有/缺什么/corpus_digest/digest 对照）
- `scripts/make_demo.py` — 本地实测演示数据生成器（random.seed(42) 固定；仅本地复跑用，评测不依赖）

脚本均 UTF-8 Python3 纯标准库；用法与判据以脚本头部 docstring 为准；产物写入 --out 目录后移入 /app/output/。本地实测（11 文件库 5 问题）：正例检索 11 文件 10 分块 1 零召回 1 重复组 blocking=0+引用 4 答 1 未答 6 引用 5 检查 blocking=0+不确定性 5 问题 3 复跑步 6 检查 blocking=0，16 个对账产物；坏例 3 组全检出（检索 3/引用 13/不确定性 7 blocking，rc=1 优雅判定），空输入退 1、坏 JSON 退 2，PYTHONHASHSEED=1/999 产物 SHA256 一致，make_demo 一键重建后三器复跑 blocking=0 一致。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
