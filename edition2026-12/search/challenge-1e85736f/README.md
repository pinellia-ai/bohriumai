# incremental-literature-tracker — 最新文献发现与追踪 Skill

## 用途

把"增量变化"做成**可信的发现流**：真新论文、版本更新、方向变化，同时过滤四类噪声（滞后入库旧文献、重复转载、版本演进误报、撤稿混入）。

核心口径：**"新"= 去重键不在 `seen_keys` 且落在本期窗口内**，不是"这次抓到了就算新"。

| 常见失效 | 本 Skill 的对策 |
|---|---|
| 抓到就当新，重复推送 | `watermark` + `seen_keys` 双基线，已见键抑制 |
| 预印本 v2 冒充新发现 | arXiv 键**剥掉 `v\d+` 后缀**，v1/v2 归同一实体；`version_update` 默认降级不单独推送 |
| 跨窗边界重复或漏检 | 窗口**左闭右开** `start <= published < end`，时区统一 |
| 撤稿混进"新成果" | `retraction`/`correction` 单独推送并标注关联原记录 |
| 抑制了却说不清为什么 | 四类抑制原因逐条留痕 + `window_audit.csv` 计数断言 |

## 触发语句示例

- "按本 Skill 判定这批抓取里哪些是真新增，把版本更新和重复转载过滤掉。"
- "上次追踪到 11 月 1 日，这次只推 11 月窗口内的新文献，时区按 +08:00。"
- "同一份数据再跑一次不能又推一遍，帮我验证幂等。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、主题范围、语料与**增量导入状态** | 必需 |
| `fetch.csv` | 列 `source,raw_id,doi,arxiv_id,title,year,published,updated,event_type` | status=failed |
| `state.json` | `watermark` + `seen_keys`（上次看到哪里、已推送哪些键） | 首次运行视为**全量基线** |
| 时间窗参数 | `--window-start/--window-end/--tz` | 未给窗口时用水位 `published > watermark` |

**输入健壮性**：缺 `source/title/published` 或行列数错位时脚本**直接报错退出 2**，不静默错位读数。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；盘点版本链线索与时间字段。
2. 一条命令跑完水位 → 时间窗 → 去重 → 事件分类 → 提醒抑制。
3. （可选）从新记录主题分布看方向变化，作为**观察项而非结论**。
4. **幂等自检（不可跳过）**：用产出的 `state_new.json` 对**同一** `fetch.csv` 再跑一次，`new_items` 必须为 **0**；两次 `track_summary.json` 都留档。
5. `reconcile.py` 对账；按 SKILL.md §4 汇总 `result.json`。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `incremental_track.py` | `python3 scripts/incremental_track.py fetch.csv --state state.json [--window-start … --window-end … --tz +08:00] [--digest]` | `new_items.csv`、`suppressed.csv`、`window_audit.csv`、`state_new.json`、`track_summary.json`、`counts.json` | 输入缺列/错位 → **2**；有对账问题 → 1 |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖。

### 稳定去重键（优先级从高到低）

1. `doi:` — 去前缀、转小写
2. `arxiv:` — **剥掉 `v\d+` 版本后缀**，v1/v2 归同一实体
3. `title:` — 归一化标题 + 年份的 **SHA1 前 16 位**（大小写/标点/空白无关）

### 事件四类与推送策略

| `event_type` | 推送 |
|---|---|
| `new` | 推送（真新发现） |
| `version_update` | **默认降级不单独推送**（`notify=NO`，进 suppressed 标 `version_downgrade`） |
| `retraction` | 单独推送 + 标注关联原记录 |
| `correction` | 单独推送 + 标注关联原记录 |

### 抑制原因四类（逐条留痕）

`already_seen` / `out_of_window(before|after)` / `version_downgrade` / `unparsable_date`

`--digest` 按来源合并提醒，控制推送频率与信息密度。

### 对账口径（互斥划分，避免重复计数）

`抓取数 = in_window_new + in_window_suppressed + out_of_window + unparsable_date`

四项**互斥**——抑制项若含窗外记录会被拆开归类，不会与 `out_of_window` 重复计入。

## 本地实测行为（演示数据，非正式案例答案）

用自造抓取数据端到端跑通，脚本实际输出：

- arXiv `2401.00001v1` 与 `v2` **归同一去重键**，v2 判 `version_update` 并降级抑制。
- `retraction` 记录**单独推送**并带关联原记录标注。
- **幂等实测**：用 `state_new.json` 重跑同一 `fetch.csv` → **新增 0 条**，两次运行 `reconcile` 均 **ALL PASS**。
- **健壮性实测**：demo CSV 故意少写一列造成字段整体偏移 → 脚本报错**退出 2**（不是静默产出 3 条 `unparsable_date` 假数据）。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `baseline`（watermark 前后、seen_keys 规模）+ `window`（起止、开闭区间、时区）+ `new_items`（逐条判定依据）+ `events`（四类计数）+ `suppressed`（四类原因计数）+ `idempotent_check`（重跑新增数，须为 0）+ `window_audit_file` + `reconciliation` + `gaps/uncertainty_notes/changes`。

## 异常速查

| 情况 | 处置 |
|---|---|
| 输入缺必需列 / 行列错位 | **报错退出 2**，先修输入再跑，不静默丢数据 |
| 无 state.json | 视为全量基线，明确声明首轮 |
| 日期不可解析 | 归 `unparsable_date` 单列，不猜日期 |
| 重跑新增 ≠ 0 | 去重键不稳定 → 修键规则后重跑，不交付 |
| 预算不足 | new_items + 对账优先落盘，方向变化 partial |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

语料带 organizer-local 增量导入状态，**不声称全球最新性或实时覆盖**；"新"的判定依据是与导入状态对比，不是猜测；不编造记录、版本关系与撤稿状态。

## 复用说明

`fetch.csv` + `state.json` 换成自己的抓取导出与状态文件即可复用。水位 + 稳定去重键 + 左闭右开窗 + 幂等自检这套结构可迁移到任何增量同步场景（订单增量拉取、日志去重入库、消息推送防重）。`incremental_track.py` 可独立用作带幂等保证的增量对账工具。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `incremental_track.py`**（水位/去重键/窗口审计/事件四类/幂等自检 + 输入健壮性校验），把原先描述性的增量判定改为脚本真实产出、可重跑验证的对账链。自查清单见 SKILL.md §6。