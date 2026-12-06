---
name: scientific-figure-local-edit-version-guard
description: 科研插图局部修改与连续版本保护。只改输入指定的图像对象（颜色/材质/形状/素材替换），保护区逐像素零改动，并按输入指定的历史底图版本做增量，完整继承此前已确认的修改。产出 figure.png、before_after.png、changes.md 与满足 output_contract 的 result.json。适用于多轮连续改图、指定历史版本回改、图例/节点对象替换；不处理成组文字与语言版本排版（归 G04）。
---

# 科研绘图 G03｜局部修改与连续版本保护

## Step 0（最高优先）：先读 output_contract，再动手

```bash
cat /input/case.json          # 拿 output_root 与 output_contract
cat /input/task.md            # 本轮到底改什么
ls -la /input/                # 看真实材料
```

`case.json` 的 `output_contract` 是**生死线**：它规定 result.json 必须有哪些字段、
每个字段指向哪个文件名。本题实测契约（G03-R02）：

```json
"output_root": "/app/output",
"output_contract": {
  "figure":     {"type":"path","required":true,"value":"figure.png"},
  "comparison": {"type":"path","required":true,"value":"before_after.png"},
  "changes":    {"type":"path","required":true,"value":"changes.md"}
}
```

**逐字段原样落实**，文件名一个字都不许改。result.json 必须含 `case_id`。
读不到 case.json 时按上述默认契约与默认目录落盘，**不要因为读不到就停下**。

## Step 0.5：最省事且最稳的调用方式 —— 零参数自动发现

```bash
SKILL_DIR=/skills/weekly-skill
python3 "$SKILL_DIR/edit_region.py"
```

零参数时脚本自己完成：
- 在 `/input`、`/app/input`、`/app`、`.` 下按**真实文件内容**发现修改说明 JSON、
  版本清单、PNG 底图与替换素材（不靠文件名猜，`req.json`/`hist.json`/`img_b.png` 也认得）；
- 输出目录按 `OUTPUT_DIR` 环境变量 > `case.json` 的 `output_root` > `/app/output`
  > `/output` > `./output` 依次确定；
- result.json 里给**绝对路径**（`figure_path`/`comparison_path`/`changes_path`/
  `output_dir`/`result_path`），blocked 分支同样给。

显式调用（材料路径已知时更精确）：

```bash
python3 "$SKILL_DIR/edit_region.py" /input/edit.json /app/output \
        --versions /input/versions.json --images /input --reference /input/reference.png
```

**为什么推荐零参数**：同赛道有题目公开材料**不含 case.json**，只写占位符会导致
"跑完了但评测找不到产物"，直接判 failed 得 0 分。零参数 + 确定性默认落点 + 绝对路径
三件套是防这个的。

## Step 1：确认底图版本（本题最容易失分处）

题面第 3 评分维度原文：

> 是否保留前几轮已确认的修改：多轮连续修改时，是否正确选用指定底图并完整继承此前已确认的修改结果。

**铁律：输入指定哪一版就用哪一版，绝不默认用"最新的 current.png"。**

`current.png` 常常是从早期版本分叉的另一支：它看起来更新，却**丢失了中间某轮已确认的修改**。
脚本 `choose_base()` 的优先级：

1. 输入 `base_version` / `base` / `from_version` / `base_image` / `version` 指定的版本；
2. 指定值写成路径别名（如 `v2.png`）时**归一到清单 id**，并按真实文件 sha256 对账；
3. 未指定时才取**已确认（confirmed）的最新版**，并登记 `base_version_defaulted` 警告；
4. 指定版本找不到 → **blocked**，如实报 `base_image_unresolved`，
   同时把一张真实底图原样交付（标 `modified=false`），
   **绝不偷偷改用 current.png 冒充正解**。

沿父链收集 `confirmed_ancestors`，写进 changes.md 与 result.json，证明没有跳版。

## Step 2：识别修改对象与保护范围

- 目标区域支持 5 种写法：`[x0,y0,x1,y1]`、`xywh`、`{left,top,right,bottom}`、
  `{x,y,w,h}`、**0..1 比例坐标**。容器型 `target`/`region` 用专门的容器探测取值
  （只取叶子值会漏掉 `{"left":...}` 这种写法）。
- 只给对象名没给坐标时，用饱和色块连通域定位，并如实登记
  `target_located_by_color_block`；定位不到就报 `target_not_located`，
  **不猜位置乱改像素**。
- 保护范围既可能在顶层 `protect`，也可能在每项里。**两处都读。**
- **目标区与声明保护区重叠 = 输入自相矛盾 → 前置拒绝该项**
  （`target_overlaps_protected`）。先改再报错等于保护区已被破坏，事后无法挽回。

## Step 3：只做局部修改（四类，全部可核验）

| 方式 | 做法 | 可核验证据 |
|---|---|---|
| `recolor` | 只染**对象像素**（显著异于邻域背景），按原明暗比例缩放 → **保住材质纹理** | 目标区色相方向偏差 ≤ 34 |
| `asset_replace` | 输入素材 LANCZOS 缩放贴合目标区 | 与素材缩放结果最大通道差 ≤ 2 |
| `reshape` | 按输入形状（圆/矩形）重绘，背景色取自**邻域真实众数** | 目标区像素真实变化 |
| 其他 | 如实标 `unsupported_edit_kind`，**不假装改了** | issues 里有记录 |

背景色一律 `border_mode_color()` 真实读像素取众数（并列取最小键保证确定性），
**不假设白底**。

**能力边界（题面原文）**：

> 本题主要关注图像对象的局部修改与连续版本保留（成组文字及语言版本排版归属 G04 处理）；
> 修改过程中不得凭空捏造或恢复原图中不存在的真实实验细节。

所以：替换素材只能来自输入；`reference.png` 只作风格/融合参考，
**不据其恢复原图没有的实验细节**；不改文字内容。

## Step 4：四道机器核验（缺一不可）

1. **`pixel_guard`** —— 逐像素双判据：
   - 目标区外改动像素必须 **= 0**；
   - 输入声明保护区改动像素必须 **= 0**（独立于第一条）。
   画布尺寸变化直接判失败。
2. **`target_changed_check`** —— 声称改了就必须真变，零改动判 `target_not_changed`（假修改）。
3. **`color_match_check`** —— 颜色类修改比对**色相方向**（明暗缩放会改绝对值，
   所以不能直接比 RGB 距离）。
4. **`inheritance_check`** —— 底图 sha256 与**清单里指定版本文件**的 sha256 对账
   （不是拿自己比自己）；祖先链无环；
   **祖先版修改的语义正确性标 `null`，不声称已自动确认**。

第 4 评分维度「视觉融合效果」给出可量化部分：`blend_check` 测接缝内外色差，
> 150 报 `seam_gap_large` 警告；审美自然度标 `null`，不吹已确认。

## Step 5：交付物与 result.json

```
/app/output/
  figure.png          # 真实修改后的图（契约必需）
  before_after.png    # 前后并排 + 目标区标注（契约必需）
  changes.md          # 简明修改记录：底图版本/祖先链/逐项/核验结论/限制（契约必需）
  region_check.json   # 全部核验明细，供审计器独立复核
  result.json         # case_id + 契约三键 + 绝对路径 + checks + issues
```

`all_pass` 口径固定：**`failed == 0 且 passed > 0`**。
N/A 项单列在 `all_pass_scope.not_applicable`，**绝不把 N/A 写成 pass=true**。

退出码分层：`0` 全通过 / `1` 有失败项（产物仍齐全）/ `2` blocked（输入不可用）。
**blocked 也落最小可用产物**：有底图就原样交付 figure.png + 对照图 + changes.md，
标 `figure_is_unmodified_base=true`，保证契约字段齐全，评审看得到真实图稿。

## Step 6：独立审计（强烈建议，一条命令）

```bash
python3 "$SKILL_DIR/audit_region.py" /app/output \
        --edit /input/edit.json --versions /input/versions.json
```

审计器**不采信 result.json 的自报结论**，重新读真实文件与像素：
- 从 versions.json **独立解析**指定版本文件当参照（否则底图被换时等于自证）；
- 用 `case.json` 的 `input_files.sha256` 核输入完整性（底图被替换的最硬证据）；
- 对照图必须真含 BEFORE/AFTER 区块：**差异只允许落在标注框轮廓带内**，带外零差异；
- 自报 `all_pass=true` 但独立核验有失败 → 报 `D15` 自报不实。

17 类审计码 D0–D16，退出码 `0/1/2` 分层。

## 异常处理表

| 情况 | 行为 | 退出码 |
|---|---|---|
| 读不到 case.json | 用默认契约 + 默认输出目录继续 | 0 |
| 找不到修改说明 JSON | `inputs_not_discovered` | 2 |
| 修改说明坏 JSON | `edit_json_unreadable` | 2 |
| 指定版本不存在 | `base_image_unresolved`，原样交付底图不冒充正解 | 2 |
| 替换素材缺失 | `asset_not_found`，该项不应用 | 1 |
| 修改方式无法确定 | `edit_kind_unsupported`，如实标未应用 | 1 |
| 目标无法定位 | `target_not_located`，不猜位置 | 1/2 |
| 目标区与保护区重叠 | `target_overlaps_protected`，**前置拒绝** | 1 |
| 保护区被改 | `protected_region_modified` / `declared_protect_modified` | 1 |
| 声称改了但零改动 | `target_not_changed` | 1 |

## 效率约束（预算 64 请求 / 900 秒）

- 全流程**一条命令**跑完，不要逐像素在模型里推理。
- 像素运算用 numpy 向量化，不用 Python 双重循环。
- 审计器定位对照图偏移用**小特征块粗定位 + 全图核一次**
  （暴力全偏移实测 53 秒，优化后 14 秒）。
- 遍历一律 `sorted()`，`PYTHONHASHSEED` 不同产物字节必须全等。
- 先落最小可用产物再增强：中断也有分。

## 自查清单（交付前逐条确认）

- [ ] `case.json` 的 `output_contract` 三个字段全部存在且文件名一致
- [ ] result.json 含 `case_id` 与**绝对路径**
- [ ] 底图 = 输入指定版本（sha256 对账通过），不是 current.png
- [ ] `confirmed_ancestors` 已登记且祖先链无环
- [ ] 目标区外改动像素 = 0；声明保护区改动像素 = 0
- [ ] 每个声称已应用的项，目标区像素真的变了
- [ ] 颜色类修改色相偏差 ≤ 34；素材替换与输入素材差 ≤ 2
- [ ] 画布尺寸未变
- [ ] before_after.png 真含前后两块真实像素
- [ ] changes.md 写清底图版本、逐项修改、核验结论、**未确认的部分**
- [ ] 跑过 audit_region.py 且 failures = 0
- [ ] 没有捏造原图不存在的实验细节