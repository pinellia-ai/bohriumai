#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G04 演示场景：参照官方四个真实 case 类型构造。

G04-R01 定点错字修正（MAPs→MMPs）
G04-R02 按确认词表转中文（terms.json）
G04-R03 多处文字与公式修正
G04-R04 长标题与阈值删除

原图用 matplotlib 造真实风格科研图（有抗锯齿、配色、图形结构），
以便验证"保护区域逐像素零改动"这一硬判据。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def make_original(path, kind='mechanism', w=1100, h=760):
    """造真实风格科研图位图。"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrow, Circle
    fig = plt.figure(figsize=(w / 100.0, h / 100.0), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis('off')
    if kind == 'mechanism':
        ax.text(w / 2, 46, 'Rheumatoid arthritis synovial mechanism',
                ha='center', fontsize=17, weight='bold')
        boxes = [(90, 150, 'MAPs'), (420, 150, 'ECM degradation'),
                 (760, 150, 'Angiogenesis'), (420, 430, 'VEGF'),
                 (760, 430, 'Cell migration')]
        cols = ['#2f6fb0', '#c0504d', '#4f9d69', '#8064a2', '#dd8452']
        for i, (x, y, t) in enumerate(boxes):
            ax.add_patch(FancyBboxPatch((x, y), 210, 78,
                                        boxstyle='round,pad=0,rounding_size=9',
                                        facecolor=cols[i], alpha=0.16,
                                        edgecolor=cols[i], lw=2.0))
            ax.text(x + 105, y + 39, t, ha='center', va='center', fontsize=15)
        for (x0, y0, dx, dy) in [(300, 189, 118, 0), (630, 189, 128, 0),
                                 (525, 228, 0, 200), (630, 469, 128, 0)]:
            ax.add_patch(FancyArrow(x0, y0, dx, dy, width=1.8, head_width=14,
                                    head_length=12, length_includes_head=True,
                                    color='#333333'))
        ax.add_patch(Circle((180, 620), 52, facecolor='#4f9d69', alpha=0.2,
                            edgecolor='#4f9d69', lw=2))
        ax.text(180, 620, 'T cell', ha='center', va='center', fontsize=13)
        ax.text(180, 700, 'Threshold > 0.05', ha='center', fontsize=12)
    elif kind == 'flow':
        ax.text(w / 2, 46, 'Algorithm pipeline', ha='center', fontsize=17, weight='bold')
        steps = ['Input data', 'Preprocessing', 'Feature extraction',
                 'Model training', 'Evaluation']
        for i, t in enumerate(steps):
            x = 70 + i * 200
            ax.add_patch(FancyBboxPatch((x, 260), 170, 90,
                                        boxstyle='round,pad=0,rounding_size=8',
                                        facecolor='#2f6fb0', alpha=0.15,
                                        edgecolor='#2f6fb0', lw=2))
            ax.text(x + 85, 305, t, ha='center', va='center', fontsize=13)
            if i < 4:
                ax.add_patch(FancyArrow(x + 170, 305, 30, 0, width=1.6,
                                        head_width=12, head_length=9,
                                        length_includes_head=True, color='#333'))
        ax.text(w / 2, 480, 'Accuracy = 0.92  (n = 120)', ha='center', fontsize=14)
        ax.plot([120, 300, 480, 660, 840], [640, 600, 610, 570, 560],
                color='#c0504d', lw=2.2, marker='o')
    else:  # roadmap
        ax.text(w / 2, 60, 'Technical roadmap for the proposed framework',
                ha='center', fontsize=16, weight='bold')
        rows = [('Phase 1', 'Data collection'), ('Phase 2', 'Model design'),
                ('Phase 3', 'Validation')]
        for i, (a, b) in enumerate(rows):
            y = 200 + i * 160
            ax.add_patch(FancyBboxPatch((120, y), 180, 80,
                                        boxstyle='round,pad=0,rounding_size=8',
                                        facecolor='#4f9d69', alpha=0.16,
                                        edgecolor='#4f9d69', lw=2))
            ax.text(210, y + 40, a, ha='center', va='center', fontsize=14)
            ax.add_patch(FancyBboxPatch((450, y), 300, 80,
                                        boxstyle='round,pad=0,rounding_size=8',
                                        facecolor='#8064a2', alpha=0.14,
                                        edgecolor='#8064a2', lw=2))
            ax.text(600, y + 40, b, ha='center', va='center', fontsize=14)
            ax.add_patch(FancyArrow(300, y + 40, 148, 0, width=1.6,
                                    head_width=12, head_length=10,
                                    length_includes_head=True, color='#333'))
        ax.text(900, 620, 'p < 0.05', ha='center', fontsize=13)
    fig.savefig(path, dpi=100, facecolor='white')
    plt.close(fig)


def w(name, edits, kind='mechanism', font_rules=None, terms=None, lang=None,
      task=None, with_orig=True, with_edits=True):
    d = os.path.join(HERE, name)
    os.makedirs(d, exist_ok=True)
    if with_edits:
        with open(os.path.join(d, 'edits.json'), 'w', encoding='utf-8') as fh:
            json.dump(edits, fh, ensure_ascii=False, indent=1)
    if with_orig:
        make_original(os.path.join(d, 'original.png'), kind)
    with open(os.path.join(d, 'font_rules.json'), 'w', encoding='utf-8') as fh:
        json.dump(font_rules or {'font_family': 'DejaVu Sans', 'min_font_size': 11},
                  fh, ensure_ascii=False, indent=1)
    if terms is not None:
        with open(os.path.join(d, 'terms.json'), 'w', encoding='utf-8') as fh:
            json.dump(terms, fh, ensure_ascii=False, indent=1)
    if task:
        with open(os.path.join(d, 'task.md'), 'w', encoding='utf-8') as fh:
            fh.write(task)
    # 照抄官方 G04 契约
    with open(os.path.join(d, 'case.json'), 'w', encoding='utf-8') as fh:
        json.dump({'case_id': 'G04-DEMO-%s' % name, 'output_root': '/app/output',
                   'output_contract': {
                       'figure': {'type': 'path', 'required': True, 'value': 'figure.png'},
                       'labels_check': {'type': 'path', 'required': True,
                                        'value': 'labels_check.json'}}},
                  fh, ensure_ascii=False, indent=1)
    return d


def main():
    made = []
    # R01 型：OCR 定位错字
    made.append(w('good_r01_ocr_typo', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': 'MMPs'}]}))
    # 输入直接给 bbox（最可靠路径）
    made.append(w('good_bbox_given', {
        'lang': 'en',
        'edits': [{'id': 'title', 'old': 'Rheumatoid arthritis synovial mechanism',
                   'new': 'Rheumatoid arthritis synovial inflammation mechanism',
                   'bbox': [200, 26, 900, 66]}]}))
    # 多处修正
    made.append(w('good_multi_fix', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': 'MMPs'},
                  {'old': 'VEGF', 'new': 'VEGF-A'},
                  {'old': 'Angiogenesis', 'new': 'Neovascularization'}]}))
    # R02 型：词表转中文（用 bbox 定位，因本机无中文 OCR 包）
    made.append(w('good_r02_terms_zh', {
        'lang': 'zh',
        'edits': [{'old': 'Input data', 'new': '输入数据', 'bbox': [80, 285, 230, 325]},
                  {'old': 'Preprocessing', 'new': '预处理', 'bbox': [280, 285, 430, 325]},
                  {'old': 'Evaluation', 'new': '评估', 'bbox': [880, 285, 1030, 325]}]},
        kind='flow',
        terms={'Input data': '输入数据', 'Preprocessing': '预处理',
               'Feature extraction': '特征提取', 'Model training': '模型训练',
               'Evaluation': '评估'}))
    # 只给 old，new 从词表取
    made.append(w('good_new_from_terms', {
        'lang': 'zh',
        'edits': [{'old': 'Input data', 'bbox': [80, 285, 230, 325]}]},
        kind='flow', terms={'Input data': '输入数据'}))
    # 双语
    made.append(w('good_bilingual', {
        'lang': 'bilingual',
        'edits': [{'old': 'VEGF', 'new': '血管内皮生长因子', 'bbox': [430, 450, 620, 490]}]}))
    # R04 型：删除阈值
    made.append(w('good_r04_delete', {
        'lang': 'en',
        'edits': [{'old': 'Threshold > 0.05', 'new': '', 'delete': True,
                   'bbox': [90, 686, 275, 714]}]}))
    # 长标题向下扩展
    made.append(w('good_long_title_grow', {
        'lang': 'en',
        'edits': [{'old': 'Phase 1', 'new': 'Phase 1: comprehensive data collection and curation',
                   'bbox': [130, 220, 290, 260]}]}, kind='roadmap'))
    # 比例坐标
    made.append(w('good_ratio_bbox', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': 'MMPs', 'bbox': [0.08, 0.20, 0.28, 0.30]}]}))
    # x/y/w/h 形式
    made.append(w('good_xywh_bbox', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': 'MMPs',
                   'bbox': {'x': 95, 'y': 170, 'w': 200, 'h': 45}}]}))
    # left/top/right/bottom
    made.append(w('good_ltrb_bbox', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': 'MMPs',
                   'bbox': {'left': 95, 'top': 170, 'right': 295, 'bottom': 215}}]}))
    # 直接映射形式 {old: new}
    made.append(w('good_mapping_form', {'MAPs': 'MMPs'}))
    # 别名键 from/to
    made.append(w('good_alias_from_to', {
        'language': 'en',
        'replacements': [{'from': 'MAPs', 'to': 'MMPs'}]}))
    # 位置点定位
    made.append(w('good_position_point', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': 'MMPs', 'position': [195, 189]}]}))
    # 字号要求
    made.append(w('good_font_size_rule', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': 'MMPs'}]},
        font_rules={'font_family': 'DejaVu Sans', 'font_size': 20, 'min_font_size': 14}))
    # 语言来自 task.md（保持英文，不得因中文提问改中文）
    made.append(w('good_lang_from_task', {
        'edits': [{'old': 'MAPs', 'new': 'MMPs'}]},
        task='请修正图中错字，**保持英文**版本，不要翻译成中文。'))
    # 公式修正（R03 型）
    made.append(w('good_r03_formula', {
        'lang': 'en',
        'edits': [{'old': 'Accuracy = 0.92  (n = 120)',
                   'new': 'Accuracy = 0.94  (n = 150)',
                   'bbox': [330, 462, 780, 498]}]}, kind='flow'))

    # ---------------- 坏例 ----------------
    d = os.path.join(HERE, 'bad_original_missing')
    os.makedirs(d, exist_ok=True)
    json.dump({'edits': [{'old': 'X', 'new': 'Y'}]},
              open(os.path.join(d, 'edits.json'), 'w', encoding='utf-8'))
    made.append(d)
    d = os.path.join(HERE, 'bad_edits_missing')
    os.makedirs(d, exist_ok=True)
    make_original(os.path.join(d, 'original.png'))
    made.append(d)
    d = os.path.join(HERE, 'bad_edits_not_json')
    os.makedirs(d, exist_ok=True)
    make_original(os.path.join(d, 'original.png'))
    open(os.path.join(d, 'edits.json'), 'w').write('{ broken ')
    made.append(d)
    made.append(w('bad_no_edits', {'lang': 'en', 'edits': []}))
    made.append(w('bad_new_text_missing', {
        'lang': 'en', 'edits': [{'old': 'MAPs'}]}))
    made.append(w('bad_not_locatable', {
        'lang': 'en', 'edits': [{'old': 'NONEXISTENT_LABEL_XYZ', 'new': 'whatever'}]}))
    # 语言不符：要求 en 但给中文（应检出 language_version 失败）
    made.append(w('bad_lang_mismatch', {
        'lang': 'en',
        'edits': [{'old': 'MAPs', 'new': '基质金属蛋白酶', 'bbox': [95, 170, 295, 215]}]}))

    with open(os.path.join(HERE, 'manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump({'cases': [os.path.basename(p) for p in made]}, fh,
                  ensure_ascii=False, indent=1)
    print('生成 %d 个场景' % len(made))
    for p in made:
        print(' ', os.path.basename(p))


if __name__ == '__main__':
    main()