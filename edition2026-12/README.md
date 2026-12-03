# 波尔产品周赛 第5期（edition 2026-12）Skill 交付索引

本目录为第 5 期参赛 Skill 交付包。每题目录含当前版与 `v1/` 版本快照（只增不删）。

| 赛道 | 题目 | challenge_id | 历史最高分 | 交付目录 |
|---|---|---|---|---|
| search | 检索覆盖率与遗漏分析 | `challenge-0467f5db` | 81.3333 | [目录](./search/challenge-0467f5db/) |
| experiment | 实验方案可行性评估 | `challenge-2e2c5820` | 80.3333 | [目录](./experiment/challenge-2e2c5820/) |
| search | 多数据库联合检索 | `challenge-5c918ff0` | 78.0 | [目录](./search/challenge-5c918ff0/) |
| search | 最新文献发现与追踪 | `challenge-1e85736f` | 77.0 | [目录](./search/challenge-1e85736f/) |
| review | 论文逻辑与论证审查 | `challenge-16d4414d` | 76.6667 | [目录](./review/challenge-16d4414d/) |
| review | 研究方法与统计审查 | `challenge-9e7302fd` | 76.0 | [目录](./review/challenge-9e7302fd/) |
| experiment | 实验方案生成与优化 | `challenge-cf1995b5` | 75.3333 | [目录](./experiment/challenge-cf1995b5/) |
| reading | 文献数据清洗与标准化 | `challenge-f4bca185` | 74.3333 | [目录](./reading/challenge-f4bca185/) |
| search | 文献研究质量评价 | `challenge-bace1c46` | 72.0 | [目录](./search/challenge-bace1c46/) |
| slides | 论文转学术 PPT | `ppt-c7b80f0d` | 72.0 | [目录](./slides/ppt-c7b80f0d/) |
| slides | 学术 PPT 生成与编辑 | `ppt-6ad93034` | 71.3333 | [目录](./slides/ppt-6ad93034/) |
| experiment | 实验参数优化建议 | `challenge-ec02b694` | 70.6667 | [目录](./experiment/challenge-ec02b694/) |
| reading | 论文复现与方法验证 | `challenge-da62e8d4` | 70.0 | [目录](./reading/challenge-da62e8d4/) |
| analysis | 科研数据可视化 | `challenge-9562cc8d` | 69.6667 | [目录](./analysis/challenge-9562cc8d/) |

## 交付包结构

```
<cid>/
├── SKILL.md            # 主交付物（YAML frontmatter + 工作流 + 输出契约 + 自查）
├── README.md           # 用途/触发/输入/脚本用法/实测行为/异常/复用
├── GITHUB_URL.txt      # 本文件公开直链
├── ATTEMPT_BASELINE.json  # 历史最高分基线溯源
├── scripts/            # 本题专属可运行脚本（UTF-8 Python3 标准库）
└── v1/                 # 版本快照（同内容，便于版本比对）
```

## 共同底线

- Step 0 读 `/input/case.json` 的 `output_contract`，逐字段原样落实；`case_id` 原样保留。
- 过程写 `/app/work/`，产物写 `/app/output/result.json`；尽早落盘最小可用结果，中断诚实标 `partial`。
- 所有统计/计数/核验由捆绑脚本真实产出，不编造数据、运行结果与软件状态。
- 资源限额：≤50 文件 / 单文件 ≤500KB / 总 ≤2MB，UTF-8 文本，无符号链接。
