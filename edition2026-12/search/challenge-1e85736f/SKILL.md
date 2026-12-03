---
name: incremental-literature-tracker
description: |
  最新文献发现与追踪 Skill。基于组织方增量导入状态的离线快照判定"真新增"：区分首次
  出现/版本演进（预印本→正式版→修订版）/滞后入库旧文献/重复转载/撤稿记录。每次输出
  带增量依据（与上一状态对比），重复与误报不推给用户。不声称全球最新性。
---

# Incremental Literature Tracker — 最新文献发现与追踪 Skill

## 1. 用途与适用范围

把"增量变化"做成可信的发现流：真新论文、版本更新、方向变化——同时过滤四类噪声：滞后入库的旧文献、重复转载、版本演进误报、撤稿记录。**离线约束**：语料带 organizer-local 增量导入状态；**不声称全球最新/实时覆盖**；"新"的判定=与导入状态对比，不是猜。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、主题范围、语料与**增量导入状态**（哪些记录哪些批次已入库）。
2. 盘点：记录清单、版本链线索（预印本 DOI/正式 DOI 关联、勘误标注）、时间字段（发表/入库/更新）。

## 3. 工作流程

### Step 1–3 水位 → 时间窗 → 去重 → 事件分类 → 提醒抑制（一条命令真实执行）

```
python3 scripts/incremental_track.py fetch.csv --state state.json \
    --window-start 2026-11-01 --window-end 2026-12-01 --tz +08:00 [--digest]
```

产出 `new_items.csv` / `suppressed.csv` / `window_audit.csv` / `state_new.json` / `track_summary.json` / `counts.json`。

**Step 1 基线与水位**
- `state.json` 存 `watermark`（上次看到哪里）与 `seen_keys`（已推送去重键）。首次运行无 state 视为全量基线。
- "新"的定义 = **去重键不在 seen_keys 且落在本期窗口内**，不是"这次抓到了就算新"。

**Step 2 稳定去重键与版本链归并**
- 键优先级：`doi:` （去前缀小写）> `arxiv:`（**剥掉 `v\d+` 版本后缀**，v1/v2 归同一实体）> `title:`（归一化标题+年份的 SHA1 前 16 位，大小写/标点/空白无关）。
- 事件四类：`new`（真新发现）/ `version_update`（已知论文新版本）/ `retraction` / `correction`。
- **`version_update` 默认降级不单独推送**（`notify=NO`，进 suppressed 标 `version_downgrade`）——旧文第 2 版不冒充新发现；`retraction`/`correction` 单独推送并标注关联原记录。

**Step 3 时间窗与降噪**
- 窗口 **左闭右开** `start <= published < end`，时区统一 `--tz`，避免跨窗边界重复或漏检；未给窗口时用水位 `published > watermark`，两者都给取交集。
- 抑制原因四类逐条留痕：`already_seen` / `out_of_window(before|after)` / `version_downgrade` / `unparsable_date`。
- `--digest` 按来源合并提醒，控制推送频率与信息密度。
- **输入健壮性**：缺必需列或行列数错位时**直接报错退出 2**，不静默错位读数（实测能抓出 CSV 少一列导致的字段整体偏移）。

### Step 4 方向变化提示（可选增值）
- 从新记录的主题分布看领域动向（新主题词出现频次），作为观察项而非结论。

### Step 5 幂等自检与输出（本期新增，不可跳过）
- **幂等验证**：用产出的 `state_new.json` 对**同一** `fetch.csv` 再跑一次，`new_items` 必须为 **0**。把两次运行的 `track_summary.json` 都留档作为"重跑不产生二次推送"的实证。若不为 0，说明去重键不稳定，须修键规则后重跑。
- `window_audit.csv` 逐项记录窗口起止（含开闭区间）、时区、水位前后、抓取数/窗内数/新增数，并断言 **抓取数 = 窗内数 + 抑制数**（无记录凭空消失）。
- `state_new.json` 是下次运行的输入，含新水位与累积 `seen_keys` 全量记录——任意一次增量都可复算追溯。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "incremental_tracking",
  "status": "success | partial | failed",
  "baseline": {"known_records":18,"batches":["b1","b2"]},
  "findings": [
    {"record_id":"r21","type":"new_work | new_version | late_indexed",
     "evidence":"首次出现于 b3；无基线匹配","version_chain":{"preprint_doi":null,"published_doi":"...","revisions":[]},
     "match_topic":"与主题查询 q1 相关","basis_quote":"..."}
  ],
  "filtered_noise": [
    {"record_id":"r22","type":"duplicate","matched_to":"r5","evidence":"同DOI转载"},
    {"record_id":"r23","type":"retraction","linked_to":"r7","note":"撤稿通知"}
  ],
  "trend_notes": ["新主题词出现：...（观察项）"],
  "gaps": [], "uncertainty_notes": ["仅覆盖导入批次内语料"], "changes": []
}
```

硬性要求：findings 每条有与基线对比的依据；version_chain 归并完整；噪声过滤逐条给依据；无全球最新性声明。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 导入状态缺失 | 无法判增量 → 如实说明，退化为全量主题清单 |
| 版本关系不明 | 标 uncertain，不强行归并 |
| 预算不足 | 版本链归并优先，趋势提示可省 |

## 6. 自查清单

1. [ ] "新"的判定基于水位与 seen_keys 对比？
2. [ ] 事件四类分开？version_update 未冒充新发现（notify=NO）？
3. [ ] 噪声（重复/转载/撤稿）逐条有抑制原因？
4. [ ] 无实时/全球声明？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] arXiv v1/v2 归同一去重键？标题归一化键稳定？
7. [ ] 窗口左闭右开、时区统一？window_audit 断言抓取数=窗内+抑制？
8. [ ] **幂等自检跑过**（同输入+新state重跑新增为0）？两次 summary 留档？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**去重键计算、窗口过滤、事件分类、抑制判定一律脚本执行**（`scripts/` 已捆绑），不逐条消耗模型请求；模型请求只用于版本关系存疑时的裁决与主题动向观察。先交 new_items.csv 与 state_new.json，再补趋势提示。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `incremental_track.py` | `python3 scripts/incremental_track.py fetch.csv --state state.json [--window-start … --window-end … --tz +08:00] [--digest]` | `new_items.csv`、`suppressed.csv`、`window_audit.csv`、`state_new.json`、`track_summary.json`、`counts.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` |

输入列：`source,raw_id,doi,arxiv_id,title,year,published,updated,event_type`。缺 `source/title/published` 或行列错位时脚本报错退出 2，先修输入再跑。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **离线语料约束**：检索/筛选/覆盖率判定仅依据组织方提供的语料快照与导入状态——**不声称实时联网检索、全球覆盖或最新性；不编造文献记录、引用关系、全文内容、法律状态**。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：每条结果/判定保留来源定位（语料文件/记录ID/字段/原文短句）。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
