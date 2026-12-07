# series-figure-style-unifier

科研系列图的**素材复用与风格统一** Skill。对一组 SVG 图稿执行确定性样式改写，
逐节点证明科学内容未被篡改，产出可编辑 SVG + 真实 PNG 预览 + 可复用配置。

## 什么时候用它

- 一篇论文/一套汇报里多张插图配色、字体、图标画法不一致，需要整套统一。
- 新增或替换一张图稿，要沿用已确认的素材与样式规则。
- 需要**证明**原有科学内容（标签、数值、单位、节点数、版面朝向）没被改动。

**不处理**：从零创造科学内容；位图图稿的像素级重绘；把"顶刊风格/去 AI 味"
当作目标（题面明确不作为唯一评判标准）。

## 触发语句

> "把这组系列图的配色字体统一，素材按映射表替换，科学内容不能变"
> "新增的这张图要沿用之前确认的样式规则"
> "统一插图风格并给我可复用的样式配置"

## 快速开始

```bash
# 推荐：零参数，自动发现输入与输出目录
python3 unify_series.py

# 显式指定
python3 unify_series.py style.json /app/output \
    --series inputs/series --assets inputs/series \
    --assets-map assets_map.json --terms terms.csv

# 独立审计（不采信脚本自报）
python3 audit_series.py /app/output
```

## 文件分工

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 入口。工作流、判据、异常表、效率约束 |
| `unify_series.py` | 主脚本：发现输入 → 解析规则 → 改写 → 素材替换 → 四道核验 → 渲染 → 落盘 |
| `audit_series.py` | 产物级独立审计器，19 类检出码 E0–E18，重锚被审目录真实文件 |
| `selftest/` | 六步自测：造材料 / 全场景回归 / 不变量 / 审计器篡改实测 / 零参数发现 / **官方 manifest 层** |
| `requirements.txt` | 依赖说明（核心零第三方依赖，Pillow 用于兜底渲染） |
| `SUBMISSION.md` | 好任务 / 好作品 / 好效果 |

包根与 `scripts/` 各放一份脚本，两种挂载路径都能直接调用。

## 输入

| 类别 | 说明 |
|---|---|
| 系列图 SVG | 含 viewBox 与文字/图元的完整图稿 |
| 素材 SVG | 单对象图标（试管、培养箱、酶标仪…） |
| `style.json` | palette / colors / font_family / font_size / stroke_width |
| `assets_map.json` | 对象 → 素材 → 数量 → 适用图稿 |
| `terms.csv` | **唯一授权**的文本替换来源 |
| `case.json` | 可选。有则按 output_contract 落盘 |

## 输出契约速览

```
/app/output/
├── result.json          # case_id + output_contract 全部字段（绝对路径）
├── figures/*.svg        # 可编辑 SVG（统一后）
├── previews/*.png       # 真实渲染预览
├── style.json           # schema: g01-unified-style/v1，含 color_mapping + reuse_instruction
├── assets_map.json      # schema: g01-asset-map/v1，含 asset_sha256 + applied_figures
├── series_check.json    # 逐图明细 + checks + issues
├── report.md            # 人读报告
└── render_report.json   # 渲染链路与保真度（仅在降级时）
```

无 case.json 时用内置默认契约，`contract_source=builtin_default(no case.json)`。

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 全部 checks 通过 |
| 1 | 有 issue，**产物仍齐全** |
| 2 | blocked，落 result.json + 合法空占位配置 |
| 3 | 无任何可用渲染链路，落补救命令 |

## 关键设计

**1. 确定性改写而非生图重画。** 只改样式属性，不动 `x/y/d/points/transform`，
因此可以用结构指纹（counts + texts + geometry + orientation + texts_sha256）
逐节点证明科学内容原样保留。指纹**故意不含样式属性**。

**2. 复用幂等。** 已在目标调色板里的颜色恒等映射，拿产出的 style.json 再跑
一轮改动数为 0。审计器 E16 会真实复跑验证。

**3. 三级渲染链路。** Python 引擎 → CLI → **零依赖几何光栅化**。第三级只依赖
Pillow，解析 SVG 真实坐标/颜色/文字绘制，不是占位图。本题官方 resources 未
声明任何渲染工具，这一级是产得出预览的保证。

**4. 审计器不采信自报。** 重锚被审目录真实文件，独立解析输入素材比对结构，
真实复跑验幂等。

## 自测

```bash
python3 selftest/run_all.py
```

六步全自包含（自造材料，不依赖包外目录）：

| 步骤 | 覆盖 |
|---|---|
| 1 造材料 | 14 场景（8 正例 + 6 坏例） |
| 2 全场景回归 | 14/14：正例零误报 / 坏例全检出 / 退出码分层 |
| 3 不变量 | 科学内容保留 17 图 / 统一性正反探针 / 跨种子 8 场景字节一致 / 素材真实性 6 组 / 复用幂等 |
| 4 审计器 | 34/34：8 正例零误报 + 23 项篡改检出 + 3 项边界 |
| 5 零参数发现 | 15/15：含无 case.json、嵌套输入、opaque 文件名、自我污染防护、**屏蔽渲染器后仍产真预览** |
| 6 官方 manifest 层 | **53/53**：按官方真实四案形态（01-01…01-04）造材料，含文件对账与保留例外反例对照 |

单独跑第 6 步：`python3 selftest/manifest_test.py`

## 官方输入声明（本题只有 input_manifest.json）

实测 `playground task download` 确认：公开集**没有 case.json**，
只有四个案例的 `input_manifest.json`。脚本自动读取并用它做三件事：

| 字段 | 用途 |
|---|---|
| `case_id` | result.json 的案例号**以官方为准**（`case_id_source` 标明来源）|
| `files` | 官方声明文件清单**逐项对账**，漏处理显式报 `manifest_file_unprocessed` |
| `exception` | 提取**案例指定保留例外**（四案均为 T065），**优先于 terms.csv 授权** |

保留例外的核验判据是「标识在产物 SVG 里真的还在」，
不是「有没有发生冲突」。无 manifest 记 N/A，提不出标识记 `needs_review`，
**不假装读懂自然语言**。

## 已知限制

- 兜底光栅化不支持渐变/滤镜/裁剪路径/rotate 变换，遇到时如实登记
  `preview_fidelity_limited`（warning），不谎称完整渲染。
- 素材替换会合法改变节点数，此时内容保留改用"文字集合保留 + 变化逐项登记"口径。
- "是否达到顶刊美感"无法程序判定，`aesthetic_journal_style_verified` 标 **null**，
  不写 pass=true。
- 语义级科学正确性（标签含义是否恰当）不在本 Skill 判定范围，标 null。

## 复用到新案例

直接拿产出的 `style.json` + `assets_map.json` 作为下一轮输入即可，
两者都带 `reuse_instruction` 字段说明用法。新增图稿放进 series 目录，
零参数重跑，已确认规则自动沿用。