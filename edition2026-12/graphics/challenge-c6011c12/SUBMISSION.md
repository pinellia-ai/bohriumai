# SUBMISSION — G01 系列图的素材与风格统一

## 好任务

**面向的任务**：一篇论文或一套研究汇报里，多张科研插图的同类对象画法不同、
配色不统一、字体不一致；新增或替换其中一张时又要重新调视觉细节。本 Skill
把"整套统一 + 新增图沿用已确认规则"变成一条可重复执行的确定性流程。

**适用对象与场景**
- 图稿是**可编辑 SVG**（本题官方 4 个 case 的 input_manifest 确认输入就是
  `series_a.svg` / `series_b.svg` / `sample_tube.svg` 这类 SVG）。
- 有明确的样式要求（调色板/字体/线宽）与素材对应关系（对象→素材→数量）。
- 需要**证明**原有科学内容没被改动，而不只是"看起来没变"。

**典型输入**：一组系列图 SVG + 单对象素材 SVG + style.json + assets_map.json
（+ 可选 terms.csv 授权文本替换、case.json 定义 output_contract）。

**期望产出**：统一后的可编辑 SVG、真实 PNG 预览、可复用的 style.json 与
assets_map.json、符合契约的 result.json。

**明确不处理**
- 从零创造科学内容（题面明确不要求）。
- 位图图稿的像素级重绘。
- 把"顶刊风格/去 AI 味"当唯一目标（题面明确不作为唯一评判标准）。
- 语义级科学正确性判断（标签含义是否恰当）——标 null，不假装能判。

**为什么值得做**：系列图不一致是科研配图的高频返工点，而返工时最怕的是
"改样式顺手改坏了数据标签"。本 Skill 的价值不只是统一，更是**给出可核验的
未篡改证据**，让统一这件事可以被审计而不是被信任。

## 好作品

### 核心设计判断

**用确定性 SVG 属性改写，不让生图模型重画图稿。**

题面 Constraint 要求 `preserve the original scientific content, layout
orientation and node counts of each figure`。生图重画必然改变节点数与文字像素，
无法证明科学内容未篡改。SVG 是文本，只改样式属性即可逐节点证明结构与内容
原样保留——这是本题唯一能给出硬证据的路径。

### 文件分工

| 文件 | 行数 | 职责 |
|---|---|---|
| `SKILL.md` | — | 入口：Step 0 读契约 → Step 0.5 零参数跑 → 分类 → 规则 → 改写 → 四道核验 → 渲染 → 审计 |
| `unify_series.py` | 2097 | 主脚本，全流程确定性执行 |
| `audit_series.py` | 467 | 产物级独立审计器，19 类检出码 E0–E18 |
| `selftest/`（6 脚本） | 1236 | 五步自测，自包含自造材料 |

包根与 `scripts/` 各放一份脚本，两种挂载路径都能直接调用。

### 主要步骤与判断规则

1. **Step 0 读 output_contract**（最高优先）。有 case.json 按契约落盘；
   **无 case.json 用内置默认契约**——本题公开集就是没有 case.json 的情形，
   绝不因为读不到契约就不落产物。
2. **零参数自动发现**：在 `/input`、`/app/input`、`/app`、`.` 下按**真实内容**
   分类（含 viewBox 且 ≥2 text 或 ≥6 图元 → 系列图；图元少 → 素材），
   输出目录确定性定位 `/app/output` > `/output` > `./output`。
3. **结构指纹**：counts + texts + geometry + orientation + texts_sha256。
   **样式属性故意不进指纹**——它们正是本轮要统一的。
4. **只改样式**：fill/stroke/font-family/font-size/stroke-width，覆盖属性形式、
   内联 style、`<style>` CSS 三种写法；不动 x/y/d/points/transform/viewBox。
5. **素材精确匹配**：按 id/class/aria-label/data-object 匹配，不模糊猜；
   替换后保留 translate/scale 维持版面；数量逐项对账。
6. **四道核验**对应四个评分维度，未确认项标 null 而非 pass=true。
7. **独立审计**：重锚被审目录真实文件，不信 result.json 记的路径。

### 三个关键工程决策

**① 复用幂等是"可复用"的硬证据。** 已在目标调色板里的颜色必须**恒等映射**，
否则第二轮复用配置时会把目标色又映射到另一目标色。审计器 E16 会**真实复跑
一轮**验证第二轮改动数为 0。

**② 三级渲染链路，第三级是本题的命门。**
`Python 引擎(cairosvg/svglib) → CLI(rsvg-convert/inkscape/resvg/magick) →
零依赖几何光栅化(只依赖 Pillow)`。

本题 public-manifest 的 `resources` **只声明 4 个 data，没有声明任何渲染工具**。
若只探测不兜底，评测环境很可能永远产不出 PNG 预览，第 4 维度直接失分。
第三级解析 SVG 的真实坐标、真实颜色、真实文字用 PIL 绘制，支持
rect/circle/ellipse/line/polyline/polygon、path 的 M/L/H/V/C/Q/Z（含相对指令）、
text/tspan，继承样式 + 内联 style + CSS + translate/scale/matrix 全部生效。
**它不是占位图**，如实标注 `fidelity: geometry+text (no gradient/filter/clip)`。
三级全不可用时落 render_report.json + 可执行补救命令 + 退出码 3，不画占位图。

**③ blocked 也落产物。** 输入不可用时仍落 result.json，契约字段存在（可为空
列表），可复用配置指向合法空占位文件，下游能读结构。部分成功（rc=1）同样
落齐全产物 + issues 明细，不因中断而丢分。

### 如何调用与复用

```bash
python3 /skills/weekly-skill/unify_series.py          # 零参数
python3 /skills/weekly-skill/audit_series.py /app/output
```

复用到新案例：直接拿产出的 `style.json` + `assets_map.json` 作下一轮输入
（两者都带 `reuse_instruction`），新增图稿放进 series 目录重跑即可。

## 好效果

以下**全部是实际跑过的验证**，不含未做过的检查，不含编造的基准分数。
公开集只提供了 `input_manifest.json`（4 个 case，无真实 SVG、无 case.json），
因此验证材料为**自备样例**，按官方 manifest 的文件形态手写构造。

### 六步自测（`python3 selftest/run_all.py`，实测 ALL PASS）

| 步骤 | 结果 |
|---|---|
| 1 造材料 | 14 场景：8 正例 + 6 坏例 |
| 2 全场景回归 | **14/14 PASS**（含本轮新增对账三件套断言） |
| 3 不变量 | **5 项 ALL PASS** |
| 4 审计器实测 | **34/34 PASS** |
| 5 零参数发现 | **15/15 PASS** |
| 6 官方 manifest 层 | **53/53 PASS** |

### 本轮增补（v3）：对账三件套 + uncertainties 下沉到 unify_series.py 自动落实

上轮反馈"Solid — refine for a more complete and rigorous solution"，result.json
缺评审对账抓手。本轮把三件套下沉为脚本自动行为，并用回归断言钉住（非 blocked
状态下缺任一项即 FAIL）：

- **artifacts**：文件名 → 产物绝对路径映射（figures/、previews/、style.json、
  assets_map.json、report.md、series_check.json），逐个 isfile 自查，缺的不进映射。
- **sources**：产物 sha256 哈希表（**排除 result.json 自身**）+ 输入
  style/assets_map 的 sha256，防残留哈希自回收污染。
- **evidence**：同源统计摘要（figures_delivered/previews_delivered/
  renderer_used/checks 计数/style_unified/content_preserved/retention_tokens），
  数字全部来自本次真实运行。
- **uncertainties**：审美质量与语义正确性显式 `value=null`，不写 pass=true。

### 第 6 步：按官方真实公开集形态实测（本轮新增）

用 `playground task download` 拿到官方公开集后确认：本题**只发
`input_manifest.json`，没有 case.json**，四个案例的真实文件清单是

| 案例 | 声明文件 |
|---|---|
| 01-01 | series_a/b.svg + style.json |
| 01-02 | series_a/b/c.svg + style.json |
| 01-03 | + assets_map.json + sample_tube/incubator/plate_reader.svg |
| 01-04 | + terms.csv |

四案的 `exception` 字段**均为**
`"11-xx data.csv contains retained user-supplied T065 estimates"`。
按这个真实形态造材料，实测 53 项：

- **A 正例（28 项）**：四案各自的 manifest 被读到、`case_id` 以官方为准
  （`case_id_source=input_manifest.json`）、声明文件全部纳入处理、
  保留标识 T065 被正确提取。
- **B 坏例（5 项）**：声明文件磁盘缺失 → `manifest_file_missing`；
  声明的 SVG 未纳入处理 → `manifest_file_unprocessed`，
  且 `all_declared_processed` 确实翻 False（**判据非恒真**）。
- **C 保留例外核心反例对照（9 项）**：同一份 `terms.csv` 要求 `T065→TP-065`，
  **有 manifest 时跳过替换**（产物里 T065 原样在、TP-065 不出现），
  **无 manifest 时真的替换成 TP-065** —— 两侧裁定相反，证明保留层真在工作。
- **D 边界与诚实性（11 项）**：坏 manifest JSON 不崩且记不可用；
  `exception` 非空但提不出标识 → `needs_review=true` 且核验项记 **N/A 不写 pass**；
  **blocked 路径也带官方案例号与保留例外**，且不谎称已处理；跨种子字节一致。

**本轮实际修掉的 3 个真缺陷**（都是先跑失败再修）：

1. **完全没读官方 `input_manifest.json`**。它是本题唯一真实输入声明，
   `case_id` / 文件清单 / **案例指定保留例外**三样信息都在里面。
   题面第 3 维度明文要求"案例指定需要保留的部分"完整维持，
   不读它就无从知道 T065 属于保留例外。已新增读取 + 对账 + 保留优先三层。
2. **保留标识提取把描述语当标识**：`user-supplied` 因带连字符躲过停用词表，
   被当成须保留的样本标识。改为**必须含数字或内部大写字母**
   （T065 / TP-065 / IL-6 这类真标识），纯小写词一律不作标识。
3. **保留核验判据写反**：原写成 `not protected_terms` ——
   冲突被正确跳过反而判 FAIL。改为核验**保留标识在产物 SVG 里真的还存在**。

另修一处既有缺陷：显式 `--no-png` 时预览项原判 FAIL，
把"调用方主动跳过渲染"误报成"渲染链路坏了"，现记 **N/A** 并说明原因；
默认路径仍按真实产出严格判，**没有放宽任何判据**。

**回归 14 场景**：two_figures / three_figures / assets_reuse / terms_authorized /
palette_list / inline_style / custom_contract / map_shorthand 全部 rc=0 零误报；
style_empty→blocked、no_series→blocked、asset_missing / count_mismatch /
object_not_found / svg_broken→partial 且各自命中预期 issue code。

**不变量 5 项**
- A 科学内容保留：独立解析 **17 张图**，指纹前后比对。
- B 统一性**正反探针**：产物 `unified=True`，**原图 `unified=False`**
  ——证明判据不是恒真的空转。
- C 跨种子字节一致：`PYTHONHASHSEED=1` vs `999` 跑 **8 场景**，
  SVG 比原始字节、文本归一输出目录路径后比，全部一致。
- D 素材真实性：**6 个素材组**子元素 tag 序列与输入素材独立比对一致。
- E 复用幂等：拿产出的 style.json 再跑一轮，**改动数 = 0**。

**审计器 34 项**：8 个正例零误报 + **23 项篡改全部检出** + 3 项边界退出码。
篡改是真改产物字节/结构，不是改自报字段：
SVG 损坏/缺失、PNG 缺失/非 PNG/占位图/宽高比不符、契约字段缺失/空列表、
节点增加/删除、几何移动、科学文字篡改、数值篡改、朝向改变、viewBox 改变、
字体未统一、线宽未统一、颜色出调色板、可复用配置清空/损坏、
**自报撒谎**（result.json 写 pass 但产物已篡改）、素材伪造、素材无 transform。

**零参数发现 15 项**：平铺+case.json、**无 case.json**、嵌套 inputs/series/、
文件名无线索（img_a.svg/rules.json）、显式两参数、flags 前置、
**自身输出污染防护**、空输入 blocked、只有素材 blocked、自动发现映射并真实替换、
坏 style blocked、--no-png 不画占位图，以及下面三项渲染兜底实测。

### 渲染兜底专项实测（本题最关键的一项）

用 `builtins.__import__` 屏蔽 cairosvg/svglib/reportlab，并把 `PATH` 置为
不存在目录以屏蔽全部 CLI 渲染器，模拟"评测环境无任何渲染工具"：

```
G01 ok | figures=2 | unified=True | preserved=2/2 | png=2/2
checks: 13 PASS / 0 FAIL / 1 N/A -> all_pass=True
RENDER: 无外部 SVG 引擎，已用零依赖几何光栅化产出真实预览
```

审计器复核该产物：`AUDIT PASS | failures=0 warnings=0 verified=True`。

**证明预览是真渲染而非点阵假字/占位图**（硬判据，非主观描述）：

| 指标 | 实测值 | 说明 |
|---|---|---|
| 灰阶级数 | 153 / 236 | 点阵假字只有十几种纯色 |
| 中间灰阶像素数 | 149259 / 19902 | 真实字体抗锯齿的直接证据 |
| 暗笔画游程分布 | 1,2,3,4,5,6,7,8,10 px 连续变化 | 点阵假字是固定 5/6px 硬边 |
| 预览像素色 ∩ SVG 调色板 | `#1f77b4`, `#333333`, `#d62728` | 画的是**这张图的真实内容** |

这三项已固化为自测第 13–15 项，防止回归。

### 开发中实测发现并修掉的问题（改代码，不放宽判据）

1. **自我污染**：`discover_inputs` 把上一轮 `out/result.json` 当样式输入
   → 加 SKIP_DIRS + 排除自身产物文件名 + 排除 `schema:g01-*`。
2. **素材色永远出调色板**：只按系列图建颜色映射，素材内部用色没纳入
   → cmap 纳入 asset_usages。
3. **复用不幂等**：第二轮仍有 32 处改动，根因是目标色被再次映射
   → 已在调色板内的颜色恒等映射。
4. **坏 SVG 被静默丢弃**（本轮回归实测抓到）：显式 `--series DIR` 分支用绝对
   路径比对 discover 返回的相对路径，匹配失败后落到 `_looks_like_series()`，
   而它对解析失败返回 False → 坏图被当素材丢掉，场景报 ok。
   修法：路径两侧归一到 realpath + 解析失败时登记为系列图交下游显式报错。
5. **审计器"审了别的文件"**：早期直接信 result.json 记的绝对路径，篡改产物
   查不出来 → 全部重锚到被审目录的真实文件。

### 仍会失败 / 有限制的情况（如实列出）

- **兜底光栅化保真度有限**：不支持渐变、滤镜、裁剪路径、rotate/skew 变换。
  遇到时登记 `preview_fidelity_limited`（warning）并列出具体不支持项，
  不谎称完整渲染。有完整 SVG 引擎时优先用引擎。
- **素材替换会合法改变节点数**，此时内容保留改用"文字集合保留 + 变化逐项
  登记"口径，不再是逐节点全等。这是题面允许的替换带来的必然结果。
- **语义级科学正确性无法程序判定**：`aesthetic_journal_style_verified` 与
  语义继承类检查标 **null**，单列 N/A，绝不写成 pass=true。
- **未在真实评测材料上跑过**：公开集只有 manifest，没有真实 SVG 与 case.json。
  自备样例按官方 manifest 的文件形态构造，但与评测实际材料存在客观 gap。
- 输入 SVG 若使用本题未覆盖的高级特性（如 `<use>` 引用外部文件、嵌入位图），
  会登记 `unsupported_features` 而非静默忽略。