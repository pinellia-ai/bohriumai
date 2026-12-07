# 提交说明 · challenge-4ca18f1d（写作25｜专业领域中英术语库建设）

## 交付清单

| 项 | 位置 |
|---|---|
| Skill 本体 | `SKILL.md` |
| 脚本 | `scripts/`（7 个 .py，纯标准库） |
| 冻结公开任务与材料 | `resources/frozen_materials/`（三案 input.json + 6 作品来源） |
| 使用说明 | `README.md` |
| 依赖 | `requirements.txt` |
| 公开链接 | `GITHUB_URL.txt` |
| 自测 | `selftest/`（三套件，随提交包分发，零参数复跑） |

## 实测记录（可复跑）

自测脚本在提交包 `selftest/` 下（随包分发，供评审复跑；不是运行依赖）。复跑：

```bash
python3 selftest/run_all.py
```

提交包内可直接复跑的是主流程与核验器：

```bash
python3 emit_terms.py --out ./output
python3 verify_terms.py --case resources/frozen_materials/cases/C01/input.json --out ./output/C01
```

| 组 | 内容 | 结果 |
|---|---|---|
| A | 三案端到端 + 七产物完整性 + raw/ + 包内不被污染 | PASS |
| B | 正例零误报（三案核验器退出码 0） | PASS |
| C | **15 个坏例全检出**（从正例产物篡改真实字节） | 15/15 |
| D | 边界退出码分层（无参数/坏案例/空产物/损坏 JSON/材料缺失回落/无回落 blocked） | PASS |
| E | 跨种子字节一致（PYTHONHASHSEED=1/999/12345，**同一工作目录**） | PASS |
| F | 三模式冻结映射 + 六项变更请求结论 + 7 入口去重为 6 作品 + term_id 保留 | PASS |
| G | 文档 code ↔ 实现双向零缺口 | PASS |
| I1–I12 | 不变量反例对照 | 12/12 |
| CP-A | 官方形态三案：契约真读/回落诚实/落盘确定性/证据层 | 63/63 |
| CP-B | 坏例：缺契约不伪造/无回落 blocked/空输入不虚假成功 | 11/11 |
| CP-C | 反例对照：真材料 vs 回落 origin 翻转/篡改 quote 仍拒绝 | 5/5 |
| CP-D | 边界幂等：重跑步骤稳定/跨种子字节一致/零参数三案 | 4/4 |

**合计 回归 59/59 + 不变量 12/12 + 契约证据 83/83 = 154/154 PASS。**

### 三案产出

| 案例 | 模式 | collected | pending | 说明 |
|---|---|---:|---:|---|
| C01 | audit | 4 | 3 | 旧表 7 条全部自报 collected，重判后 3 条降级 |
| C02 | build | 6 | 0 | 6 条全部有真实原文定义句 |
| C03 | maintain | 5 | 1 | 六项变更请求全部执行；总孔容如实转待补证 |

C01 三条降级理由（全部有据）：
- T03 介孔 —— 旧证据 E03 是编者转述，`excerpt_id EX1-99` 不存在
- T04 总孔容 —— 材料中无独立定义句，旧英译 `pore capacity` 无出处
- T07 吸附滞后 —— 旧证据 E07 讲的是 BJH 低估，与吸附滞后错配

C03 六项请求执行结论：

| 请求 | 结论 |
|---|---|
| CR1 核对孔容对应 | `mapping_unverifiable_pending`（材料确无定义句，不硬凑） |
| CR2 合并重复词形 | `merged`（T02 → T01，记录去向） |
| CR3 同论文不同入口 | `deduped`（S7 → S1，保留 original_source_id） |
| CR4 核对孔宽边界 | `boundary_verified`（用原文替代旧转述） |
| CR5 尝试新增 | `existing_term_upgraded`（补真证据，不新建重复条目） |
| CR6 说明访问限制 | `limitation_recorded` |

## 开发中实测发现并修掉的缺陷（13 项）

1. **词条式定义全被误判为 term_usage**
   Gold Book 的 `Pore with width not exceeding about 2.0 nm (20 Å).`
   没有 `is defined as` 这类框架，`DEFINITION_CUES` 全不命中。
   → 补 `gloss_definition()`：句首中心词 + 限定修饰 + 无叙述性标志，三条同时满足。

2. **单复数不做词形归一**
   术语表写 `micropore`，原文写 `micropores`，裸子串匹配查不到。
   → 补 `term_present()`：逐词单数化后按序匹配（不做模糊匹配）。

3. **条件式定义漏判**
   `Adsorption hysteresis arises when …` 是标准定义句但无框架词。
   → 补 `conditional_definition()`：**句首主语锚定** + 定义性谓词。
   句首锚定是关键，防止把「样品的某属性如何」误收。

4. **括注单位式定义漏判**
   `Specific surface area (m2kg−1) determined from …` 中心词后跟的是括注单位，
   不是介词，`GLOSS_HEAD` 不匹配。
   → 补 `GLOSS_UNIT_HEAD`。反例对照：`… determined for the sample was 320 m2/g`
   仍正确判为 term_usage。

5. **专名展开式变体漏匹配**
   规范术语 `Brunauer–Emmett–Teller surface area`，
   原文写 `the Brunauer, Emmett, and Teller model`，两边都不含对方形式。
   → 补 `named_variant_present()`：要求**全部**专名 + 中心词组命中。
   反例：只提 `Brunauer and Emmett` 不算。

6. **阅读范围靠关键词臆断**
   原实现用「scope 里有没有『全文』二字」推断，
   把「整条读完」的 Gold Book 词条误判成未取得全文。
   → 改为四档显式判定：来源声明 > 整条读完 > 仅/摘要 > `null`（未知不臆断）。

7. **build 探测既漏又误**
   `find_excerpts` 裸子串匹配：BET 的真定义句（展开式）漏掉，
   短词 `BET` 又会命中任何含 bet 字母串的词。
   → 改走 `term_present`；短探测词（≤4 且全大写）按独立词匹配。

8. **把别的术语的定义当成本术语的证据**（**由独立核验器 V05 抓出**）
   `Porosity is defined as the ratio of the total pore volume to …`
   含 total pore volume 且是定义句，但它定义的是 porosity。
   → 补 `defines_this_term()`：要求术语处于**被定义主语位置**
   （句首主语 / 词条中心词 / `are called X` 命名式）。
   这是本作品里独立核验器发挥作用的直接证据。

9. **版本快照目录被当成待处理案例**
   GitHub 作品目录下有 `v1/` 快照，里面也有一套 `cases/C0X/input.json`。
   `find_cases` 递归扫描时把它也当成案例，案例数翻倍且产物写进 v1 污染快照。
   → 遍历时跳过 `v\d+` / `snapshot-*` / `outputs` 目录；
   回归 A 组新增 `A_exactly_three_cases` 断言。

10. **产物写回 Skill 包内造成污染**
   冻结案的 `output_directory` 相对 input.json 解析后落在包内，
   每跑一次就在 Skill 目录生成 `outputs/`，污染提交包。
   → 冻结材料的产物一律落到本次运行的输出根；回归 A 组断言包内不被污染。

11. **SKILL.md 承诺读官方契约，脚本零实现**（v2，官方实物探针抓出）
    Step 0 写「读 output_requirements 指向的官方文件，以它为准」，
    但 grep 7 个脚本 3123 行零命中。
    → `find_contract()` 真读 instructions/output_requirements/scoring-overview，
    登记哈希并提取 14 条约束；读不到记 missing 不伪造。

12. **官方案例材料缺失 → blocked 零实质产物**（v2，官方 C01 探针 collected=0）
    v1 回落链只在「找不到任何案例输入」时启用；官方案例输入存在但
    materials/ 未随包分发时直接 blocked。
    → 按角色回落包内冻结材料，origin=case_with_frozen_fallback 如实标注；
    官方三案探针 collected=4/6/5，独立核验全 0。

13. **空表核验虚假成功 + 回落基准假 critical**（v2）
    blocked 空表无实质核验对象却报 all_pass/rc0；
    核验器重建 pkg 时回落生效，拿 6 作品比空表 0 → 假 V08 critical。
    → 空表标 V00_empty_input_blocked（rc3）；
    数量基准不可比时标 V08_baseline_not_comparable（warning）跳过核对。

## 关键设计取舍

### 为什么自带冻结材料

官方公开包 `resources` 只声明 6 个 data 文件，`materials/` 实物不随包分发。
实测：直接按案例声明路径取材料 → `blocked` 且**零产物**。

题面允许「选手按申报领域提交并提前冻结自己的公开建表任务」，
故自带一份真实公开文献的有限摘录，并做三件事保证诚实：
1. `run-log.material_provenance.origin` 标 `bundled_frozen_materials`；
2. 材料 README 写明来源、DOI、许可与交叉核实记录；
3. **如实记录缺口**：IUPAC 报告中总孔容与孔径分布确实没有独立定义句，
   因此 `brief.json` 不列这两个主题，C03 的 CR1 正确处理是转待补证。

材料真实性核实：W1 卷/期/页/年份经出版商落地页与 Crossref API 两个独立来源一致；
孔宽边界经 IUPAC 报告与 Gold Book 三条词条互证一致。

### 为什么核验器要独立重建回查池

若核验器拿产物自报的 `sources.json` 当基准，
产物把 quote 和 source 一起改写就会**自证通过**。
不变量 I10 专门验证：同时篡改 `evidence.json` 与 `sources.json`，
核验器仍然拒绝（因为它回查的是**原始材料**）。

### 不声称增益

题面要求增益主张须有同输入/模型/工具/预算的基础 Agent 对照。
**本作品未做该对照，故不声称任何增益倍数**，只陈述可核验的判据与实测通过率。

## 运行条件

- Python 3.8+，仅标准库
- 全程离线，`network_used=false`
- 无需渲染器、无需第三方包
- 参考套件预算（40 步 / 20 分钟）内，确定性部分一次命令完成