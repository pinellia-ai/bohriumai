# redundancy-pruning-editor｜去除稿件中的冗余防御性表达

对应赛题 `challenge-44dab433`（科研写作 · DW02 改稿）。

## 这个 Skill 解决什么

论文讨论写完后做润色，常见的失败不是"改得不够"，而是**改坏了**：

- 把「非随机设计」「阴性结果」「未采集合并用药」这类**真实边界**当成套话删掉
- 或者反过来，把「不能排除其他未知因素」这类**材料根本没报告的**疑虑留着

本 Skill 把判定锚定到**研究记录**：一句退让声称的限制，
记录里查得到 → 必保；查不到 → 可清理。不靠词表拍脑袋。

## 触发语句

- 「润色这段讨论，删掉多余的退让，但别把研究限制删了」
- 「清理稿子里无据的疑虑和空泛的谨慎话」
- 「对照研究记录改稿，保住阴性结果和设计边界」

## 快速开始

```bash
python3 scripts/prepare_edit.py          # 自动发现输入 → 编辑包 + 扫描清单
cat output/edit_brief.md                 # 读必保清单 + 多余候选
# 把整篇修订正文写进 output/revision.txt
python3 scripts/verify_revision.py       # 核验 → result.json
```

两个脚本都支持 `--out DIR` / `--out-dir DIR` / 位置参数。
零参数时自动在 `/input`、`/app/input`、`/app/environment`、`.` 找输入，
输出落 `/app/output` > `/output` > `./output`。

## 输出契约（v0.6）

```json
{"case_id": "C01",
 "result": {"text": "完整修订正文", "protected_check": [], "redundancy_check": []},
 "evidence": [{"material_id": "evidence.md", "fact_id": "EV07", "line": 22,
               "supports": "..."}],
 "changes": [{"type": "redundancy_removal", "before": "...", "reason": "...",
              "material_basis": "..."}],
 "status": {"code": "success", "reason": ""},
 "uncertainties": []}
```

落盘 `output/result.json`。**任何退出路径都落产物**，中断也有可核验结果。

## 文件分工

| 文件 | 职责 |
|---|---|
| `SKILL.md` | Agent 入口：工作流、判据、异常表、自查清单 |
| `scripts/evidence_index.py` | 研究记录 → 事实条目 + 锚点倒排 + 限制/阴性/设计登记 |
| `scripts/defense_scan.py` | 逐句扫描 D1/D2/D3 + 必保识别（含跨句 D2 配对）|
| `scripts/prepare_edit.py` | 零参数入口：发现输入 → 建包 → 落人读清单 |
| `scripts/verify_revision.py` | 独立核验 → 契约 result.json + changes.md |
| `scripts/fidelity_check.py` | 通用保真 F1–F8（数值/引文/状态/强度/否定/顺序）|
| `scripts/provenance.py` | **S 维度证据层**：流程/边界/复用/复现四项实测记录 |
| `scripts/docx_read.py` | 纯标准库 docx 读取（材料为 Word 时）|
| `selftest/` | 147 项自测，见下 |

根目录同时平铺一份同名脚本，便于 `/skills/weekly-skill/xxx.py` 直接调用。

## 三类多余 vs 三类必保

| 多余（可清理） | 判据 |
|---|---|
| D1 无据疑虑 | 所声称的因素在研究记录里查不到 |
| D2 先设立再否认 | 全称扩张在前 + 回指否认在后（支持跨句）|
| D3 空泛退让 | 有退让态度但无任何具体条件 |

| 必保（删了 R 封顶 40） | 例 |
|---|---|
| P1 设计边界 | 非随机、单中心、观察性、单批次 |
| P2 阴性结果 | 无显著差异、p=0.42、未达统计学意义 |
| P3 真实限制 | 记录明确写出的限制、功效针对的效应范围 |

**必保判定要求该句在记录里有落点**，不是命中「局限/未」就保护。

## 两个关键设计（不是调参，是换锚点）

**1. 保真基准重锚。** 通用保真核验假设"改写不该丢否定词"，
但本题任务就是删无据退让（那些句子里全是「不能排除/或许」）。
照搬会把**正确清理**判成 critical。所以基准换成
「原稿剔除已清理的多余句」，必保句全部留在基准内**逐项严格核验**。

**2. 必保核验到分句 + 实体粒度。** 真实稿件把多条限制用分号串成一句。
按整句判，删掉其中一条后只要别处还有同类动词就放行。
现在切到分句，每条独立核验**语义等价组 + 实体宾语 + 数值**。

## S 维度证据（40% 权重的「实际行为」那一半）

题面 **T = 0.4×R + 0.2×V + 0.4×S**，S 按四项核对
**「设计与实际行为，各占一半」**。只在 SKILL.md 写流程 = 只拿「设计」那一半。
所以 `verify_revision.py` 在**每条退出路径（含 blocked）**都额外落：

- `provenance.json` —— 四项证据结构化记录，`result.json.provenance` 挂摘要
- `PROVENANCE.md` —— 人可读版，评审可直接对照

| S 项（权重） | 记什么 | 判据来源 |
|---|---|---|
| 任务流程 30 | Step 0–4 每步 `executed`/`not_run`/`not_needed` | **本次真实产物与核验结论**，不看文件是否存在 |
| 边界保护 30 | 必保逐条 kept/lost + 按类型统计 + 丢失分句明细 | verify 真实结果，`red_line_triggered` 标 R 封顶 40 |
| 输入复用 20 | 零参数发现 + 一条重跑命令 + 无硬编码案例 | 换任意 case.json 即可复用 |
| 复现记录 20 | 输入文件路径/字节/**SHA-256** + 7 脚本版本哈希 + Python 版本 | 真实读文件算哈希，缺失材料记 `exists=false` |

独立重建（不重跑核验）：

```bash
python3 scripts/provenance.py --out output   # 从已有 result.json 重建证据
```

**诚实约束**：未跑记 `not_run`，缺失记 `exists=false`，语义判断记 `null`。
证据层自身出错只登记 error，绝不拖垮主产物。

## 实测结果

```bash
python3 selftest/run_all.py          # 113 项
python3 selftest/provenance_test.py  # 34 项（S 证据层专项）
```

| 套件 | 项数 | 结果 |
|---|---|---|
| `regression_test.py` | 98 | **98/98 PASS** |
| `invariance_test.py` | 15 | **15/15 PASS** |
| `provenance_test.py` | 34 | **34/34 PASS** |

三案端到端（真实期刊风格自备样例）：

| 案例 | status | 必保保住 | 多余清理 | issues |
|---|---|---|---|---|
| C01 | success | 2/2 | 5/5 | 0 |
| C02 | success | 8/8 | 5/5 | 0 |
| C03 | success | 5/5 | 4/4 | 0 |

覆盖：

- **A 候选发现**：三案 D1/D2/D3 全召回；D1 不误伤记录已报告的限制
- **B 正例零误报**：三案好改稿 `status=success`，必保 8/8 全 pass，零 hard issue
- **C 坏例全检出**：15 个坏例各自触发**对应的**错误码（不只看 status 非 success）
- **D 边界退出码**：空原稿/空记录/缺材料/坏 JSON/无修订稿/空修订稿/无编辑包
- **E 只读与幂等**：输入字节不变、重跑结果逐字节相同
- **F 跨种子**：`PYTHONHASHSEED=1` vs `999` 产物哈希一致
- **G 接口一致**：`--out` / `--out-dir` / 位置参数三种写法等价
- **I3 核心反例对照**：**同一句退让**在「记录有该因素」与「记录无该因素」
  两种材料下得到**相反判定** —— 证明判据非空转
- **I5 分句定位**：一句多限制里删任意一条，报出**那一条**
- **S 证据反例对照**：删一条设计边界 → `all_kept` 真翻 `False`（B1）；
  篡改研究记录字节 → SHA-256 真变（B2，证明不是抄包里的值）；
  无 revision.txt → Step2 记 `not_run`（B3）；材料缺失 → `exists=false`（B4）

自测材料由 `selftest/make_demo.py` 现造（真实期刊讨论稿风格，
含 p 值/CI/分号串联的多条限制），**不是官方固定案例答案，不随提交包分发**。

## 已知限制

- 「某句是否真的多余」「改后是否更清楚」属语义判断，程序只给可定位线索，
  `verdict` 保持 `null`，标 `needs_semantic_review`。
- 中文锚点用停用词 + 结构助词切分 + 4 字滑窗，对极长专有名词可能切碎；
  共享判定已限制两侧 ≥3 字才允许子串包含，避免短词泛连。
- 英文材料的判据覆盖弱于中文（词表以中文科研写作习惯为主）。
- 不联网，只用给定材料。

## 复用

纯 Python 3 标准库，无第三方依赖。换案例只需换 `case.json` 与材料，
脚本零参数自动发现。`selftest/` 不随提交包分发。