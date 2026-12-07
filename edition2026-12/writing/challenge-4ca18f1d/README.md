# bilingual-term-library · 专业领域中英术语库建设 Skill

写作25｜专业领域中英术语库建设。交付一个可被 Agent 调用的术语库 Skill，
以及用它实际产出的、**每条都能回查到原文**的中英术语表。

## 30 秒上手

```bash
# 产出七件套（零参数自动发现案例）
python3 scripts/emit_terms.py --out ./output

# 独立核验（不采信产物自报值）
python3 scripts/verify_terms.py --case <input.json> --out ./output/C01
```

只依赖 **Python 3.8+ 标准库**，无第三方包、无网络、无外部工具。

## 它解决什么

科研写作里术语表最常见的三种失效：

1. **关键词出现就当成定义已核实** —— 文献里提了一句「样品的孔径分布由 BJH 计算」，
   就把「孔径分布」的定义写成已核实。
2. **编者转述当原文引文** —— quote 写「该文献指出介孔是指…」，材料里根本没有这句。
3. **同一论文多个入口重复计数** —— 出版商页和 DOI 页各算一个来源，看起来证据很足。

本 Skill 把这三条做成**可执行判据**，而不是文档里的口头承诺。

## 三模式

| mode | 做什么 | 关键约束 |
|---|---|---|
| `audit` | 核对旧表 | **不采信旧表自报 status**，逐条重新取证重判 |
| `build` | 从材料建新表 | definition 只填真实原句，没有就留空说明 |
| `maintain` | 执行公开变更请求 | 保留 term_id、记录合并去向、保存 before/after |

## 目录

```
SKILL.md                     Skill 本体（工作流 + 契约 + 异常表 + 自查）
README.md                    本文件
SUBMISSION.md                提交说明与实测记录
requirements.txt             依赖（标准库）
GITHUB_URL.txt               公开作品链接
scripts/
  term_core.py               核心判据：支撑档位 / 逐字回查 / 作品去重 / 词形归一
  prepare_terms.py           零参数入口：发现案例 → 真读官方契约 → 解析材料
                             （缺失按角色回落并留痕）→ 建任务包
  build_terms.py             三模式处理器
  emit_terms.py              七产物写出层（blocked 也落全套）+ 证据层统一接入
  verify_terms.py            独立核验器 V00–V17（空输入不虚假成功）
  provenance.py              证据层：流程留痕 / 核验边界 / 输入哈希 / 复现记录
  evidence_index.py          证据索引工具（复用层）
  docx_read.py               文档读取工具（复用层）
resources/frozen_materials/  提前公开冻结的真实文献有限摘录 + 三案输入
                             + 官方 common/ 契约原文（供 ../../common/ 引用解析）
selftest/                    三套件自测（随包分发，零参数复跑）
```

## 冻结材料

评测环境的 `resources` 只声明 6 个 data 文件，`materials/` 实物不随包分发。
本包自带一份**真实公开文献**的有限摘录（IUPAC 技术报告 + 5 条 IUPAC Gold Book 词条），
按题面「选手按申报领域提前公开冻结任务」的规定提供，
**并在 run-log 里如实标注 `origin=bundled_frozen_materials`，不冒充官方材料**。

来源、许可、交叉核实记录与**如实记录的缺口**见
[`resources/frozen_materials/README.md`](resources/frozen_materials/README.md)。

## 实测结果

| 项 | 结果 |
|---|---|
| 回归测试 | **59/59 PASS** |
| 不变量反例对照 | **12/12 PASS** |
| 官方接口契约 + 证据层 | **83/83 PASS** |
| 正例零误报 | C01 / C02 / C03 三案核验器退出码全 0 |
| 坏例检出 | **15/15**，全部从正例产物篡改真实字节 |
| 边界退出码 | 无参数 / 坏案例 / 空产物 / 损坏 JSON → 全部 2，无虚假成功 |
| 跨种子字节一致 | PYTHONHASHSEED=1 / 999 / 12345 三次产物哈希相同 |
| 文档 ↔ 实现 | code 双向零缺口 |

三案产出：C01 audit 收录 4 / 待补证 3；C02 build 收录 6 / 待补证 0；
C03 maintain 收录 5 / 待补证 1，六项变更请求全部执行。
来源 **7 个入口去重为 6 个作品**。

## v2 官方接口适配（实测驱动）

用 `playground data pull` 取得官方实物（cases/C0X/input.json + common/ 三文件）
做探针，发现并修复三处真问题：

1. **契约真读**：v1 的 SKILL.md 承诺「读 output_requirements 指向的官方文件」，
   但 7 个脚本 3123 行零实现。v2 的 `find_contract()` 真实读取
   instructions/output_requirements 指向的文件（含 scoring-overview.md），
   登记路径/字节/SHA-256，再从原文字面提取 14 条硬约束；
   读不到如实记 missing，不伪造。
2. **材料回落**：官方案例输入存在但 materials/ 未随包分发时，v1 直接 blocked
   零实质产物（实测官方 C01 探针 collected=0）。v2 按角色回落包内冻结材料，
   `origin=case_with_frozen_fallback` 如实标注，三案 collected=4/6/5。
3. **落盘确定性**：产物一律落输出根 `--out` 下 CXX/（不写回输入目录树），
   result.json 给绝对路径；blocked 也落全套 + 证据层。

冻结案例 input.json 已对齐官方字段（instructions/output_requirements/
submission_binding/run_profile.kind=reference_fixture），
并随包附带官方 common/ 契约原文。

## 几条值得说的设计

- **核验器不采信自报**：它重新从**原始材料**建回查池。
  若拿产物自报的 `sources.json` 当基准，产物把 quote 和 source 一起改写就会自证通过。
  不变量 I10 专门测这一点：同时篡改两边，核验器仍然拒绝。
- **定义句里出现某术语 ≠ 它定义的就是该术语**：
  `Porosity is defined as the ratio of the total pore volume to …`
  定义的是 porosity。`defines_this_term()` 要求术语处于被定义主语位置。
  这个 bug 正是被独立核验器的 V05 抓出来的。
- **不为凑数编造**：不变量 I11 把目标条数抬到 50，产出条数不变，
  并如实记 `below_target_count`。
- **blocked 也落七产物**：材料缺失时交一份诚实空表 + 阻塞说明，
  而不是什么都不写。

## 增益主张的边界

题面明文：「主张增益须提供相同输入、模型、工具和预算下的基础 Agent 对照；
没有对照，仍可评价成果和能力，不据此声称增益。」

**本作品未做该对照实验，因此不声称任何质量或效率增益倍数。**
可核验的是判据实现、实测通过率、以及一次命令产出全套契约产物这一事实。

## 许可

代码部分随仓库许可。冻结材料中 IUPAC Gold Book 词条为 CC BY-SA 4.0；
IUPAC 技术报告仅按引用惯例留存有限短摘录，原文版权归权利人。