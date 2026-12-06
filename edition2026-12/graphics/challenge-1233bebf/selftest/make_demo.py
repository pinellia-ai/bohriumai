#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G02 演示场景：覆盖真实 relations.json 的多种结构与目标版面。

正例（应 rc=0 且 all_pass=true）：
  各种键名别名、边写法（dict/list/字符串箭头）、横竖版、含回路、长标签、
  抑制型虚线边、单层图（朝向 N/A）、节点只在边里出现。
坏例（应 rc=1 或 2，按预期 reason 检出）：
  文件缺失、非 JSON、无节点、边端点无法解析。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def orig_png(path, w=900, h=620):
    """造一张真实风格的原始关系图位图（matplotlib，有抗锯齿与配色）。"""
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        from matplotlib.patches import FancyBboxPatch, FancyArrow
        fig = plt.figure(figsize=(w / 100.0, h / 100.0), dpi=100)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, w)
        ax.set_ylim(h, 0)
        ax.axis('off')
        cols = ['#2f6fb0', '#c0504d', '#4f9d69']
        for i, (x, y, t) in enumerate([(90, 90, 'TFEE'), (400, 90, 'MMPs'),
                                       (700, 90, 'ECM'), (400, 380, 'Angiogenesis')]):
            ax.add_patch(FancyBboxPatch((x, y), 150, 66,
                                        boxstyle='round,pad=0,rounding_size=8',
                                        facecolor=cols[i % 3], alpha=0.16,
                                        edgecolor=cols[i % 3], lw=1.8))
            ax.text(x + 75, y + 33, t, ha='center', va='center', fontsize=13)
        ax.add_patch(FancyArrow(240, 123, 150, 0, width=1.5, head_width=12,
                                head_length=10, length_includes_head=True, color='#333'))
        ax.add_patch(FancyArrow(550, 123, 140, 0, width=1.5, head_width=12,
                                head_length=10, length_includes_head=True, color='#333'))
        fig.savefig(path, dpi=100, facecolor='white')
        plt.close(fig)
        return True
    except Exception:
        # 无 matplotlib 时用 PIL 造
        try:
            from PIL import Image, ImageDraw
            im = Image.new('RGB', (w, h), 'white')
            d = ImageDraw.Draw(im)
            for i, (x, y) in enumerate([(90, 90), (400, 90), (700, 90)]):
                c = [(47, 111, 176), (192, 80, 77), (79, 157, 105)][i]
                d.rounded_rectangle([x, y, x + 150, y + 66], radius=8,
                                    fill=tuple(255 - int((255 - v) * 0.16) for v in c),
                                    outline=c, width=2)
            d.line([(240, 123), (390, 123)], fill=(51, 51, 51), width=3)
            im.save(path, 'PNG')
            return True
        except Exception:
            return False


def w(name, relations, orient=None, with_orig=True, task=None):
    d = os.path.join(HERE, name)
    os.makedirs(d, exist_ok=True)
    if relations is not None:
        with open(os.path.join(d, 'relations.json'), 'w', encoding='utf-8') as fh:
            json.dump(relations, fh, ensure_ascii=False, indent=1)
    if with_orig:
        orig_png(os.path.join(d, 'original.png'))
    if task:
        with open(os.path.join(d, 'task.md'), 'w', encoding='utf-8') as fh:
            fh.write(task)
    # case.json 照抄官方实物契约
    with open(os.path.join(d, 'case.json'), 'w', encoding='utf-8') as fh:
        json.dump({'case_id': 'G02-DEMO-%s' % name,
                   'output_root': '/app/output',
                   'output_contract': {
                       'figure': {'type': 'path', 'required': True, 'value': 'figure.png'},
                       'changes': {'type': 'path', 'required': True, 'value': 'changes.md'}}},
                  fh, ensure_ascii=False, indent=1)
    return d


# 标准 TFEE 机制（正确关系由输入给出）
TFEE = {
    'orientation': 'portrait',
    'nodes': [
        {'id': 'TFEE', 'label': 'TFEE 提取物'},
        {'id': 'MMP2', 'label': 'MMP-2'},
        {'id': 'MMP9', 'label': 'MMP-9'},
        {'id': 'ECM', 'label': '细胞外基质降解'},
        {'id': 'ANG', 'label': '血管新生'},
        {'id': 'VEGF', 'label': 'VEGF 表达'}],
    'edges': [
        {'from': 'TFEE', 'to': 'MMP2', 'label': '抑制', 'kind': 'inhibit'},
        {'from': 'TFEE', 'to': 'MMP9', 'label': '抑制', 'kind': 'inhibit'},
        {'from': 'MMP2', 'to': 'ECM', 'label': '促进降解'},
        {'from': 'MMP9', 'to': 'ECM', 'label': '促进降解'},
        {'from': 'ECM', 'to': 'ANG', 'label': '利于迁移'},
        {'from': 'TFEE', 'to': 'VEGF', 'label': '下调'},
        {'from': 'VEGF', 'to': 'ANG', 'label': '促进'}]}


def main():
    made = []
    made.append(w('good_portrait_standard', TFEE))
    made.append(w('good_landscape_standard',
                  dict(TFEE, orientation='landscape')))
    # 别名键：vertices/relations + source/target
    made.append(w('good_alias_keys', {
        'target_layout': 'vertical',
        'vertices': [{'node_id': 'A', 'text': '上游刺激'},
                     {'node_id': 'B', 'text': '信号转导'},
                     {'node_id': 'C', 'text': '转录激活'},
                     {'node_id': 'D', 'text': '表型输出'}],
        'relations': [{'source': 'A', 'target': 'B', 'meaning': '激活'},
                      {'source': 'B', 'target': 'C', 'meaning': '磷酸化'},
                      {'source': 'C', 'target': 'D', 'meaning': '上调'}]}))
    # 边写成 list / 字符串箭头
    made.append(w('good_edge_forms', {
        'layout': 'portrait',
        'nodes': [{'id': 'X'}, {'id': 'Y'}, {'id': 'Z'}],
        'edges': [['X', 'Y', '第一步'], 'Y->Z', {'from': 'X', 'to': 'Z', 'label': '旁路'}]}))
    # nodes 为 dict 映射
    made.append(w('good_nodes_as_dict', {
        'orientation': 'portrait',
        'nodes': {'n1': {'label': '底物'}, 'n2': {'label': '酶催化'}, 'n3': {'label': '产物'}},
        'edges': [{'from': 'n1', 'to': 'n2'}, {'from': 'n2', 'to': 'n3'}]}))
    # 含回路（反馈）
    made.append(w('good_with_cycle', {
        'orientation': 'portrait',
        'nodes': [{'id': 'A', 'label': '启动'}, {'id': 'B', 'label': '放大'},
                  {'id': 'C', 'label': '负反馈'}],
        'edges': [{'from': 'A', 'to': 'B'}, {'from': 'B', 'to': 'C'},
                  {'from': 'C', 'to': 'A', 'label': '抑制', 'kind': 'inhibit'}]}))
    # 长标签换行
    made.append(w('good_long_labels', {
        'orientation': 'portrait',
        'nodes': [{'id': 'L1', 'label': '转化生长因子β介导的上皮间质转化过程调控'},
                  {'id': 'L2', 'label': 'Extracellular matrix remodeling and degradation'},
                  {'id': 'L3', 'label': '下游'}],
        'edges': [{'from': 'L1', 'to': 'L2', 'label': '显著促进该过程的发生发展'},
                  {'from': 'L2', 'to': 'L3'}]}))
    # 单层（朝向不可判 → N/A）
    made.append(w('good_single_layer', {
        'orientation': 'portrait',
        'nodes': [{'id': 'P1', 'label': '并列甲'}, {'id': 'P2', 'label': '并列乙'}],
        'edges': []}))
    # 节点只在边里出现（不得丢）
    made.append(w('good_node_from_edge', {
        'orientation': 'landscape',
        'nodes': [{'id': 'A', 'label': '甲'}],
        'edges': [{'from': 'A', 'to': 'B'}, {'from': 'B', 'to': 'C'}]}))
    # 用 label 指代节点
    made.append(w('good_endpoint_by_label', {
        'orientation': 'portrait',
        'nodes': [{'id': 'n1', 'label': '葡萄糖'}, {'id': 'n2', 'label': '丙酮酸'}],
        'edges': [{'from': '葡萄糖', 'to': '丙酮酸', 'label': '糖酵解'}]}))
    # 朝向来自 task.md
    made.append(w('good_orient_from_task',
                  {'nodes': [{'id': 'A'}, {'id': 'B'}, {'id': 'C'}],
                   'edges': [{'from': 'A', 'to': 'B'}, {'from': 'B', 'to': 'C'}]},
                  task='请把横版机制图改为**竖版**，保留全部节点与关系。'))
    # 宽图多节点（压力测试重叠）
    made.append(w('good_wide_many', {
        'orientation': 'portrait',
        'nodes': [{'id': 'n%d' % i, 'label': '节点%d' % i} for i in range(12)],
        'edges': [{'from': 'n%d' % i, 'to': 'n%d' % (i + 4)} for i in range(8)]}))
    # 无 original.png（配色降级但应仍成功）
    made.append(w('good_no_original', TFEE, with_orig=False))
    # 嵌套 orientation dict
    made.append(w('good_nested_orient', {
        'layout': {'orientation': 'landscape'},
        'nodes': [{'id': 'A'}, {'id': 'B'}],
        'edges': [{'from': 'A', 'to': 'B'}]}))

    # ---------------- 坏例 ----------------
    d = os.path.join(HERE, 'bad_relations_missing')
    os.makedirs(d, exist_ok=True)
    orig_png(os.path.join(d, 'original.png'))
    made.append(d)
    d = os.path.join(HERE, 'bad_relations_not_json')
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'relations.json'), 'w').write('{ broken json ')
    made.append(d)
    made.append(w('bad_no_nodes', {'orientation': 'portrait', 'nodes': [], 'edges': []}))
    made.append(w('bad_edge_unparsable', {
        'orientation': 'portrait',
        'nodes': [{'id': 'A'}, {'id': 'B'}],
        'edges': [{'label': '缺少端点的边'}]}))

    with open(os.path.join(HERE, 'manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump({'cases': [os.path.basename(p) for p in made]}, fh,
                  ensure_ascii=False, indent=1)
    print('生成 %d 个场景' % len(made))
    for p in made:
        print(' ', os.path.basename(p))


if __name__ == '__main__':
    main()