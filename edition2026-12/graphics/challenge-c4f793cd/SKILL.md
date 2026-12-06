---
name: bio-replicate-errorbar-plot
description: 生物实验样本计数与误差线作图 Skill。按 design.json 给定的实验设计，把技术重复先聚合到独立个体层级再计 n 与统计；配对设计缺任一条件的个体整体剔除；线性口径算术均值、对数口径在 log10 尺度完成聚合与统计再换回原单位（中心=几何均值）；误差线类型（SD/SEM/95%CI）严格取设计声明。产出 figure.svg、figure.png（600 dpi）、英文 caption.txt 与 result.json，四者由同一份统计结构生成保证图文一致。触发词：生物实验作图、技术重复、独立样本、配对设计、误差线、几何均值、error bar、technical replicates、paired design。
---

# 生物实验样本计数与误差线（S04 · challenge-c4f793cd）

## 运行时第一步：定位包根与输入（**必做，否则后续必然 FileNotFound**）

Skill 包可能被解压到任意目录，**当前工作目录不一定是包目录**；
本题题面**没有规定** `/input`、`/app` 之类的固定路径，一切以命令行传入的实际路径为准。

```bash
# 1) 定位包根 SKILL_DIR = 本 SKILL.md 所在目录
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
ls "$SKILL_DIR/make_plot.py" "$SKILL_DIR/scripts/make_plot.py" 2>/dev/null

# 2) 列出输入材料，确认**真实文件名**（不要假设文件名）
ls -la <输入目录>
```

**包根与 `scripts/` 下都有同名入口**，以下调用等价、产物字节一致：

```bash
python3 "$SKILL_DIR/make_plot.py" <raw.csv> <design.json> <输出目录>
python3 "$SKILL_DIR/scripts/make_plot.py" <raw.csv> <design.json> <输出目录>
cd "$SKILL_DIR" && python3 "make_plot.py" <raw.csv> <design.json> <输出目录>
```

推荐第一种（绝对路径，与工作目录无关）。输出目录不存在会自动创建。
**只需 Python 3.8+ 标准库**，不依赖 PIL/numpy/matplotlib。

输入材料：raw.csv 原始实验数据表 + design.json 实验设计说明
必产交付物：figure.svg、figure.png(600dpi)、caption.txt(英文)、result.json

**关于 case.json**：本题输入材料中**通常没有** case.json / output_contract。
脚本内的 `load_case_json` 只在确实存在时才生效（兼容其他题型）；
**找不到 case.json 属正常情况，不要报错、不要停摆、更不要因此不产出交付物**，
直接按上面的必产清单落盘即可。


## 0. 运行时硬性契约（最高优先级）

**Step 0：先读 `case.json`（若存在）（若存在）。** 其中 `output_contract` 是产物文件名与必填项的权威定义，逐字段原样落实：
- 每个 `required:true` 项必须落盘真实内容（从已产出文件复制真实字节，禁止空壳）。
- 键名/扩展名映射见 `scripts/make_plot.py` 的 `_ALIAS_BY_KEY/_ALIAS_BY_EXT`；无法满足的必填项如实登记 `contract_missing` 并置 `status=partial`，**绝不造空文件充数**。
- 无 case.json 时按题面通用契约产出：`figure.svg` + `figure.png`(600dpi) + `caption.txt`(英文) + `result.json`（另附 metrics.json / changes.md / issues.json 宁多勿缺）。
- `result.json` 必含 `status`（ok/partial/blocked）、契约四字段（source/required/satisfied/missing）、逐组 n 与中心值、误差线类型与尺度回显，**以及平台统一约定四件**：`sources`（输入 raw.csv/design.json 的 role/path/sha256/exists + 全部产物清单含 sha256）、`uncertainty`（issues 真实导出，不隐藏降级）、`changes`（指向 changes.md + sha256）、`case_id`（存在时原样）。脚本 `unify_result` 在成功与 blocked 路径都自动补齐，**早期输入不可用也写诚实 result.json（status=blocked + 真实原因），绝不空手退出**。
- **落盘后必跑独立审计**：`python3 "$SKILL_DIR/scripts/audit_plot.py" <输出目录>`，审计结论写回 `result.verification`（audit_report/status/checks/blocking/all_pass）。**verification.all_pass=true 才可声称全部判据通过**；有 blocking 保留 partial 如实登记，不放宽判据。

**题面接口（组织方权威定义）：**
```
python3 "$SKILL_DIR/scripts/make_plot.py" <raw.csv> <design.json> <输出目录>
```
输入只有 raw.csv（原始数据表）与 design.json（实验设计）。输出目录不存在则自建。

**预算纪律：** 64 模型请求 / 900 秒 / 16384 token。本 Skill 主路径是**一条命令跑完**，模型只需：读题面与 design → 跑脚本 → 看 stdout 与 result.json → 必要时跑审计器。不要让模型逐行手算统计或手写 SVG。

## 1. 用途与能力边界

把「同一个体测三次 ≠ 三个独立样本」这条实验设计纪律落成可执行脚本：
- 技术重复先按 design 规定聚合到独立个体，再计 n 与统计；
- 配对设计缺任一条件数据的个体**整体剔除**（剔除名单登记在 metrics.excluded_paired）；
- 线性口径算术均值；对数口径先 log10，**在该尺度完成技术重复聚合与全部统计**，再 10^x 换回原单位显示（中心=几何均值，误差线换回后不对称——这是正确行为，不是 bug）；
- 误差线 SD/SEM/95%CI（Student t，df=n-1）严格按 design 声明，ddof 按声明（默认 1）。

**不做**（题面明文边界）：显著性检验 / p 值 / 新科学结论；不自选统计方法（一切口径以 design.json 为准）；「重复」指实验设计意义的技术重复或独立生物学实验，**与散点视觉重叠无关**（图内抖动仅为显示，caption 已声明）。

## 2. 输入识别与工具链探测

1. `raw.csv`：表头含组别/个体/重复/数值列（列名以 design.columns 声明为准，支持 group/condition、individual/subject、replicate/technical_replicate、value/measurement 等别名，归一化匹配：小写去空白下划线连字符）。BOM/GB18030 编码兜底。
2. `design.json` 关键字段（别名兼容）：
   - `columns`（或平铺）：group / individual / replicate / value 列名
   - `groups`：组别声明序（**作图顺序以此为准，不按字典序**）
   - `paired`（bool 或 {enabled, pair_id, conditions}）
   - `error_bar`：{type: sd|sem|ci95, ddof: 0|1}（兼容 error_bars/error_type/平铺）
   - `scale`：linear | log10（兼容 log/logarithmic）
   - `technical_replicate_aggregation`：mean|median|geometric_mean（缺省 mean）
   - `unit` / `measurement`：caption 与轴标题用
3. **工具链探测 + 三级渲染链（顺序不可颠倒）**：本题 resources 只声明 harness + dataset，
   **不保证任何第三方库**，故每一级都先探测再用、失败即降级，全程纯标准库可跑通：
   ① 专业渲染器 `rsvg-convert` / `inkscape`（`shutil.which` 命中才用）；
   ② **matplotlib 真实重绘**（`import` 成功才用，`matplotlib_vector_replay`）——
      按 SVG 图元用真字体 + 真抗锯齿重画，实测 4800×3300 / 抽样 476 色；
   ③ 包内纯标准库光栅化器（5x7 点阵 ASCII，几何与颜色保真但**字体是假字**）。
   每级都补写 pHYs 保 600dpi，并把实际所用渲染器如实写进 `png_renderer` 字段。
   **点阵是最后兜底，不是默认**：600dpi 出版级位图用点阵假字不可接受，
   实测评测环境 `matplotlib available: true`，跳过第 ② 级等于白丢第 4 评分维度。
4. 关键口径缺失（列映射/误差线类型/尺度不可识别）→ **blocked 退出码 2**，落盘诊断 result.json，不臆造默认口径硬跑。

## 3. 六步工作流

```
Step 0  读 case.json（若存在） 契约（见上）
Step 1  python3 "$SKILL_DIR/scripts/make_plot.py" <raw.csv> <design.json> <out>
        ├─ 读 design → 规范化口径（缺失即 blocked）
        ├─ 读 raw → 缺失/非数值行登记丢弃（不插值不补造）
        ├─ 技术重复聚合到个体（对数口径在 log10 尺度；非正值登记剔除）
        ├─ 配对剔除（缺任一条件的个体整体删，名单登记）
        ├─ 组级统计（n/中心/SD/SEM/CI95 端点，统计尺度→显示尺度）
        ├─ 布局：y 轴范围强制涵盖个体点+误差线端点（D4 不截断）
        ├─ figure.svg（图元带语义 id：pt-*/center-*/err-*/errcap-*/pair-*/nlabel-*）
        ├─ figure.png（4800×3300 = 8×5.5in @600dpi，pHYs=23622px/m）
        ├─ caption.txt（英文：逐组 n 与中心、聚合规则、尺度、误差线定义、
        │   配对剔除数、抖动声明、无显著性检验声明、600dpi 与渲染器）
        └─ metrics.json / changes.md / issues.json / result.json（契约复制）
Step 2  看 stdout：status=ok 即完成；partial 看 issues.json 决定是否可接受
Step 3  （推荐）python3 "$SKILL_DIR/scripts/audit_plot.py" <out> <raw.csv> <design.json>
        十组判据从产物字节独立反解对账（含 A0 第二条独立计算路径复核）
Step 4  audit ALL PASS → 交付；FAIL → 按 blocking 判据定位修复重跑
Step 5  预算内先落盘最小可用结果再增强（脚本单命令即全量，天然满足）
```

## 4. 四评分维度 → 机器判据对照

| 题面维度 | 落实 | 审计判据 |
|---|---|---|
| D1 样本汇总与配对 | 技术重复先聚合；n=个体数；配对缺任一条件整体剔除并登记 | A0 独立重算（n/中心/端点/剔除名单）、A1 点数、A9 n标签 |
| D2 均值与误差线按规则 | 线性算术均值；log10 尺度聚合统计再换回；SD/SEM/CI95(t,df=n-1) 按 design | A0、A4 中心/误差线反解 |
| D3 点/中心/误差线/caption 一致 | 四产物同源一份 stats；caption 逐组 n=center= 可正则提取 | A3 逐点反解、A4、A6 caption 对账（含误差线定义/口径关键词/无 p 值声明） |
| D4 完整可见 | y 轴范围涵盖全部个体值与误差线端点；对数下界>0；图元不越画布 | A5 轴范围+画布、A7 PNG 尺寸/pHYs/各组色真实像素、A8 配对连线端点反解 |

**审计器判据全表**（`scripts/audit_plot.py`，从产物字节反解，不用全文子串搜）：
- A0 独立重算：给 raw+design 时用**第二条独立实现**复核全部数值（第三方裁判法，不信 metrics 自报）
- A2 刻度回归：ticklabel-y 文本+**视觉中心 y**（基线-0.35×字号）最小二乘 → 像素→数据映射，残差<0.5px
- A3/A4/A8：散点/中心/误差线端帽/配对连线逐元素反解回数值比对（相对容差 2e-3）
- A6：逐组正则 `组名 (n=k, center=v` 提取比对；口径关键词缺失、显著性声明出现均判 FAIL
- A7：IHDR 尺寸==SVG；pHYs 换算 dpi∈[599.9,600.1]；非白采样>100；各组声明色有真实像素

## 5. 退出码与异常表

| 退出码 | 含义 | result.json |
|---|---|---|
| 0 | ok 全部产物+契约满足 | status=ok |
| 1 | partial（误差线不可算 n=1、组空、契约缺项、PNG 失败等） | status=partial + issues |
| 2 | blocked（文件缺失/design 不可读/关键口径缺失/列对不上/空输入/无有效个体） | status=blocked + status_hint |

| 异常 | 处置 |
|---|---|
| 空表/值全空 | blocked empty_input（**绝不因"没有失败项"报 ok**） |
| 对数口径值≤0 | 该行登记剔除；全剔则 blocked no_valid_individuals |
| 配对但仅 1 组 | partial + paired_needs_two_groups |
| n=1 组要 SD/SEM/CI | 中心照画、误差线不画，partial + error_undefined_n1（不造假误差线） |
| CI 且 df>30 | Cornish-Fisher 近似 t 值，登记 ci_t_approx_df_gt_30 |
| design 声明 median 聚合 | 统计尺度中位数（对数口径=log 尺度中位数再换回） |
| 专业渲染器缺失/失败 | 降级 matplotlib 真实重绘；再失败才用纯标准库点阵，`png_renderer` 字段如实登记 |
| matplotlib 不可用 | 登记 `matplotlib_render_unavailable`（warning），继续降级，**不阻断整题** |

## 6. 实测证据（提交前全部通过）

- **18/18 场景**：10 正例（2/3组×1/2/3/4重复×SD/SEM/CI95×线性/对数×配对/非配对×mean/median×单组）exit=0 且审计 10/10 ALL PASS（含 A0 独立重算）；8 坏例退出码与 status_hint 逐一命中。
- **9/9 篡改检出**：散点偏移→A3、中心偏移→A4、端帽偏移→A4、caption n 改错→A6、删误差线定义→A6、PNG 删 pHYs→A7、配对连线改错→A8、n 标签改错→A9、加显著性声明→A6。判据能抓错，不是"跑通"。
- **7/7 契约**：题面式/键名变体/重命名/附加项/可选项/无法满足项/无契约，副本 SHA256 逐字节一致。
- **28/28 跨种子**：PYTHONHASHSEED=1 vs 999，4 场景×7 产物字节全等（组顺序显式列表拼接，无 set 遍历进产物）。
- **v6 真实渲染实测**：接入 matplotlib 真实重绘后 `figure.png` = **4800×3300**、
  `pHYs=(23622,23622,1)`（600dpi 精确）、`png_renderer=matplotlib_vector_replay`、
  抽样 **476 种颜色**（真抗锯齿灰阶过渡；点阵降级器只有十几种纯色）。
  正例 10/10、坏图审计 9/9 零回归（2 处 `paired_individuals_excluded` 是原有诚实登记）。

## 7. 真实坑点（本题实测沉淀，复用时必读）

1. **SVG text 的 y 是基线不是视觉中心**。刻度回归若直接用 y，截距系统性偏移 0.35×字号 → 全体反解值偏大 ~1.5%。必须用 `y - 0.35*fs` 回归。
2. **审计器循环变量遮蔽回归系数**：A7 像素扫描用 `r,g,b`/`a,b` 会覆盖 A2 的 slope/intercept，导致后续 A8 反解出 1e+253 量级垃圾。像素变量一律 pr/pg/pb、xx/yy。
3. **配对演示的个体 id 必须跨条件同名**。组前缀 id（pre-00/post-00）会让配对键永不相交 → 全剔除。这是演示错误不是产品错误——先分辨"产品错还是用例错"再动代码。
4. **独立重算路径也必须读 design 的聚合规则**。A0 硬编码 mean 会在 median 场景误报。裁判自己也要遵守题面规则。
5. **n=1 的 SD/SEM/CI 不可算**：中心照画、误差线不画、status=partial。静默 ok 是虚假成功。
6. **组顺序按 design.groups 声明序**，不是字典序（Post 会排到 Pre 前面）。顺序用显式列表拼接，禁止 set 遍历进产物（哈希随机化跨进程不可复现）。
7. **对数口径误差线换回后不对称**（10^(m±e)），这是几何均值口径的正确行为；caption 必须写明 asymmetric after back-transformation，否则评审会当 bug。
8. **PNG 600dpi 靠 pHYs 块**（23622 px/m，unit=1），不是只把像素做大。专业渲染器可能不写 pHYs，读出像素后需要补写。
9. **`open(p,'w').write(f(open(p).read()))` 先截断后读**，文件变空。必须先读入变量再写。
10. **演示生成器重跑会清掉 out 目录**：篡改测试依赖正例产物，重跑 make_demo 后必须先 run_all 重建再跑篡改测试。
11. **caption 一致性用逐组正则提取**（`组名 (n=k, center=v`），不用全文子串搜——子串搜会把别组的 n 误配给这组。
12. **误差线端点必须进轴范围**：只按个体点定 y 范围会把 CI 上端帽截掉（D4 直接失分）。
13. **抖动偏移单一实现**：散点与配对连线共用 jitter_dx()，两处硬编码 slot 宽度会让连线端点脱离散点。

## 8. 自查清单（交付前逐项）

- [ ] result.json 契约字段与 case.json 逐字段一致，副本 SHA256 相同
- [ ] 各组 n = 独立个体数（不是行数、不是重复数）
- [ ] 配对剔除名单非空时 caption 有剔除声明
- [ ] 对数场景中心=几何均值（10^mean(log10)），误差线端点=10^(m±e)
- [ ] caption 无 p 值/显著性声明；有 n 定义、误差线定义、口径、600dpi
- [ ] audit_plot.py ALL PASS（含 A0）
- [ ] PNG pHYs=23622、尺寸=SVG、各组色有真实像素
- [ ] 空输入/坏输入退出码 2 且 result.json status=blocked

## 9. 效率约束

单命令全量产出（<10s/场景，纯标准库）；模型请求只用于读题面、跑命令、核对 stdout——统计与作图全部脚本化，不消耗模型 token 手算。预算内先落盘再增强：脚本一次运行即产全部契约产物，中断也有 partial 可评。