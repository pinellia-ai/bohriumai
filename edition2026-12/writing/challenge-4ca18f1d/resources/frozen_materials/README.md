# 冻结公开材料（选手申报领域：材料科学 · 多孔材料气体吸附与孔结构表征）

## 这是什么

题面允许「选手按申报领域提交并提前冻结自己的公开建表任务」，
且官方公开包的 `resources` 只声明 6 个 data 文件、**`materials/` 实物不随包分发**
（题面第三节：「原论文版权归权利人，全文未随包分发」）。

因此本 Skill 自带一份**提前公开冻结**的材料，用于：

1. 评测环境未提供案例材料时，仍能跑出**真实可核验**的术语表，而不是零产物；
2. 让任何人下载本仓库后**零参数复跑**，得到与提交时一致的结果。

**它不是官方案例材料，也不冒充官方案例材料。**
`run-log.json` 的 `material_provenance.origin` 会标为 `bundled_frozen_materials`。

## 来源与许可

| work_id | 来源 | DOI | 许可 |
|---|---|---|---|
| W1 | Thommes M, Kaneko K, Neimark AV, Olivier JP, Rodriguez-Reinoso F, Rouquerol J, Sing KSW. *Physisorption of gases, with special reference to the evaluation of surface area and pore size distribution (IUPAC Technical Report)*. Pure Appl. Chem. 2015, **87**(9-10), 1051–1069. | 10.1515/pac-2014-1117 | 原文版权归权利人；仅留存有限短摘录用于术语核验 |
| W2 | IUPAC Gold Book: **micropore** (M03906) | 10.1351/goldbook.M03906 | CC BY-SA 4.0 |
| W3 | IUPAC Gold Book: **mesopore** (M03853) | 10.1351/goldbook.M03853 | CC BY-SA 4.0 |
| W4 | IUPAC Gold Book: **macropore** (M03672) | 10.1351/goldbook.M03672 | CC BY-SA 4.0 |
| W5 | IUPAC Gold Book: **Brunauer–Emmett–Teller surface area** (13997) | 10.1351/goldbook.13997 | CC BY-SA 4.0 |
| W6 | IUPAC Gold Book: **specific surface area** (S05806) | 10.1351/goldbook.S05806 | CC BY-SA 4.0 |

`sources.json` 里的 **S7 是 W1 的第二个访问入口**（出版商 HTML 页），
与 S1 同 DOI 同论文，**用于演示「同一论文不同入口不得重复计数」**。
故：7 个入口 → **6 个作品**。

IUPAC Gold Book 单条词条采用
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)，
允许在署名与相同方式共享条件下转载。本目录对词条正文的转载遵守该许可。
W1 仅按学术引用惯例留存**有限短摘录**，不复制全文。

## 核实记录（两个独立来源交叉验证）

- **W1 的卷/期/页/年份**：出版商落地页与 Crossref API
  (`api.crossref.org/works/10.1515/pac-2014-1117`) 两处一致 →
  *Pure Appl. Chem.* **87**(9-10), 1051–1069, 2015。
- **孔宽边界 2 nm / 2–50 nm / 50 nm**：W1 的 IUPAC 分类列表与
  Gold Book 的 micropore / mesopore / macropore 三条词条互证一致。

## 如实记录的缺口（这是本材料最重要的部分）

- **W1 中没有「Total pore volume is defined as …」形式的独立定义句。**
  total pore volume 只出现在 porosity 的定义（EX1-8）与 Section 7.1 的
  操作性/否定性表述（EX1-11、EX1-12）里。
- **W1 中也没有「Pore size distribution is defined as …」的独立定义句。**
  PSD 由 GAI 方程的分布函数 f(W) 隐含界定（EX1-13）。
- **W3 的 mesopore 定义主句是「Pore of intermediate size.」**，
  2–50 nm 是通过排除 macropores/micropores **间接**界定的（方括号内），
  不是直接给出的数值区间。

因此本冻结任务的 `brief.json` **只列 6 个确有定义句的主题**，
不列总孔容与孔径分布 —— 避免逼出编造。
C03 的 CR1 要求核对总孔容中英对应，正确处理结果是
**`mapping_unverifiable_pending`（转待补证）**，而不是硬凑一个定义。

## 旧表与变更请求的性质

`existing-library.json` / `existing-evidence.json` / `change-requests.json`
是**选手自编业务情景**（`provenance.actor = contestant_fixture`），
业务结构对齐官方 C01/C03，用于演示核验流程，**不是真实已发表术语库**。

旧表故意含五类问题，用来检验判据是否真的在工作：

| 位置 | 埋的问题 | 期望处理 |
|---|---|---|
| T01 / T02 | micropore / micropores 单复数重复 | 合并并记录去向 |
| T03 (E03) | quote 是编者转述，excerpt_id `EX1-99` 不存在 | 剔除证据 → pending |
| T04 | 英译 `pore capacity` 无出处 | 材料无定义句 → pending |
| T05 / T06 | BET 比表面积 vs 比表面积（上位/下位） | **拒绝合并** |
| T07 (E07) | 证据讲 BJH 低估，与吸附滞后无关（错配） | 重判为 term_usage → 补真证据 |

## v2 官方接口对齐（2026-12-07）

三案 `input.json` 已对齐官方实物字段（`playground data pull` 取得的
参考样例逐字段核对）：补 `instructions` / `output_requirements` /
`submission_binding` / `run_profile.kind=reference_fixture` /
`case_material_nature`（官方原文）。材料路径保持包内相对布局
（`../../materials/...`），并随包附带官方 `common/` 契约原文三文件，
供 `../../common/` 引用真实解析。

`frozen_note` 字段如实声明：本任务是选手按申报领域提前冻结的公开任务，
字段结构对齐官方参考样例，材料为真实公开文献有限摘录 + 选手自编业务情景旧表。

## 冻结时间

2026-12-06（v2 字段对齐 2026-12-07）。材料版本 `1.0.0`。