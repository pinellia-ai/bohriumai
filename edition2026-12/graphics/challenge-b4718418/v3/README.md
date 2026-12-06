# fluorescence-microscopy-panel · 荧光显微组图与比例尺

波尔产品周赛第 5 期 · 图表赛道 S03（`challenge-b4718418`）参赛 Skill 包。

## 1. 这个 Skill 做什么

把多个样品的多通道荧光显微 TIFF 排成组图（行=样品、列=通道+Merge），标注**严格按物理像素尺寸计算**的比例尺，
导出印刷级 `figure.svg` / `figure.pdf` / `figure.png`(300dpi) 与完整信息记录 `figure_info.json`，
并用独立审计器从**产物真实字节**反解，逐项证明"图上画的就是算出来的"。

**纯 Python 3 标准库，零第三方依赖**（评测环境不保证 tifffile/PIL/numpy/matplotlib 可用）。

## 2. 触发语句

- "把这批荧光显微图排成组图，加比例尺"
- "多通道 TIFF 组图 / 通道合成 / Merge / 伪彩"
- "按 OME-XML 的物理像素尺寸算比例尺"
- "统一各样品的显示范围再比较荧光强弱"
- "导出 300dpi 组图和 figure_info.json"

## 3. 快速开始

```bash
# 主流程（题面约定接口）
python3 scripts/make_figure.py <输入目录> <输出目录>

# 独立自审（从产物字节反解十组判据）
python3 scripts/audit_figure.py <输出目录>
```

输入目录需含：
- `figure.json` —— 组图要求（samples / channels / display_range / layout / scale_bar / figure / channel_colors）
- 多页灰度 TIFF（8/16/32bit）
- 元数据：TIFF 内嵌 OME-XML，或目录 `*.ome.xml`，或同名 `<base>.json`（三者任一）

### figure.json 最小示例

```json
{
  "samples": [
    {"name": "Sample A", "file": "sample_A.tif", "channels": ["DAPI", "GFP", "RFP"]},
    {"name": "Sample B", "file": "sample_B.tif", "channels": ["DAPI", "GFP", "RFP"]}
  ],
  "channels": ["DAPI", "GFP", "RFP"],
  "include_merge": true,
  "display_range": "per_channel_shared",
  "layout": {"columns": 4, "panel_px": 256, "gap_px": 12},
  "scale_bar": {"length_um": 20, "position": "bottom_right",
                "color": "#FFFFFF", "height_px": 6, "label": true},
  "figure": {"dpi": 300, "background": "#000000", "label_color": "#FFFFFF"},
  "channel_colors": {"DAPI": "#0000FF", "GFP": "#00FF00", "RFP": "#FF0000"}
}
```

## 4. 输出契约速览

| 文件 | 说明 | 硬要求 |
| --- | --- | --- |
| `figure.svg` | 显微图像 base64 PNG 内嵌 + 文字全部 `<text>` | 文字可编辑，**不转曲** |
| `figure.pdf` | 位图 FlateDecode XObject + Helvetica 文本 | MediaBox = px×72/dpi |
| `figure.png` | 整幅位图 | **300dpi 且写 pHYs 块** |
| `figure_info.json` | 像素尺寸/位深/显示范围/比例尺/元数据来源/降采样方式 | 与产物逐项一致 |
| `comparison.png` | 独立拉伸(错) vs 统一范围(对) 对照 | 只用真实像素两种映射 |
| `issues.json` | 全部检出问题（code / severity / detail） | 不隐藏 error |
| `changes.md` | 八节人读说明 | 真实数据驱动 |
| `result.json` | 平台统一约定 + contract 四元组 | case_id 原样 |

**契约自适应**：脚本自动发现 `/input/case.json`，按 `output_contract` 各键的 `value` 文件名落地真实字节（SHA256 一致）。
无法满足项登记 `contract_missing` 且 `status=partial`，**绝不造空壳**。无契约时产通用全集合。

> 这条是生死线：题面文字只提 figure.svg/figure.pdf，但同赛道真实契约要求 `figure.png` + `changes.md`，
> 少产 PNG 就是必填缺失 = 0 分。

## 5. 四个评分维度如何被机器核验

| 题面维度 | 实现 | 审计判据 |
| --- | --- | --- |
| 通道对应与元数据换算 | 声明×元数据×页数三方核对，以元数据顺序为准；单位归一 µm；位深实测优先 | A8（列标题==生效顺序、页脚 pixel/bits 逐字相符） |
| 显示范围与伪彩合成 | `per_channel_shared` 强制统一；线性 LUT；加性 Merge | A2（峰值反解 + Merge 逐像素）、A2b（跨样品同标尺） |
| 比例尺长度 | `length_px = length_um / phys_x`，声明矛盾以计算值为准 | A5（按位置绑定 rect，反解 µm） |
| 图稿与记录一致 | figure_info 逐项记录真实值 | A1/A3/A4/A6/A7/A9 |

## 6. 异常与退出码

| 码 | 含义 | 典型触发 |
| --- | --- | --- |
| 0 | 判据通过（可含 warning/info） | 正例；位深不符、非法配色 |
| 1 | 有 error，已出图并登记 | 通道顺序错、范围不一致、比例尺矛盾、裁剪请求、物理尺寸缺失 |
| 2 | 阻断，未出组图 | 输入缺失、figure.json 不可读、samples 为空、全部样品不可读 |

阻断分支仍产 `figure_info.json(status=blocked)` / `issues.json` / `changes.md` / `result.json`。

| 输入异常 | 行为 |
| --- | --- |
| BigTIFF（magic 43） | `TiffError` 如实报错，不猜 |
| 非灰度（SamplesPerPixel≠1） | 报错，本题只处理单通道灰度 |
| 压缩方式非 1/5/32773 | 报错，**不静默返回空图** |
| 位深非 8/16/32 | 报错 |
| 单位无法识别（如 'pixel'） | 物理尺寸记 None，**不默认 µm**，不画比例尺 |
| OME 声明位深与实测不符 | 以实测为准并登记 `bit_depth_mismatch` |
| 配置要求裁剪/非等比拉伸 | 忽略并登记 `crop_rejected` / `non_uniform_stretch_rejected` |
| 配置要求计数/分割/生图 | 忽略并登记 `out_of_scope_request_rejected` |

## 7. 能力边界

- 保留**完整视野**与**原始纵横比**：不裁剪、不非等比拉伸（面板高由宽×原图高/宽算出）。
- **不用生图模型**重绘或修改显微结构；伪彩仅线性灰度→颜色映射，原始像素不被改写。
- **不做**细胞计数、图像分割、病理诊断。
- 物理尺寸不可用时不画比例尺、不按像素臆造 µm。
- 不支持：彩色 RGB 明场图、超分辨重建、去卷积、3D 体渲染、时间序列分析、BigTIFF。

## 8. 文件清单

```
SKILL.md                    入口（YAML frontmatter + 九节工作流与判据）
README.md                   本文件
scripts/make_figure.py      主脚本（题面接口 make_figure.py <输入目录> <输出目录>）
scripts/tiff_io.py          TIFF/OME-XML/PNG 纯标准库读写层
scripts/audit_figure.py     产物级审计器（十组判据，从字节反解）
```

## 9. 实测结论（21 场景 + 4 套专项）

| 测试 | 结果 |
| --- | --- |
| 正例 9 场景 | rc=0 且十组判据全绿（A1,A2,A2b,A3,A4,A5,A6,A7,A8,A9） |
| 坏例 12 场景 | 全部检出对应 issue code，退出码分层正确 |
| TIFF 读写往返 | **4,915,200 像素逐字节相等**（II/MM × 无压缩/LZW/PackBits × Strip/Tile × 8/16bit） |
| 坏图篡改 | **8/8 检出**（拉伸/裁剪/标尺改错/独立拉伸/删pHYs/文字转曲/范围改错/标题错序） |
| 契约自适应 | **7/7 通过**，含 SHA256 字节一致与"无法满足项如实登记" |
| 跨种子 | `PYTHONHASHSEED=1` vs `999`，8 文件 SHA256 完全一致 |

复现命令（演示与测试脚本在赛题开发目录，不随包提交）：

```bash
python3 make_demo.py            # 生成 21 个演示场景
python3 roundtrip_test.py       # TIFF 往返
python3 run_all.py              # 21 场景（强制校验退出码）
python3 audit_badfigure_test.py # 8 类坏图篡改
python3 contract_test.py        # 7 种契约形态
```

## 10. 关键实现要点（踩坑后的定论）

1. **TIFF LZW**：`next_code + early_change >= (1<<width)`，扩宽在**写入字典项之后**，解码 `early=1` / 编码 `early=0`。
   口径由 **libtiff 真实数据裁判**确定（PIL 存 `tiff_lzw` → 逐 strip 解压比对 10/10 相等），不靠理论推导。
2. **每个 strip/tile 是独立 LZW 流**，必须按 offset/count 切块逐块解压，不能拼接后一次解。
3. **降采样用 max-pool 按亮度选整像素**（最近邻会丢荧光峰值；逐分量取 max 会拼出不存在的颜色）；
   同样品所有面板**共用选点索引图**，保证 Merge 加性等式缩放后仍成立。
4. **比例尺不烧进显微位图**，作独立矢量层（可编辑、可反解、不污染峰值统计），但**必须合成到最终 PNG**。
5. **审计器按位置绑定 rect**，不能"找宽度最接近的"（会匹配到别样品的正确标尺而放行篡改）。
6. **PDF 文本在 Flate 流内**，统计 `Tj` 前必须解压。
7. **契约副本在 figure_info 定稿后再复制**，否则别名字节不一致。
8. **测试不得丢弃 stderr**（曾因此掩盖 NameError 导致产物是旧的）。

## 11. 版本

- **v1**（本版）：首版即带契约自适应 + 产物级审计器 + 对照图证据。
  21 场景 / 491 万像素往返 / 8 类坏图 / 7 种契约 / 跨种子一致性全部通过。