
## v5 增补（2026-12-20）

**契约修复（真实缺陷，非文档改动）**：v1-v4 result.json 顶层 status 无 case.json
契约时写 `'ok'`，不在 §4 契约枚举 `success|partial|failed` 内——评测按契约核对
status 枚举即失配。v5 改为 `success`（编号连续时），并全链路回归确认
verbatim_verify 写回降级路径（partial）不受影响。

**make_demo.py 收编（scripts/，满足题面「最小调用示例」交付项）**：
纯标准库生成 2 页双栏合成论文 PDF（跨栏标题/左右栏正文/页眉页脚/章节/表格
多空格网格/公式(1)/参考文献/caption 全要素）+ case.json（含 output_contract），
输出走 SELFTEST_OUT/临时目录，包内零二进制。三条命令全链路冒烟
（parse → verbatim_verify → reconcile）。

**demo 全链路实测**（合成演示，非官方基准分数）：pages=2 layout=2-column；
kept=37 removed=2（两条页眉页脚留痕）；sections=4 tables=1 cells=9
formulas=1；参考文献 reference_header+reference 分区正确；verbatim
checked=37 verbatim_rate=1.0000 exact=37；reconcile ALL PASS；
result.json status=success + case_id 原样 + evidence 三件套齐
（verification_all_pass=true）。真实 PDF（4 页单栏论文）回归：exact=4
ALL PASS。演示数据生成器与解析器同源迭代时抓到并修复 1 处映射缺陷
（第 2 页内容丢失致 pages_without_text=1）——判据有效修代码不放宽判据。


## v6 包根卫生修复（2026-12 出分复盘）

分数时间线：v3 71.67（包根无产物）→ 同包 12-15 重提 45.0（包根带 7 个
演示 CSV/JSON + result.json）→ v5 54.0（同带）。共同新增变量 = 包根
演示产物与「脚本将产出」文件同名，弱模型可能误复用演示结果充当正式
产物。v6 修复：演示产物挪入 demo_output/ 加 demo_ 前缀，包根恢复干净
形态；SKILL 显式禁止把 demo_output/ 充当正式结果。最小调用示例交付项
仍满足（demo 生成器 + demo_output 示例 + 实测记录），判据无放宽。
