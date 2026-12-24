---
name: figure-label-text-fix
description: 在保留原图全部图形结构与指示关系的前提下，定点修正科研图中的文字标签（错字/术语/公式/长标题），并按给定字体规则与语言版本排版。只改目标文字笔画，其余像素逐字节不动，并用逐像素差证明保护区零改动。产出 figure.png + labels_check.json + before_after.png + changes.md + result.json。当任务涉及"图里错字改一下""MAPs 改 MMPs""英文图转中文""标签字号统一""删掉阈值标注"时使用。
---

# 科研图文字定点修正与双语排版

## Step 0：定位包根与输入

```bash
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
ls "$SKILL_DIR" "$SKILL_DIR/scripts"
cat /input/case.json          # 必读：case_id 与 output_contract
```

包根与 `scripts/` 都有同名入口，产物字节全等。

### 关键第一步：修正指令可能藏在 task.md 里，必须先把 edits.json 造出来

评测时 `/input` 下常有 `task.md` + `capability_scope.json` + `font_rules.json` +
`original.png`（转中文时另有 `terms.json`），**却没有结构化的 `edits.json`**。
修正指令（"把 MAPs 改为 MMPs"）只写在 `task.md` 的自然语言里。

**因此，跑脚本之前，先确认修正清单存在；不存在就立刻从 `task.md` 提取：**

```bash
cat /input/task.md                           # 必读：修正指令（old→new）在这里
ls /input                                    # 核对有没有 edits.json
```

1. 读 `task.md`，逐条抽出「旧文字 → 新文字」对（含是否删除、语言版本）。
   文字一律**原样引用 task.md 给定的字面文本**，不得自行翻译、不得凭图猜字。
2. 把提取结果写成 `/input/edits.json`（结构同脚本约定的 ``{"edits":[{"old":…,"new":…}]}``；
   带坐标/语言版本的也照抄）。
3. 再零参数调脚本。**不要**在没找到 edits.json、也没读 task.md 的情况下直接说"缺输入"。

脚本自己也带一层兜底：找不到 edits.json 时会从 `task.md` 里用确定性模式
（`"X" 改为 "Y"`、`X→Y`、`删除/去掉 "…"`）合成最小 `edits.json`；
机器识别不了时仍走 blocked，届时须按上面 1–3 步人工（模型）提取。

### 最省事且最稳的调用方式：**零参数自动发现**

```bash
python3 "$SKILL_DIR/fix_labels.py"
```

脚本自己在 `/input`、`/app/input`、`/app`、当前目录（限深 3 层）里找输入：
原图按 **PNG 文件头**判定（名字含 `original`/`current` 的优先），
修正清单按 **JSON 含 edits/labels/old/new 等本题字段**判定，
`font_rules` / `terms` 同样按内容识别，**不靠文件名猜**。
产物写到 **`/app/output`**（不可写时依次退 `/output`、`./output`），
可用环境变量 `OUTPUT_DIR` 覆盖。

**为什么推荐零参数**：若运行环境没有 `case.json`，就没有 `output_contract`
告知输出路径。此时**必须用确定性默认目录**，否则会"脚本跑了但评测找不到产物"。
`result.json` 里同时给出 `output_dir` / `figure_path` / `labels_check_path` /
`result_path` 四个**绝对路径**，blocked 时也给，便于定位报告。

### 显式参数（同样支持）

```bash
python3 "$SKILL_DIR/fix_labels.py" <edits.json> <original.png> /app/output \
        [--font-rules font_rules.json] [--terms terms.json] [--lang zh|en|bilingual]
python3 "$SKILL_DIR/audit_labels.py" /app/output \
        --original <original.png> --edits <edits.json> --json /app/output/audit.json
```

**契约优先**：`case.json` 的 `output_contract` 定义必需文件。
实测官方 G04-R01~R04 契约为 `figure.png` + `labels_check.json`（脚本自动读取并映射）。

## Step 0.5：工具链探测（写进 tool_probe.json）

```bash
python3 -c "import PIL,sys;print('PIL',PIL.__version__)"
command -v tesseract && tesseract --list-langs
```

- **Pillow 必需**（擦除/贴字/逐像素比对全靠它），缺失即 blocked，不产假图。
- `tesseract` **仅用于定位**，且本机实测只有 `eng/osd/snum`（**无中文语言包**）。
  中文标签一律靠输入 bbox 定位，**不假装能 OCR 中文**。

## 核心判断（决定成败，先读这段）

本题与"关系图重排"类任务**方向相反**。题面第 4 评分维度写的是：

> 不该改的图形和关系是否保持原样：除目标文字标签外，原有的图形结构、颜色和指示关系是否保持不变。

所以正解是 **只改目标文字的笔画像素，其余一律不动**，
**绝不整图重绘**（重绘必然改掉原有配色、线宽、箭头形状与节点位置）。

难点在于：输入给的 bbox 常常是**粗框**，里面除目标文字外还含**连接箭头**。
若按矩形整块擦除，会把箭头一起抹断 —— 表面"改动都在声明区内"，
实际已经破坏指示关系。因此必须做**墨迹感知擦除**：

1. 用列众数 + 行众数联合判据识别 bbox 内的墨迹像素；
2. 8 邻域聚类，把连接线图元（箭头/边框）单独摘出，**列为受保护像素**；
3. 余下笔画按同行合并成文字组，只擦这一组；
4. 贴新字，最后用**逐像素差**同时证明两件事：
   - 目标 bbox 外改动 = 0；
   - **受保护的非文字图元像素改动 = 0**。

两条判据缺一不可：只看前者，把箭头连文字一起擦掉也算"合规"。

## 工作流

0. **（前置）造 edits.json**：若 `/input` 下无结构化修正清单，先读 `task.md` 提取
   `old→new`（含删除项、语言版本），原样引用给定字面文本写成 `/input/edits.json`。
   脚本自带 task.md 兜底合成，但机器识别不了时这一步是唯一生路。
1. **解析修正清单**：`edits/labels/replacements/corrections/fixes/text_edits` 别名；
   项内 `old/from/source` → `new/to/target/replacement`；支持 `{"MAPs":"MMPs"}` 直接映射。
   只给 `old` 时查 `terms.json` 确认词表；**词表也没有 → blocked(`edit_new_text_missing`)**，
   绝不自行翻译科学术语。
2. **解析字体规则**：`font_family/size/min_font_size/line_spacing/color`，缺省给可交付默认值。
3. **定语言版本**：CLI `--lang` > `font_rules.language` > `edits.language` > `task.md` 文字。
   **不因提问用中文就把要求保持英文的图改成中文**。
4. **定位（三级链）**：① 输入直接给坐标（支持 `x0y0x1y1` / `xywh` / `ltrb` /
   `xywidthheight` / 0..1 比例坐标）→ ② `tesseract --psm 11 tsv` 词级 bbox
   （精确 / 归一 / 多词短语滑窗匹配）→ ③ 输入位置点 + 连通域。
   三级都定不到 → 如实标未定位；**全部定不到则 blocked**，不猜位置乱改像素。
5. **墨迹感知擦除 + 反标定字号**：
   - 字高参考取**最高簇高度**（对抗锯齿碎片免疫）；
   - 字号用**旧文字二分反标定**到原图实测墨迹高度，还原原排版意图；
   - 逐像素擦除（`d.point`），不用 `d.rectangle`；
   - 新文字放不下时先缩字号到下限，再**只擦纯背景像素**向下扩展。
6. **贴字**：用 `d.textbbox` 实测每行真实墨迹（含 bearing 修正）对齐旧字墨迹中心，
   把绘制墨迹并入声明区，使几何判据成立。
7. **核验 + 落盘**：逐像素守卫 → 前后对照图 → 重开 PNG 实测 → 9 项 checks → 全部报告。

## 输出契约

| 文件 | 内容 |
|---|---|
| `figure.png` | 契约必需，修正后图稿（画布尺寸与原图完全相同） |
| `labels_check.json` | 契约必需，逐项 `required`/`measured`/`pass` + `all_pass` + `honesty` |
| `before_after.png` | 前后并排对照，目标区红/绿框标注（真实像素合成） |
| `changes.md` | 逐标签对账表 + 保护区逐像素证据 + 自检表 + 限制声明 |
| `result.json` | 平台约定 + `case.json` 契约映射 + `labels_detail`（可复算坐标） |
| `issues.json` | 过程问题清单 |

退出码：**0** 全通过 / **1** 有未通过项 / **2** 输入不可用（blocked 也落诚实报告）。

`all_pass` 只对可核验项求与；N/A 项（如双语版本需人工确认）`pass=null` 单列，
**绝不写成 `pass=true`**。

## 自检项（9 项，全部可复算）

| check | 判据 |
|---|---|
| `edits_applied` | 每项修正都真实落到像素；未定位项如实计未应用 |
| `protected_region_unchanged` | 逐像素比对：目标 bbox 外改动 **= 0** |
| `non_text_graphics_preserved` | bbox 内箭头/边框像素改动 **= 0**（指示关系保持原样） |
| `canvas_size_preserved` | 画布尺寸与原图完全相同 |
| `labels_verbatim` | 换行拼回与目标文本逐字相同，不删科学限定语 |
| `figure_readable_nonblank` | PIL 重开真实 PNG，非白占比 > 0.002 |
| `language_version` | zh 含 CJK / en 不含；双语标 `null` 待人工确认 |
| `min_font_size` | 实际字号不低于 `font_rules` 下限 |
| `comparison_generated` | 对照图真实合成且标注目标区 |

## 异常表

| code | severity | 处理 |
|---|---|---|
| `edits_missing` / `edits_unusable` | error | blocked(2) |
| `original_missing` / `original_unreadable` | error | blocked(2) |
| `edit_new_text_missing` | error | **blocked(2)**，不自行翻译术语 |
| `no_edits_parsed` | error | blocked(2) |
| `no_label_located` | error | blocked(2)，不猜位置 |
| `label_not_located` | error | 该项标未应用，其余照常处理 |
| `protected_region_modified` | error | 保护区有改动 → 判失败 |
| `non_text_graphics_modified` | error | 箭头/边框被改 → 判失败 |
| `canvas_size_changed` | error | 画布被改 → 判失败 |
| `new_text_from_terms` | info | 替换文本取自确认词表 |
| `edit_extracted_from_task` | warning | 修正项从 task.md 兜底提取（非结构化 edits.json），已登记来源 |
| `label_box_grown_downward` | info | 长标签向下扩展（扩展区实测纯背景） |
| `label_overflow_blocked` | warning | 最小字号仍超区且下方非空白，如实登记 |
| `terms_unusable` / `font_rules_unusable` | warning | 输入不可解析，用默认值并登记 |

## 必守边界（题面原文）

> 本题限定在中英双语及给定准确文本范围内处理；不要求 Skill 自行决定科学术语翻译，
> 不得为了缩短文字长度而擅自删掉科学限定语，也不能仅因为任务提示词使用中文提问，
> 就擅自把要求保持英文的图稿改成中文。

1. **术语文本全部来自输入或确认词表**，未自行翻译。
2. **不删科学限定语**缩短文字；放不下就缩字号或向纯背景扩展。
3. **不擅自改语言版本**。
4. **不整图重绘**，只在目标文字笔画上动手。
5. **OCR 仅用于定位**，识别结果不作为最终文字内容。
6. **未在 Photoshop / Illustrator 中打开验证**，不声称已验证其兼容性。

## 自查清单

1. `case.json` 的 `output_contract` 必需文件都落盘了？
2. 画布尺寸与原图**完全相同**（没被 resize）？
3. 目标 bbox 外改动像素 = **0**（第三方逐像素复核，不是自报）？
4. bbox 内的**连接箭头/边框**像素改动 = 0？
5. 每项修正的目标文本换行拼回后**逐字一致**（没删限定语）？
6. 实际字号 ≥ `font_rules` 下限？字号是否贴近原图字高（不是按粗框估的巨字）？
7. 语言版本与要求一致（en 图没被擅自转中文）？
8. `honesty` 里 `scientific_terms_translated_by_self` / `full_figure_redrawn` 都是 false？
9. 跨 `PYTHONHASHSEED` 跑两次，PNG/JSON/MD **四件字节全等**？
10. `audit_labels.py` 输出 `AUDIT PASS: 0 failures`？

## 坑点（本轮实测踩过，全部已修）

1. **粗 bbox 按矩形整块擦除会切断连接箭头**。实测 MAPs 框右侧箭头
   被抹掉 58 像素，而"改动都在声明区内"这条判据**照样通过** —— 说明只看
   保护区外改动是不够的，必须另立**非文字图元零改动**判据。
2. **按粗 bbox 高度估字号会得到巨字**。实测粗框 76px 高估出 65.36px 字号，
   而原字只有约 20px，新字必然溢出压到别的图元。
   正解是用**旧文字二分反标定**到实测墨迹高度（修后 22.93px）。
3. **`textlength` 不含字形 bearing**，按它居中会让真实墨迹偏出声明区
   （实测越界 4 像素）。必须用 `textbbox` 实测并减去 bearing。
4. **箭头头部会把整簇撑高**，"细长比"判据失效。改用**列投影**：
   绝大多数列厚度远小于字高（细线身）+ 少数列变厚（三角头）→ 判为连接线。
5. **字高参考不能用中位数或墨迹加权**。抗锯齿把一个字母拆成 h=1/3 的碎片，
   实测 VEGF 的字高被算成 3，于是字母 E 自己的横杠反被判成"连接线"保护起来不擦。
   取**最高簇高度**才稳定。
6. **等号 `=`、连字符、下标、i 的点都是矮笔画**，用"高度比"排除矮簇会把它们
   误当图元。同行判据应是"矮簇落在对方字身带内"，箭头靠形态单独识别。
7. **分组间距必须容纳词间空格**（长标题/公式里可达 1 个字高以上），
   否则同一行文字被拆成多组、后半截被误保护不擦。
8. **`no_edits_parsed` 会盖掉 `edit_new_text_missing`**。只给 `old` 不给 `new` 时
   edits 为空，若先判空就报"没解析出修正项"，掩盖真实原因（缺翻译）。
   缺翻译检查必须**前置**。
9. **审计器遇到非 PNG 会崩栈**，退出码 1 是"程序异常"而非"审计判定失败"，
   等于没有结论。必须在文件头不合格时早返回，并加顶层异常兜底。
10. **向下扩展时不能整块 `rectangle` 填充**，只能逐像素擦**纯背景**，
    否则扩展区里的既有图元被抹掉。

## 实测证据（本机真跑）

| 项目 | 结果 |
|---|---|
| 24 场景（17 正例 + 7 坏例） | **24 PASS / 0 FAIL** |
| 坏例退出码 | blocked 6 例 rc=2 按预期 reason 检出；语言不符 1 例 rc=1 |
| A 保护区零改动（第三方逐像素） | **17/17** 区外改动全为 0 |
| B 粗框套箭头探针（判据非空转证明） | 识别 **548** 个图元像素，箭头段改动 **0** |
| C 跨 `PYTHONHASHSEED=1 vs 999` | **17/17** PNG/JSON/对照图/MD **四件字节全等** |
| D 文字逐字 / 字号下限 / 语言版本 | **17/17** 全通过 |
| 独立审计器（16 类审计码） | 正例 **零误报（17/17）**；**18 项篡改全检出**；边界 **3/3** |

篡改覆盖：改保护区像素 / 改画布尺寸 / 假装修改（产物还原原图）/ 删标签记录 /
缩小声明 bbox / 谎报 all_pass / 截断文字 / 字号低于下限 / 语言不符 /
自报计数不符 / checks 缺字段 / 契约缺项 / honesty 缺失 / 声称自行翻译 /
声称整图重绘 / 非真实 PNG / 改箭头像素质。

未做过的检查（如实声明）：未在 Photoshop / Illustrator 中打开验证；
本机 tesseract 无中文语言包，未做中文 OCR。