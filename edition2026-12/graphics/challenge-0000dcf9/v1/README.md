# scientific-figure-local-edit-version-guard

科研插图**局部修改 + 连续版本保护**。只改输入指定的图像对象，其余像素逐字节不动；
按输入指定的**历史底图版本**做增量，完整继承此前已确认的修改。

## 什么时候用

触发语句示例：
- 「把这张图里 X 对象的颜色换成 Y，别的地方不要动」
- 「基于 v2 那一版改，前面确认过的修改要保留」
- 「用给的素材替换图里的这个标记」
- 「连续改了几轮，别把上一轮确认的结果弄丢」

**不处理**：成组文字与语言版本排版（归 G04）；恢复原图中不存在的实验细节。

## 30 秒上手

```bash
# 最稳：零参数自动发现输入 + 确定性默认输出
python3 edit_region.py

# 显式
python3 edit_region.py /input/edit.json /app/output \
        --versions /input/versions.json --images /input

# 独立审计（不采信自报结论）
python3 audit_region.py /app/output --edit /input/edit.json --versions /input/versions.json
```

## 输出契约速览

| 文件 | 说明 |
|---|---|
| `figure.png` | 真实修改后的图（契约必需） |
| `before_after.png` | 前后并排 + 目标区标注（契约必需） |
| `changes.md` | 底图版本 / 祖先链 / 逐项修改 / 核验结论 / 限制（契约必需） |
| `region_check.json` | 全部核验明细 |
| `result.json` | `case_id` + 契约三键 + **绝对路径** + checks + issues |

输出目录优先级：`OUTPUT_DIR` > `case.json.output_root` > `/app/output` > `/output` > `./output`。
退出码：`0` 全通过 / `1` 有失败项 / `2` blocked。

## 输入格式（宽容解析）

```json
{
  "base_version": "v2",
  "edits": [
    {"id": "legend_A", "kind": "recolor",
     "target": [790, 130, 830, 158], "color": "#ff7f0e"}
  ],
  "protect": [[60, 60, 470, 620]]
}
```

- `target` 支持 `x0y0x1y1` / `xywh` / `{left,top,right,bottom}` / `{x,y,w,h}` / 0..1 比例坐标
- `kind`：`recolor` / `asset_replace`（配 `asset`）/ `shape_circle` / `shape_rect`
- `protect` 顶层与每项内都读
- 版本清单支持 `list` / `{"versions":[...]}` / `{"v1":{...}}` 映射

## 异常表

| 情况 | code | rc |
|---|---|---|
| 找不到修改说明 | `inputs_not_discovered` | 2 |
| 指定版本不存在 | `base_image_unresolved` | 2 |
| 素材缺失 | `asset_not_found` | 1 |
| 修改方式不明 | `edit_kind_unsupported` | 1 |
| 目标定位失败 | `target_not_located` | 1/2 |
| 目标与保护区重叠 | `target_overlaps_protected`（前置拒绝） | 1 |
| 保护区被改 | `protected_region_modified` | 1 |
| 假修改 | `target_not_changed` | 1 |

blocked 时仍原样交付底图为 `figure.png` 并标 `figure_is_unmodified_base=true`，
**不伪造修改、不偷偷换版本冒充正解**。

## 已做过的验证（真实实测，非基准分数）

自造真实风格材料（matplotlib 坐标轴/网格/散点 + PIL 图例色块）与真实版本链：
`v1 → v2（已确认：panel A 改绿）`，`current.png` 从 v1 分叉（panel A 仍蓝，丢失确认结果）。

| 测试 | 结果 |
|---|---|
| 全场景回归（8 正例 + 6 坏例） | **14/14 PASS**，退出码与 issue code 全部符合预期 |
| 不变量 A 保护区第三方逐像素 | **8 场景目标区外零改动** |
| 不变量 B 版本陷阱探针 | 正解 panel A 绿优势度 **1.46 = v2**；故意误用 current 得 **0.17 = current** → 判据非空转 |
| 不变量 C 跨种子字节一致 | `PYTHONHASHSEED=1` vs `999`，**8 场景四件产物全等** |
| 不变量 D 素材真实性 | 目标区与输入素材最大通道差 **0.0** |
| 审计器正例零误报 | **8/8** |
| 审计器篡改检出 | **20 项全检出**（改真实文件字节/像素） |
| 审计器边界退出码 | **3/3**（缺目录 2 / 空输出 1 / 无参数 2） |
| 零参数自动发现 | **10/10**（含无 case.json、嵌套、文件名无线索） |

复现：

```bash
python3 selftest/run_all.py          # 造场景 + 回归 + 不变量 + 审计 + 自动发现
```

## 已知限制（如实写）

- 祖先版修改的**语义正确性**未自动确认（标 `null`），需人工比对；
  机器已证明底图选对、画布未变、目标区外零改动。
- **视觉融合的审美自然度**未自动判定（标 `null`）；只给出接缝色差供复核。
- 对象名定位依赖饱和色块连通域，灰度对象或极小对象可能定位失败 → 如实报未定位。
- 只给对象名而无坐标时取最大候选块，复杂图可能选错 → 已登记 warning 与候选数。
- 形状重绘目前支持圆/矩形；复杂矢量形状未实现，会标 `unsupported_edit_kind`。
- 不调用外部生图模型：全部修改由确定性像素运算完成，可复现、可审计。

## 复用

拷 `edit_region.py` + `audit_region.py` 到任意目录即可，仅依赖
`Pillow` / `numpy`（`opencv-python` 可选，用于对象名定位；`matplotlib` 仅自测造材料用）。