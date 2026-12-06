# figure-label-text-fix

在**保留原图全部图形结构与指示关系**的前提下，定点修正科研图中的文字标签。
只改目标文字笔画，其余像素逐字节不动，并用逐像素差证明保护区零改动。

## 何时触发

- 「图里 MAPs 写错了，改成 MMPs」「公式数值改一下」
- 「英文图转中文」「标签字号统一到 12px」「删掉阈值标注」
- 「改完字之后箭头别动」「其他部分不要变」

## 快速调用

```bash
python3 fix_labels.py edits.json original.png out/ \
        --font-rules font_rules.json --terms terms.json
python3 audit_labels.py out/ --original original.png --edits edits.json \
        --json out/audit.json
python3 selftest/selftest.py            # 四步实测，产物落包外
```

包根与 `scripts/` 同名入口，产物字节全等。可选 `--lang zh|en|bilingual` 覆盖语言版本。

## 输入

1. **`edits.json`**：修正清单。键名按别名识别
   （`edits/labels/replacements/corrections/fixes/text_edits`）；
   项内 `old/from/source` → `new/to/target/replacement`；支持 `{"MAPs":"MMPs"}` 映射形式。
   坐标支持 `x0y0x1y1` / `xywh` / `ltrb` / `xywidthheight` / 0..1 比例坐标 / `position` 中心点。
2. **`original.png`**：原图位图，**画布尺寸与全部非目标像素都会被保留**。
3. **`font_rules.json`**（可选）：`font_family/size/min_font_size/line_spacing/color/language`。
4. **`terms.json`**（可选）：确认词表。只给 `old` 时从这里取译文；
   **词表也没有就 blocked，绝不自行翻译科学术语**。
5. **`case.json`**（若存在）：`output_contract` 优先，脚本自动映射必需字段。

## 输出

| 文件 | 说明 |
|---|---|
| `figure.png` | 契约必需，修正后图稿（尺寸与原图完全相同） |
| `labels_check.json` | 契约必需，逐项 required/measured/pass + all_pass + honesty |
| `before_after.png` | 前后并排对照，目标区红/绿框标注 |
| `changes.md` | 逐标签对账表 + 保护区逐像素证据 + 自检表 + 限制声明 |
| `result.json` | 平台约定 + 契约映射 + `labels_detail`（可复算坐标） |
| `issues.json` | 过程问题清单 |

退出码：`0` 全通过 / `1` partial / `2` blocked（blocked 也落诚实报告）。

## 文件分工

| 文件 | 行数 | 职责 |
|---|---|---|
| `scripts/fix_labels.py` | 1447 | 解析→定位→墨迹感知擦除→反标定字号→贴字→逐像素守卫→报告 |
| `scripts/audit_labels.py` | 300 | 独立审计器，16 类审计码，重开真实文件重新核验 |
| `fix_labels.py` / `audit_labels.py` | 各 18 | 包根转发壳 |
| `selftest/` | 5 个脚本 | 场景生成 + 四步实测 + 统一入口 |

## 依赖

- **Pillow 必需**：擦除、贴字、逐像素比对全靠它；缺失即 blocked，不产假图。
- `tesseract`（可选）：**仅用于定位**。本机实测只有 `eng/osd/snum`，
  **无中文语言包**，中文标签一律靠输入 bbox 定位。
- `matplotlib`（仅自测用）：生成真实风格科研图 demo，主流程不需要。

## 实测结论

24 场景 24 PASS / 0 FAIL；保护区/跨种子/文字逐字各 17/17；
粗框套箭头探针识别 548 个图元像素、箭头改动 0；
审计器正例零误报 + 18 项篡改全检出 + 边界 3/3。详见 SKILL.md。

## 已知限制

- **不整图重绘**：只在目标文字笔画上动手，其余像素逐字节保留。
- **OCR 仅用于定位**，识别结果不作为最终文字；最终文字一律用输入给定文本。
- 术语文本全部来自输入或确认词表，**未自行翻译**。
- 双语版本需逐标签人工确认两行都在，该项标 `pass=null` 而非声称通过。
- 未在 Photoshop / Illustrator 中打开验证，不声称已验证外部软件兼容性。