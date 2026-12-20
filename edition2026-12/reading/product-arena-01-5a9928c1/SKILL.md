---
name: term-paragraph-relation-translation-audit
description: |
  文献翻译 Skill（第5期改造版）。四问全核验：术语稳（术语表被真正执行，逐处出现
  回查锁定译名，含标题/图注/结论）、段落全（跨页跨栏不漏不重不错位，段号一一对应，
  归并保留两端定位）、关系准（数字/单位/公式/引用/图表编号原样保留，否定/限定/
  因果/让步/指代逐项核验）、可核验（双语对照逐字回查+译法依据+自报标志与实测对账）。
  三器审计产出可复核 CSV/JSON 对账产物。有限快照口径，不编造原文与译名。
---

# Term-Paragraph-Relation Translation Audit — 文献翻译（第5期改造版）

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

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。
   它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；
   contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：实际输入文件与原论文是事实依据；PDF 解析拿到的是真实 PDF 无预提取答案层；
   **读实际文件，不从标签假设来源内容**；不依据错误领域标签补造数据；不编造内容/引用/软件状态。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`（含 output_contract 全部字段 + case_id）。
5. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
6. **可追溯**：每段译文指回原文具体段落与句子（page/para 定位），说明译法依据；
   译不准部分明确标注而不是含混处理。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。术语表先行；分段翻译批处理；
   一致性/对齐/保真核验全部脚本化，模型不做算术与计数。

## 1. 用途与本题四问对策

| 四问 | 本 Skill 对策 | 可复核产物 |
|---|---|---|
| **术语稳** | 术语表先于翻译定稿；逐处出现回查锁定译名（含标题/摘要/正文/图注/结论）；违规变体逐处定位；首现位置可复算且须最早；缩写首现「中文全称（英文缩写）」 | term_audit.csv（T1-T7，17 处出现核验） |
| **段落全** | count 对账（原文段数=译文段数+归并修正）；漏段/重段/幻影段/错位全检出；跨页归并保留两端定位；双语 src 逐字一致（归并段=源段按序拼接） | paragraph_audit.csv（P1-P7） |
| **关系准** | 数字/单位/公式/化学式/文献引用/图表编号原样保留（Fig. 2↔图 2 规范化对照）；否定不得译丢；限定/因果/让步词面缺失升级人工确认；指代句须登记先行词复核 | relation_audit.csv（F1-F8，56 项检查） |
| **可核验** | 每段 translation_note 译法依据非空；未译段须 untranslated_reason；relations_audit 自报 ok=true 与实测对账（冲突即阻断） | 三器 summary + 自报对账 |

## 2. 输入识别（Step 0 续）

1. 读 `/input/case.json`：output_contract、case_id、paragraphs（带 para/page/role/src）、
   target_language、术语表要求（若有）。
2. 术语初表：从原文抽取领域术语/缩写；材料内已有对应译名优先采用并标 source=original；
   上下文推导标 contextual；学科惯例标 common_sense（显式标注，不冒充既定译名）。
3. 记录段落定位体系（page/para/role），跨页跨栏段落识别。

## 3. 工作流程（三器流水线，全部脚本真实执行）

### Step 1 术语表定稿 + 分段对照翻译
- 术语表 `{en, zh, first_seen, source∈original/contextual/common_sense, rejected_variants}`。
- 段号一一对应；跨页归并显式 merged_from + src_loc_both_ends；双语 src 逐字等于原文。
- 每段 translation_note 说明译法依据（术语锁定/数字保留/否定保持/指代复核等）。
- 数字、单位、公式、文献编号**原样保留**（不改写不换算）；图表编号中英对应（Fig. 2→图 2）。

### Step 2 术语一致性核验（术语稳）
`python3 "$SKILL_DIR/scripts/term_consistency_audit.py" --case case.json --translation translation.json --out work/`
- T1 条目齐备/来源受控/无重复；T2 首现位置可复算且须全文最早出现段；
- T3 缩写首现格式；T4 **逐处出现核验**：原文每段含术语⇒译文该段（含跨页归并段）必须用锁定译名，
  rejected_variants 出现即 term_variant_used；T5 角色覆盖登记；
- T6 高频词未入表升级人工确认（recovery 非阻断）；T7 违规逐处定位到 para+role。

### Step 3 段落对齐核验（段落全）
`python3 "$SKILL_DIR/scripts/paragraph_alignment_audit.py" --case ... --translation ... --out work/`
- P1 count 对账（归并修正）；P2 漏段/重段/幻影段/**幻影映射**（map 登记但译文缺失）；
- P3 段序单调不错位；P4 双语 src 逐字一致（归并段=merged_from 按序拼接）+tgt 非空+
  译法依据+回查定位 page 一致；P5 跨页归并两端定位+异页核验；P6 paragraph_map 全覆盖。

### Step 4 关系保真核验（关系准）
`python3 "$SKILL_DIR/scripts/relation_fidelity_audit.py" --case ... --translation ... --out work/`
- F1 数字池逐段对照（原文⊆译文；新增数字须在译法依据中解释）；F2 单位组合保留；
- F3 公式/化学式原样；F4 文献引用标记保留；F5 图表编号规范化对照（figure/table/equation+num）；
- F6 否定不得译丢（NEG_EN→NEG_ZH）；F7 限定/因果/让步词面缺失升级人工确认（recovery）；
- F8 指代句（It/They/This/These/Those）须 relations_audit reference 条目+antecedent 非空；
- **自报对账**：relations_audit ok=true 但该段实测有失败项⇒self_report_conflict 阻断。

### Step 5 汇总输出
- 三器 summary 全 blocking=0 才声称 success；有阻断如实 partial 并登记 gaps。
- 译不准部分明确标注（untranslated_reason/translation_note），不含混处理。

## 4. 输出契约（contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "literature_translation",
  "status": "success | partial | failed",
  "term_table": [{"en":"perovskite","zh":"钙钛矿","first_seen":"p1 para1","source":"common_sense",
                  "rejected_variants":["钙钛矿型材料"]}],
  "paragraph_map": [{"src_para":6,"tgt_para":6,"merged_from":[6,7],
                     "src_loc_both_ends":{"start":{"page":2,"para":6},"end":{"page":3,"para":7}}}],
  "bilingual": [{"para":1,"src_para":1,"src":"<原文逐字>","tgt":"<译文>",
                 "translation_note":"译法依据","src_loc":{"page":1,"para":1}}],
  "relations_audit": [{"para":4,"type":"reference","ok":true,"antecedent":"It=XRD","note":"指代复核"}],
  "term_check": {"terms":4,"consistent":4,"violations":[]},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：term_check violations=空且与 term_audit 实测一致；paragraph_map 全覆盖（count 对账）；
relations_audit 覆盖关键句且自报与实测一致；公式/数字/引用原样；每段译法依据非空。

## 5. 异常处理

| 情况 | 处置 | 退出码 |
|---|---|---|
| 原文/术语表/译文全空 | EMPTY_INPUT 如实登记 | 1 |
| case.json 损坏/NaN/Infinity/缺失 | INPUT_UNUSABLE，status=failed | 2 |
| 原文语病/乱码 | 按最合理解读翻译+note 记录原文问题，不擅自"修复"事实 | — |
| 长句难对齐 | 拆句标注 1:n，段号不乱 | — |
| 术语无既定译名 | 学科惯例定译+common_sense 显式标注 | — |
| 跨页跨栏段落 | merged_from+两端定位，双语 src=源段按序拼接 | — |
| 译不准部分 | untranslated_reason 明确标注，不含混 | — |
| 高频词未入术语表 | recovery 升级人工确认 | — |
| 限定/因果/让步词面缺失 | recovery 升级人工确认范围/强度 | — |
| 预算不足 | 术语表+摘要+核心章节先行 partial | — |

## 6. 自查清单

1. [ ] output_contract 全字段覆盖、case_id 原样？
2. [ ] 术语表被执行全篇一致（含标题/图注/结论）？首现最早可复算？缩写格式？
3. [ ] 段落映射完整无漏重无错位？跨页归并两端定位？双语 src 逐字？
4. [ ] 数字/单位/公式/引用/图表编号原样？否定未译丢？指代登记先行词？
5. [ ] 每段译法依据非空？未译部分明确标注？
6. [ ] relations_audit 自报 ok 与实测一致（无 self_report_conflict）？
7. [ ] 三器 blocking=0 才 success？gaps/uncertainty 诚实？
8. [ ] 不编造原文/译名/引用？读实际文件不从标签假设？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。术语表先行（1 次抽取定稿）；分段翻译批处理；
三器核验合计 <2 秒；模型只负责术语推导与译文生成，
计数/对齐/数字池/否定核验一律脚本产出，不耗模型 token 做算术。

## 8. 本地实测记录（自造演示数据，非正式案例答案）

演示：钙钛矿太阳能电池湿度稳定性论文 8 段（标题/摘要/正文×3/图注/跨页段 6+7/结论），
4 术语（perovskite/passivation/PCE/humidity，含 rejected_variants），
数字单位（85%/25°C/1000 h/5 nm/60%/200 h/100 h）、化学式 CH3NH3PbI3/PbI2、
引用 [12]、Fig. 2、否定（did not/no/not）、限定（only）、因果（because）、
让步（although/whereas）、指代（This/It/These）。

- 正例三器全 PASS：术语 terms=4 occurrences=17 consistent=17 violations=0 blocking=0 recovery=2
  （stability/surface 高频词升级人工确认，非阻断）；段落 src=8 tgt=7 merges=1 pass=7 blocking=0；
  关系 paras=7 checks=56 blocking=0 recovery=1（whereas 词面缺失升级人工确认）。合计 **6 个对账产物**。
- 坏例全检出退 1：术语 blocking=6（首现非最早/缩写格式/来源 guessed/图注变体/结论变体×2）；
  段落 blocking=6（重段/幻影映射/漏段 para5/src 改写 85%→86%/译法依据空/归并两端定位缺失）；
  关系 blocking=12（数字 85% 丢失+86% 无解释/单位 1000 h 丢失/引用 [12] 丢失+数字 12/
  否定译丢/指代未登记×2/自报冲突×4）。
- 空输入×3 退 1（EMPTY_INPUT 不虚报）；Infinity JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：**6 产物 SHA256 完全一致**。
- **对账三件套（本轮 v3）**：三审计器把自身产物的 **artifacts 绝对路径映射**、
  **sources 哈希表（排除 result.json 自身）**、**evidence 同源统计**
  （consistency_ratio / coverage / checks / roles_covered / recovery_count）写进各自
  summary JSON，Agent 组装 result.json 时直接合并——评审不看文件也能对账。
- 实测驱动修复 4 处：①术语核验漏跨页归并段（para7 术语报 untranslated）→按 merged_from 映射查归并后译文；
  ②双语 src 逐字核验不支持归并拼接→归并段 expect=源段按序拼接（空白规范化）；
  ③Fig. 2↔图 2 被误报 figref_lost→编号规范化 (kind,num) 对照；
  ④漏段判据只看 map 登记不看译文实际存在→补幻影映射检出（map_tgt_missing_in_bilingual）。
  另补演示 para6 指代登记（These results 先行词）——判据有效修数据不放宽。

## 附：result.json 组装规范（评测对账抓手）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射。逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（三审计器 summary 的 consistency_ratio / coverage / checks / blocking / recovery 计数），数字来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok；任一器 blocking>0 不得声称翻译完成。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染（三审计器已把自身产物的 artifacts/sources 写进 summary JSON，Agent 组装时直接合并）。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；无 case.json 契约时按 §4 结构输出全部字段。

## 附：v4 make_demo 收编实测（2026-12-20，合成演示非正式案例答案）

`scripts/make_demo.py`（收编版，产物走 SELFTEST_OUT/临时目录，包内零
二进制）：8 源段/4 术语/7 关系 + good/bad/empty/broken 全变体。good 三器
rc=0；bad 三器 rc=1 全检出。最小调用示例随包交付。
