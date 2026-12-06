# relation-graph-arrow-fix

按输入给定的正确关系清单校正科研关系图的箭头连接与方向，并按目标横竖版重排版面。

## 何时触发

- 「箭头连错对象」「方向画反了」「机制图改竖版」
- 「流程图节点挤在一起」「标签互相遮挡」「重排后内容丢了」

## 快速调用

```bash
python3 fix_relations.py relations.json original.png out/
python3 audit_relations.py relations.json out/ --json out/audit.json
python3 selftest/selftest.py            # 四步实测，产物落包外
```

包根与 `scripts/` 同名入口，产物字节全等。可选 `--orientation portrait|landscape` 覆盖朝向。

## 输入

1. **`relations.json`**：节点与关系清单。键名按别名自动识别
   （`nodes/vertices/objects`、`edges/relations/links/arrows`）；
   边支持 `{from,to}` / `{source,target}` / `["A","B","label"]` / `"A->B"`；
   节点支持 list 与 dict 映射。朝向读 `orientation/layout/target_layout`，
   缺失时读 `task.md` 文字，再缺则默认竖版并登记。
2. **`original.png`**：原关系图位图，仅用于取配色参考与存在性核验。
3. **`case.json`**（若存在）：`output_contract` 优先，脚本自动映射必需字段。

## 输出

| 文件 | 说明 |
|---|---|
| `figure.png` | 契约必需，重排后关系图 |
| `changes.md` | 契约必需，关系逐条对账表 + 自检表 + 限制声明 |
| `figure.svg` | 可编辑矢量 |
| `layout.json` | 节点坐标/尺寸/层号 + 边折线点，可复算 |
| `relations_check.json` | 逐项 required/measured/pass + all_pass + honesty |
| `result.json` | 平台约定 + 契约映射 |

退出码：`0` 全通过 / `1` partial / `2` blocked（blocked 也落诚实报告）。

## 文件分工

| 文件 | 行数 | 职责 |
|---|---|---|
| `scripts/fix_relations.py` | 1130 | 解析→分层布局→渲染→自检→写报告 |
| `scripts/audit_relations.py` | 250 | 独立审计器，14 类审计码，重新对账输入与真实产物 |
| `fix_relations.py` / `audit_relations.py` | 各 18 | 包根转发壳 |
| `selftest/` | 5 个脚本 | 场景生成 + 四步实测 + 统一入口 |

## 依赖

纯标准库即可产出 `figure.svg` + `layout.json` + 全部报告。
PNG 渲染需 matplotlib（首选，真字体真抗锯齿）或 Pillow（兜底）；
两者都缺失时如实 blocked，**不画占位图冒充**。

## 实测结论

18 场景 18 PASS / 0 FAIL；内容完整性/朝向/跨种子/端点几何各 14/14；
审计器正例零误报 + 14 项篡改全检出 + 边界 2/2。详见 SKILL.md。

## 已知限制

- **不做原图 OCR**：节点文本一律以输入清单为准，不从位图猜文字。
- 未在 Illustrator / Inkscape 中打开验证，不声称已验证外部软件兼容性。
- 关系与方向全部来自输入，不自行判断生物机制或科学结论。
- 单层图（层数 <2）的朝向无法由长宽比判定，标 `pass=null` 而非通过。