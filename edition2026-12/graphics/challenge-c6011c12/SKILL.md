---
name: series-figure-style-unifier
description: 科研系列图的素材复用与风格统一。对一组 SVG 图稿执行确定性样式改写（配色/字体/线宽/图标素材），逐节点证明科学内容、版面朝向与节点数未被篡改，产出可编辑 SVG + 真实 PNG 预览 + 可复用的样式配置与素材映射，并落 result.json。适用于论文/汇报配图需要整套统一、新增图稿需沿用已确认规则的场景。
---

# G01 系列图的素材与风格统一

**核心判断（先读这一段，决定整条路线）**：用确定性 SVG 属性改写，不要让生图模型重画图稿。题面 Constraint 明文要求 `preserve the original scientific content, layout orientation and node counts of each figure`——生图模型重画必然改变节点数与文字像素，无法证明科学内容未被篡改，第 3 维度直接失分。SVG 是文本，只改样式属性（fill/stroke/font-*/stroke-width）就能**逐节点证明**结构与内容原样保留。素材复用同理：把给定素材 SVG 的内容组按精确对象匹配贴进目标位置，保留原 transform 与版面，而不是"画一个类似的图标"。

---

## Step 0（最高优先）读官方输入声明与 output_contract

```bash
cat /input/case.json 2>/dev/null || cat /input/input_manifest.json
```

**本题公开集只发 `input_manifest.json`，没有 case.json**（实测下载确认，四个案例 01-01…01-04）。manifest 里有三样别处拿不到的信息，脚本已自动读取：

| 字段 | 用途 | 不读的后果 |
|---|---|---|
| `case_id` | result.json 的 case_id **以官方为准** | 案例号缺失或自己编号 |
| `files` | 官方声明的完整文件清单，**逐项对账是否漏处理** | 自动发现漏了一张图也看不出来 |
| `exception` | **案例指定的保留例外** | 题面第 3 维度明文要求保留的部分被改掉 |

实测四案的 exception 均为 `"11-xx data.csv contains retained user-supplied T065 estimates"` → **T065 是须原样保留的用户自备标识**。

**保留例外优先于 terms.csv 授权**：即使 terms.csv 要求 `T065 → TP-065`，也**不得替换**，脚本会跳过该条并记 `term_conflicts_retention`。核验判据是「保留标识在产物 SVG 里真的还在」，不是「有没有发生冲突」。

对账不符时显式报码，不静默少处理：`manifest_file_missing`（声明的文件磁盘上没有）/ `manifest_file_unprocessed`（声明的 SVG 未纳入处理，error）。没有 manifest 时记 **N/A**，不假装有。

`output_contract` 定义 result.json 必须包含的字段与落点，**逐字段原样落实**。脚本已内置该逻辑（`apply_contract`），支持 `path` / `path_list` 两种类型，按契约给的 value 决定文件名与目录，不硬编码。

- 有 case.json → 按契约落盘，`contract_source=case.json`。
- **无 case.json**（本题公开集就是这种）→ 用内置默认契约：`figures/`（path_list）、`previews/`（path_list）、`assets_map.json`、`style.json`，`contract_source=builtin_default(no case.json)`。**绝不因为没读到契约就不落产物。**

result.json 固定落 `/app/output/result.json`（或 `OUTPUT_DIR` 指定目录），里面所有路径写**绝对路径**。

## Step 0.5 零参数直接跑（推荐入口）

```bash
cd /app/work
python3 /skills/weekly-skill/unify_series.py
```

脚本自动在 `/input`、`/app/input`、`/app`、`.` 下发现输入，自动定位输出目录（`/app/output` > `/output` > `./output`，可用 `OUTPUT_DIR` 覆盖）。**不需要先问路径、不需要先列目录**，先跑起来拿到产物再增强。

显式调用（输入位置特殊时）：

```bash
python3 unify_series.py <style.json> <out_dir> \
    --series <图稿目录> --assets <素材目录> \
    --assets-map <assets_map.json> --terms <terms.csv>
```

 flags 可放在位置参数之前或之后，都能解析。

## Step 1 分类输入（按真实内容，不靠文件名猜）

| 类别 | 判据 |
|---|---|
| 系列图 SVG | 含 viewBox 且（≥2 个 text 或 ≥6 个图元）；或名字含 series/fig/panel |
| 素材 SVG | 图元少、无 viewBox 的单对象图 |
| 样式 JSON | 含 palette/colors/font_family/stroke_width/rules |
| 素材映射 JSON | 含 assets_map/asset/mappings/assets |
| 术语 CSV | 唯一授权的文本替换来源 |

三条硬规则：
1. **排除自己的输出目录**（out/output/figures/previews/…）与自身产物
   （result.json / style.json / schema 以 `g01-` 开头的配置），否则上一轮产物
   会被当输入读回来造成自我污染。
2. **解析不了的 SVG 仍登记为系列图**，让下游显式报 `svg_unparsable`。
   静默丢弃 = 隐瞒失败。
3. 路径比对两侧都归一到绝对真实路径再比（相对/绝对混用会漏匹配）。

## Step 2 建立统一规则

- 调色板：支持 `palette` dict / `colors` list / 顶层直写。
- **已在目标调色板里的颜色必须恒等映射**。否则第二轮复用配置时会把目标色又
  映射到另一目标色，导致复用不幂等。
- 彩色（max−min>12）按序映射到目标彩色；灰阶按亮度就近映射；调色板无灰阶时
  **保持原灰阶**——不把坐标轴和文字染成彩色。
- **素材内部用色也要纳入颜色映射**：素材贴进图后它的描边/填充同样属于该图
  实测调色板，只按系列图建映射会让素材色永远落在调色板外。

## Step 3 执行改写（只动样式，不动结构）

改：`fill/stroke/stop-color/flood-color/lighting-color`、`font-family`、
`font-size`、`stroke-width`。三种写法都覆盖：属性形式、内联 `style=""`、
`<style>` CSS 块。

**不动**：`x/y/cx/cy/d/points/transform/width/height/viewBox`。

文字只在 `terms.csv` 授权时替换（按 old 长度降序，避免短词吃掉长词）。
无授权则一个字都不改。

素材替换：按 `id` / `class` / `aria-label` / `data-object` **精确匹配**对象，
不模糊猜。替换后加 `data-object` / `data-asset` 标记与
`translate(...) scale(...)` 保持原版面。

- 某图不含该对象 → 标 `not_applicable`，**不报 error**（映射表覆盖整个系列，
  不是每张图都含全部对象）。
- 只有**所有图都找不到**该对象时才在汇总层判 `object_not_found`。
- 数量与期望不符 → `asset_count_mismatch`。

## Step 4 四道核验（对应四个评分维度）

| 维度 | 硬证据 |
|---|---|
| 素材用对 | 逐项 applied_figures / replaced_total / expected_count 对账 + **官方 manifest 文件清单对账** |
| 风格统一 | 跨图实测 font_families / stroke_widths / font_sizes 集合相同且等于目标；彩色全在调色板内 |
| 内容保留 | 结构指纹前后比对：counts + texts + geometry + orientation + texts_sha256 + **保留例外标识在产物中真存在** |
| 交付合规 | 可编辑 SVG + 真实 PNG + 可复用配置 + result.json 契约字段齐全 |

**结构指纹故意不含样式属性**——它们正是本轮要统一的。

内容保留分两种口径：
- 未做素材替换 → counts/texts/geometry/orientation **必须全等**。
- 做了替换 → 登记 node_count_delta，文字按集合核验 `all_texts_retained`。

## Step 5 PNG 预览：三级链路，绝不画占位图

```
① Python 引擎 cairosvg / svglib
② CLI rsvg-convert / inkscape / resvg / magick / convert
③ 零依赖几何光栅化 rasterize_svg()（只依赖 Pillow）
```

**第 ③ 级是本题的关键兜底**：public-manifest 的 resources 只声明 4 个 data，
**没有声明任何渲染工具**，评测环境很可能既无 cairosvg 也无 CLI。此时仍必须
产出真实预览——它解析 SVG 的真实坐标、真实颜色、真实文字用 PIL 绘制
（rect/circle/ellipse/line/polyline/polygon/path 的 M/L/H/V/C/Q/Z、text/tspan，
继承样式 + 内联 style + CSS + translate/scale/matrix 全部生效）。

如实标注 `fidelity: geometry+text (no gradient/filter/clip)`，遇到渐变/滤镜/
裁剪/rotate 登记 `preview_fidelity_limited`（warning），**不谎称完整渲染**。

三级全不可用 → 落 render_report.json + 可执行补救命令 + 退出码 3，
**不画占位图冒充预览**（审计器 E18 会抓）。

## Step 6 独立审计（不采信脚本自报）

```bash
python3 /skills/weekly-skill/audit_series.py /app/output
```

审计器**重锚到被审目录的真实文件**，不信 result.json 记的绝对路径（否则
可能"审了别的文件"）。19 类检出码 E0–E18，覆盖：产物缺失/非 PNG/占位图/
宽高比不符、契约字段缺失、节点增删、几何移动、科学文字篡改、朝向改变、
画布改变、字体/线宽未统一、颜色出palette、可复用配置损坏、素材伪造、
自报撒谎。**E16 会真实复跑一轮验证幂等**（第二轮改动数必须为 0）。

---

## 退出码

| 码 | 含义 | 产物 |
|---|---|---|
| 0 | 全部 checks 通过 | 齐全 |
| 1 | 有 issue（部分成功） | **仍落齐全产物 + issues 明细** |
| 2 | blocked（输入不可用） | 落 result.json + 合法空占位配置 |
| 3 | 无任何可用渲染链路 | SVG 齐全，PNG 缺失 + 补救命令 |

**blocked 也必须落 result.json**，契约字段存在（可为空列表），
`style_config_path` / `assets_map_path` 指向合法空占位文件，下游能读结构。

## 异常表

| 情况 | code | 处理 |
|---|---|---|
| 样式无可执行规则 | style_rules_empty | blocked，不猜规则 |
| 样式 JSON 坏 | style_unreadable | blocked |
| 找不到系列图 | no_series_figures | blocked |
| 全部 SVG 不可解析 | all_svg_unparsable | blocked |
| 部分 SVG 不可解析 | svg_unparsable | partial，登记跳过项 |
| 素材文件缺失 | asset_not_found | partial |
| 对象在所有图都找不到 | object_not_found | partial |
| 数量不符 | asset_count_mismatch | partial |
| 颜色落在调色板外 | colors_off_palette | partial |
| 预览保真度受限 | preview_fidelity_limited | warning，如实登记 |
| 官方声明文件缺失 | manifest_file_missing | warning，如实登记 |
| 官方声明 SVG 未处理 | manifest_file_unprocessed | **error**，不静默少处理 |
| terms 与保留例外冲突 | term_conflicts_retention | warning，**按保留优先跳过替换** |
| 保留标识在产物中丢失 | retention_token_lost | **error** |
| 显式 --no-png | 预览项记 **N/A** | 主动跳过≠渲染失败，不判 FAIL |

## 效率约束（预算 64 请求 / 900 秒）

- **一条命令跑完全流程**，不要逐图手工调参；先跑零参数入口拿产物，再按 issues 定点修，不要反复全量重跑。
- 审计器只在最后跑一次；不要为每张图单独发起模型请求——本 Skill 的处理是确定性的，不需要模型参与。

## result.json 组装规范（**unify_series.py 已自动落实，Agent 无需手填**）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**映射（figures/、previews/、style.json、assets_map.json、report.md、series_check.json），逐个 isfile 自查后写入，缺的不进映射。
2. **sources**：产物 sha256 哈希表（**排除 result.json 自身**，防残留哈希自回收污染）+ 输入 style/assets_map 的 sha256。
3. **evidence（顶层必含）**：同源统计摘要（figures_delivered/previews_delivered/renderer_used/checks 计数/style_unified/content_preserved/retention_tokens），数字来自真实运行，禁止手填。
4. **uncertainties**：审美质量与语义正确性显式 `value=null`，不写 pass=true。
5. **status 与 checks 强一致**：checks 有 fail 时 status 不得为 ok；N/A 单列不冒充通过。

## 交付前自查

- [ ] result.json 在 `/app/output/`，含 case_id、output_contract 全部字段 + artifacts/sources/evidence/uncertainties
- [ ] `case_id` 取自官方 input_manifest（`case_id_source=input_manifest.json`）
- [ ] `input_manifest.all_declared_processed` 为 true（官方声明文件全处理到）
- [ ] `retention_exception.tokens` 里的标识在产物 SVG 中原样存在
- [ ] figures/ 每张图都有可编辑 SVG，previews/ 每张图都有真实 PNG
- [ ] style.json 与 assets_map.json 存在且可复用（含 reuse_instruction）
- [ ] 拿产出的 style.json 再跑一轮，改动数为 0；审计器 failures=0
- [ ] 未确认项（如"顶刊美感"）标 null，不写 pass=true
- [ ] 提交包内**只有文本文件**（png/pdf/docx 一律不得进包，否则本题 0 分）