---
name: relation-graph-arrow-fix
description: 按输入给定的正确关系清单校正科研关系图（流程图/框架图/机制图）的箭头连接与方向，并按目标横竖版重排版面，保证节点标签关系一个不丢、无重叠无裁切。产出 figure.png + changes.md + 可编辑 figure.svg + result.json。当任务涉及"箭头连错""方向画反""横版改竖版""机制图重排""节点遮挡"时使用。
---

# 关系图箭头校正与版面重排

## Step 0：定位包根与输入

```bash
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
ls "$SKILL_DIR" "$SKILL_DIR/scripts"
cat /input/case.json          # 必读：case_id 与 output_contract
```

包根与 `scripts/` 都有同名入口，产物字节全等。

**最稳的调用方式：零参数自动发现**（无 `case.json` 时也能确定产物落点）

```bash
python3 "$SKILL_DIR/fix_relations.py"
```

按真实内容找输入（关系清单按 JSON 含 `nodes/edges/relations/links/arrows` 判定，
原图按 PNG 文件头判定，**不靠文件名猜**），产物写 **`/app/output`**
（不可写时退 `/output`、`./output`，可用 `OUTPUT_DIR` 覆盖）。
`result.json` 给出 `output_dir` / `figure_path` / `changes_path` / `result_path`
四个**绝对路径**，blocked 时也给。

显式参数同样支持：

```bash
python3 "$SKILL_DIR/fix_relations.py" <relations.json> <original.png> /app/output
python3 "$SKILL_DIR/audit_relations.py" <relations.json> /app/output --json /app/output/audit.json
```

**契约优先**：`case.json` 的 `output_contract` 定义必需文件。
实测官方 G02-R01 契约为 `figure.png` + `changes.md`（脚本自动读取并映射）。

## 核心判断（决定成败，先读这段）

输入是**位图** `original.png`。像素级"擦掉旧箭头再画新的"无法保证端点精确贴边、
方向正确、且不遮挡文字。而题面明确写着：

> 正确的节点连接关系、箭头方向及其代表的作用含义均由输入直接给出。

所以正解是**按 `relations.json` 精确重绘**——每条边的起止与方向由输入决定，
不靠视觉猜测，方向 100% 可控。原图只用于**取配色参考**与存在性核验。

但重绘绝不等于可以丢内容。题面同时禁止：

> 版面重排过程中不得靠擅自删除节点、标签或关系来腾出空间。

因此节点集合、标签文本（逐字）、边集合与方向都必须与输入**逐项对账**，少一个即判失败。
**不做原图 OCR**：节点文本一律以输入清单为准，不从位图猜文字（猜错就是篡改科学内容）。

## 工作流

1. **解析输入**：`parse_relations` 按别名探测 `nodes/vertices/objects`、
   `edges/relations/links/arrows`；边支持 `{from,to}` / `{source,target}` /
   `["A","B","label"]` / `"A->B"` 四种写法；nodes 支持 list 与 dict 映射。
   边里出现但 nodes 未声明的节点**补入而非丢弃**；用 label 指代节点时按标签匹配。
   **有边无法解析端点 → 直接 blocked**（静默丢弃等于删关系）。
2. **定朝向**：配置 `orientation/layout/target_layout` 优先，其次 `task.md` 文字
   （竖版/竖排/纵向/portrait vs 横版/横排/横向/landscape），都没有则默认竖版并登记。
3. **布局**：拓扑分层（含回路时按前驱最大层 +1，**不删边**）→ 层内重心排序减少交叉
   → 按文字实测尺寸定框（CJK 全宽 / ASCII 半宽）→ 长标签换行但逐字保留
   → 层内过宽时拆子行/子列（**不删节点**）→ 最小画布 420×420 → 朝向补白。
4. **渲染**：`figure.svg`（纯标准库，永远可用）+ `figure.png`
   （matplotlib 真字体真抗锯齿 → PIL truetype 兜底 → 都不可用则 blocked，**不画占位图**）。
5. **自检 + 重开实测**：8 项几何/内容检查 + PIL 重开真实 PNG 读像素（排除空白图）。

## 输出契约

| 文件 | 内容 |
|---|---|
| `figure.png` | 契约必需，重排后的关系图 |
| `changes.md` | 契约必需，含关系逐条对账表 + 自检表 + 限制声明 |
| `figure.svg` | 可编辑矢量（加分项） |
| `layout.json` | 全部节点坐标/尺寸/层号 + 每条边折线点，可复算 |
| `relations_check.json` | 逐项 `required`/`measured`/`pass` + `all_pass` + `honesty` |
| `result.json` | 平台约定 + `case.json` 契约映射 |
| `issues.json` | 过程问题清单 |

退出码：**0** 全通过 / **1** 有未通过项 / **2** 输入不可用（blocked 也落诚实报告）。

`all_pass` 只对可核验项求与；N/A 项（如单层图的朝向）`pass=null` 单列，
**绝不写成 `pass=true`**。

## 自检项（8 项，全部可复算）

| check | 判据 |
|---|---|
| `node_count` | 输入节点数 == 实际框数 |
| `edge_count` | 输入关系数 == 实际箭头数 |
| `labels_complete` | 换行拼回与原文逐字相同（去空白），不删科学限定语 |
| `arrow_endpoints_correct` | 每条箭头起点在 source 框边、终点在 target 框边 |
| `no_node_overlap` | 任意两框重叠面积 = 0 |
| `content_inside_canvas` | 全部框在画布内，无边缘裁切 |
| `orientation_matches` | 竖版高>宽、横版宽>高（层数≥2 才判，否则 N/A） |
| `png_readable_nonblank` | PIL 重开真实 PNG，非白占比 > 0.002 |

## 异常表

| code | severity | 处理 |
|---|---|---|
| `relations_missing` / `relations_unusable` | error | blocked(2) |
| `no_nodes_parsed` | error | blocked(2) |
| `edge_endpoints_unparsed` | error | **blocked(2)**，不静默丢边 |
| `render_unavailable` | error | blocked(2)，不画占位图 |
| `cycle_detected` | info | 含回路，按前驱最大层+1 定位，不删边 |
| `node_from_edge_only` | warning | 节点只在边里出现，已补入以免丢内容 |
| `edge_endpoint_matched_by_label` | info | 按标签匹配到节点 id |
| `orientation_defaulted` | warning | 输入未明确朝向，默认竖版并登记 |
| `canvas_padded_to_minimum` / `canvas_padded_for_orientation` | info | 补白，节点相对位置不变 |
| `node_overlap` / `arrow_endpoint_mismatch` / `label_text_lost` | error | 对应 check 判 False |
| `png_unreadable` | error | 产物不可读 |

## 必守边界

1. **关系与方向全部来自输入**，不自行发现生物机制或判断新科学结论。
2. **不删任何节点、标签、关系**来腾空间；拥挤靠留白与拆子行解决。
3. **不做原图 OCR**，不从位图猜文字。
4. **未在外部软件打开验证**，不声称已验证 Illustrator/Inkscape 兼容性。
5. 无渲染器时**不画占位图冒充**，如实 blocked。

## 自查清单

1. `case.json` 的 `output_contract` 必需文件都落盘了？
2. 节点数、边数与输入完全相等？标签换行后拼回逐字一致？
3. 每条边的 `source→target` 顺序与输入一致（没画反）？
4. 箭头端点都贴在对应节点框边（不是悬空或穿框）？
5. 任意两节点框重叠面积为 0？全部内容在画布内？
6. 目标朝向用**真实 PNG 尺寸**验过（竖版高>宽）？
7. PNG 用 PIL 重开过，非白占比 > 0.002、颜色数 ≥ 12（不是空白/假图）？
8. `honesty` 里 `nodes_deleted`/`edges_deleted` 都是 0？
9. 跨 `PYTHONHASHSEED` 跑两次，SVG/PNG/layout 字节全等？
10. `audit_relations.py` 输出 `AUDIT PASS (0 findings)`？

## 坑点（实测踩过）

1. **静默丢弃解析失败的边 = 删关系**。首版把无法解析端点的边只记 issue 就跳过，
   结果坏例 rc=0 蒙混过关。必须 blocked。
2. **层内节点过多会让"竖版"反而宽>高**（12 节点实测）。
   修法是按朝向拆子行/子列 + 沿短轴补白，**不是放宽朝向判据**。
3. **小图画布过小不可交付**（3 节点实测只有 179×555）。补白到最小 420×420，
   只加白边不改节点相对位置，故不影响任何几何判据。
4. **含回路的机制图不能用纯拓扑排序**（会死循环或丢节点）。
   Kahn 推进后剩余节点按前驱最大层 +1 定位，如实登记 `cycle_detected`。
5. **箭头端点要算射线与矩形边的交点**，不能用节点中心（会穿框）；
   同层边与回边必须侧向绕行，否则穿过其他节点。
6. **边标签要加白底垫片**，否则压在连线上不可读。

## 实测证据（本机真跑）

| 项目 | 结果 |
|---|---|
| 18 场景（14 正例 + 4 坏例） | **18 PASS / 0 FAIL** |
| 坏例退出码 | 4 例全部 rc=2 且按预期 reason 检出 |
| A 内容完整性（与输入逐项对账） | **14/14** 节点数/边数/标签逐字/边方向全一致 |
| B 朝向（第三方读 PNG 尺寸） | **14/14** |
| C 跨 `PYTHONHASHSEED=1 vs 999` | **14/14** SVG/PNG/layout **三件字节全等** |
| D 箭头端点几何 | **14/14** 全部贴对应节点框边 |
| 独立审计器（14 类审计码） | 正例**零误报**；**14 项篡改全检出**（删节点/反向边/删边/截断标签/重叠/移端点/翻朝向/SVG 缺箭头/空白 PNG/删 PNG/谎报汇总/虚假通过/声称验证外部软件/声称自行判断关系）；边界 2/2 |

未做过的检查（如实声明）：未在 Illustrator / Inkscape 中打开验证；未做原图 OCR。