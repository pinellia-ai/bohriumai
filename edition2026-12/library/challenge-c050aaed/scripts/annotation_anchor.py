#!/usr/bin/env python3
"""annotation_anchor.py — 批注逐字锚点回链 + 类型/颜色保真 + 双栏串行检测

拦截题面点名的三类失败：
  1. 锚点错位：批注挂到相邻段落或错误页；OCR 坐标漂移；双栏被串行读取
  2. 类型与标签丢失：高亮/划线/页边批注/手写批注混成一类，颜色含义被抹平
  3. 笔记退化为摘抄：无结构、无来源定位（本脚本只做锚点层，结构层归 note_structure）

核心纪律：
  * 锚点必须**逐字**命中原文；命中不了就分级降级并如实标注，绝不放行。
  * 页码必须与真实 PDF 页对象一致；跨页命中要标 cross_page 而非静默取首页。
  * 颜色语义只在**输入给了颜色图例**时才解释；无图例则标 unknown，不臆造含义。
  * 无文本层扫描件走 OCR 路径时必须带置信度，低置信度锚点不得判 exact。

用法:
  python3 annotation_anchor.py --annotations annotations.json --sources /input
                               --out . [--color-legend legend.json]
                               [--min-quote 12] [--ocr-conf 0.85]

annotations.json:
  [{"anno_id":"a1","file":"paper.pdf","page":3,"type":"highlight",
    "color":"#FFFF00","quote":"逐字原文片段","comment":"批注内容",
    "bbox":[x0,y0,x1,y1], "ocr_confidence":0.93, "source_version":"v2"}]

产物:
  anchors.csv        逐条锚点判定（七级）+ 真实页码 + 偏移
  type_matrix.csv    类型×颜色分布与图例映射保真核对
  anchor_stats.json  计数、断言、降级登记
退出码: 0 通过 / 1 有阻断 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
import unicodedata

SCRIPT_VERSION = '1.0.0'

VALID_TYPES = {'highlight', 'underline', 'strikeout', 'margin_note',
               'handwritten', 'web_clip', 'free_text', 'sticky_note'}
# 题面强调"区分批注类型而不是混为一类"：出现笼统标签即判丢失
VAGUE_TYPES = {'annotation', 'note', 'mark', '批注', '标注', 'unknown', 'other', ''}

WS = re.compile(r'\s+')


def norm_ws(s):
    return WS.sub(' ', s).strip()


def norm_full(s):
    """NFKC + 去空白，用于宽松命中；但判定仍分等级，不当逐字。"""
    s = unicodedata.normalize('NFKC', s)
    return WS.sub('', s)


def load_source_text(path):
    """返回 (pages:list[str], provenance, note)。页列表索引 0 = 第 1 页。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        try:
            from pypdf import PdfReader
            r = PdfReader(path)
            if r.is_encrypted:
                return [], 'encrypted', '加密 PDF 无可用文本层'
            pages = [(p.extract_text() or '') for p in r.pages]
            empty = sum(1 for t in pages if not t.strip())
            if empty == len(pages):
                return pages, 'pypdf_no_text_layer', '全部页无文本层，疑扫描件，需 OCR'
            note = f'{empty}/{len(pages)} 页无文本层' if empty else ''
            return pages, 'pypdf', note
        except ImportError:
            return [], 'no_pdf_lib', '缺 pypdf，无法取真实分页文本'
        except Exception as e:
            return [], f'pdf_error:{type(e).__name__}', str(e)[:200]
    if ext == '.docx':
        try:
            import zipfile
            from xml.etree import ElementTree as ET
            W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
            with zipfile.ZipFile(path) as z:
                root = ET.fromstring(z.read('word/document.xml'))
            paras = []
            for p in root.iter(f'{W}p'):
                paras.append(''.join(t.text or '' for t in p.iter(f'{W}t')))
            # docx 无固定分页：整篇作单"页"，页码判定降级为段落定位
            return ['\n'.join(paras)], 'stdlib_ooxml_single_block', 'docx 无固定分页，按段落定位'
        except Exception as e:
            return [], f'docx_error:{type(e).__name__}', str(e)[:200]
    try:
        txt = open(path, encoding='utf-8', errors='replace').read()
        # 文本/HTML 载体：按显式分页符切，否则单块
        parts = re.split(r'\n-{3,}\s*PAGE\s*\d+\s*-{3,}\n', txt, flags=re.I)
        return (parts if len(parts) > 1 else [txt]), 'text_read', ''
    except OSError as e:
        return [], 'unreadable', str(e)[:200]


def detect_column_serialization(pages):
    """双栏串行启发式：同一行内出现大段空白后接小写续句，且左栏断句无标点。
    只作**警告线索**，不作确定结论（避免误报单栏宽排版）。"""
    hits = []
    for i, t in enumerate(pages, 1):
        for ln, line in enumerate(t.split('\n'), 1):
            m = re.search(r'\S[ ]{4,}([a-z(])', line)
            if m and len(line) > 60:
                left = line[:m.start()].rstrip()
                if left and left[-1] not in '.!?:;':
                    hits.append((i, ln, line[:100]))
    return hits


def boundary_cut(pt, idx, q):
    """逐字命中后检查右边界：片段是否被切在句子/词中间。
    题面点名的锚点残缺——前缀合法但语义不完整，不能判 exact 放行。"""
    end = idx + len(q)
    rest = pt[end:end + 60]
    if not rest:
        return False, ''
    nxt = rest[0]
    # 右侧紧接字母/数字/连字符 => 词被切断
    if re.match(r'[A-Za-z0-9\-]', nxt):
        return True, f'右侧词被切断，原文续文[{rest.strip()[:40]}]'
    stripped = q.rstrip()
    if not stripped:
        return False, ''
    # 片段未以句末标点收尾 => 语义未结束。此时右侧若还有同段续文即判截断，
    # 大小写不限（单位符号如 C / V / mAh 常为大写，只匹配小写会漏检）。
    if stripped[-1] not in '.!?;:':
        m = re.match(r'^[ \t]+(\S[^\n]*)', rest)
        if m:
            return True, f'句子中途截断（片段未以句末标点收尾），原文续文[{m.group(1)[:40]}]'
    return False, ''


def verify_quote(quote, pages, declared_page, min_quote):
    """七级锚点判定。返回 (grade, page, offset, detail, blocking)。"""
    q = (quote or '').strip()
    if not q:
        return 'missing', None, None, '批注无原文片段，无法回链', True
    if len(q) < min_quote:
        return 'too_short', None, None, f'片段仅 {len(q)} 字符 < {min_quote}，定位不唯一', True
    if not pages:
        return 'no_source_text', None, None, '载体无可用文本层，锚点无法核验', True

    nq = norm_ws(q)
    # 1) 声明页逐字命中
    if declared_page and 1 <= declared_page <= len(pages):
        pt = pages[declared_page - 1]
        idx = pt.find(q)
        if idx >= 0:
            cut, why = boundary_cut(pt, idx, q)
            if cut:
                return 'truncated', declared_page, idx, f'声明页命中但{why}', True
            return 'exact', declared_page, idx, '声明页逐字命中且边界完整', False
        npt = norm_ws(pt)
        j = npt.find(nq)
        if j >= 0:
            return 'whitespace', declared_page, j, '声明页命中但空白排布不同（换行/连字）', False

    # 2) 全库逐字搜索：判断是否挂错页
    for i, pt in enumerate(pages, 1):
        idx = pt.find(q)
        if idx >= 0:
            if declared_page and i != declared_page:
                return 'wrong_page', i, idx, f'原文实在第 {i} 页，声明第 {declared_page} 页（锚点错位）', True
            cut, why = boundary_cut(pt, idx, q)
            if cut:
                return 'truncated', i, idx, f'逐字命中但{why}', True
            return 'exact', i, idx, '未声明页码，全库逐字命中且边界完整', False

    # 3) 跨页命中（PDF 换页切断句子）
    joined = '\n'.join(pages)
    nj = norm_ws(joined)
    if nq and nq in nj:
        pos = nj.find(nq)
        acc, page = 0, 1
        for i, pt in enumerate(pages, 1):
            acc += len(norm_ws(pt)) + 1
            if pos < acc:
                page = i
                break
        return 'cross_page', page, pos, '规范化后跨页/跨行命中，需人工确认边界', False

    # 4) 截断：前缀命中但原文还有续文
    for i, pt in enumerate(pages, 1):
        npt = norm_ws(pt)
        k = npt.find(nq[:max(8, len(nq) // 2)])
        if k >= 0:
            rest = npt[k + len(nq):k + len(nq) + 40]
            if re.match(r'^[a-z0-9,;)\-]', rest):
                return 'truncated', i, k, f'片段被截断，原文续文[{rest}]', True

    # 5) 转述冒充原文：词覆盖率高但非逐字
    qw = set(re.findall(r'[A-Za-z\u4e00-\u9fff]{2,}', q.lower()))
    best = (0.0, None)
    for i, pt in enumerate(pages, 1):
        pw = set(re.findall(r'[A-Za-z\u4e00-\u9fff]{2,}', pt.lower()))
        if qw:
            cov = len(qw & pw) / len(qw)
            if cov > best[0]:
                best = (cov, i)
    if best[0] >= 0.80:
        return 'paraphrase', best[1], None, f'词覆盖率 {best[0]:.2f} 但非逐字，疑转述冒充原文', True
    if norm_full(q) and norm_full(q) in norm_full(joined):
        return 'normalized_only', None, None, '仅 NFKC 去空白后命中，字面不一致', True
    return 'mismatch', None, None, f'原文未找到该片段（最高词覆盖 {best[0]:.2f}）', True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--annotations', required=True)
    ap.add_argument('--sources', required=True)
    ap.add_argument('--out', default='.')
    ap.add_argument('--color-legend', default=None)
    ap.add_argument('--min-quote', type=int, default=12)
    ap.add_argument('--ocr-conf', type=float, default=0.85)
    a = ap.parse_args()

    try:
        annos = json.load(open(a.annotations, encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as e:
        print(f'ERROR annotations unreadable: {e}', file=sys.stderr)
        return 2
    if not isinstance(annos, list):
        print('ERROR annotations must be a list', file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)

    legend = {}
    legend_present = False
    if a.color_legend and os.path.isfile(a.color_legend):
        try:
            legend = json.load(open(a.color_legend, encoding='utf-8'))
            legend_present = True
        except (OSError, json.JSONDecodeError):
            legend = {}

    cache, problems, rows = {}, [], []
    grade_count, type_count, color_count = {}, {}, {}
    col_hits_all = []
    for an in annos:
        aid = an.get('anno_id', '')
        f = an.get('file', '')
        src = os.path.join(a.sources, f)
        if f not in cache:
            if os.path.isfile(src):
                cache[f] = load_source_text(src)
            else:
                cache[f] = ([], 'file_missing', f'源文件不存在：{f}')
        pages, prov, pnote = cache[f]
        if prov in ('file_missing', 'unreadable', 'no_pdf_lib'):
            problems.append(f'{aid}: 源不可用 {f} ({prov})')
        col_hits = detect_column_serialization(pages)
        if col_hits:
            col_hits_all.extend([(f,) + h for h in col_hits])

        grade, page, off, detail, blocking = verify_quote(
            an.get('quote', ''), pages, an.get('page'), a.min_quote)

        # OCR 置信度门槛：低置信不得判 exact
        oc = an.get('ocr_confidence')
        if oc is not None:
            try:
                oc = float(oc)
            except (TypeError, ValueError):
                oc = None
                problems.append(f'{aid}: ocr_confidence 非数值')
            if oc is not None and oc < a.ocr_conf and grade in ('exact', 'whitespace'):
                grade, blocking = 'ocr_low_confidence', True
                detail += f'；OCR 置信度 {oc:.2f} < {a.ocr_conf}，降级不得判逐字'

        # 类型保真
        typ = (an.get('type') or '').strip().lower()
        if typ in VAGUE_TYPES:
            problems.append(f'{aid}: 批注类型笼统/缺失（{typ or "空"}），类型信息丢失')
            type_ok = 'lost'
        elif typ not in VALID_TYPES:
            problems.append(f'{aid}: 未知批注类型 {typ}，需登记到类型表')
            type_ok = 'unregistered'
        else:
            type_ok = 'kept'
        type_count[typ or '(empty)'] = type_count.get(typ or '(empty)', 0) + 1

        # 颜色语义：无图例不臆造
        col = (an.get('color') or '').strip()
        if col:
            color_count[col] = color_count.get(col, 0) + 1
            if legend_present:
                sem = legend.get(col) or legend.get(col.upper()) or legend.get(col.lower())
                color_state = 'mapped' if sem else 'unmapped_in_legend'
                if not sem:
                    problems.append(f'{aid}: 颜色 {col} 在图例中无定义，语义不得臆造')
                sem = sem or ''
            else:
                color_state, sem = 'no_legend', ''
        else:
            color_state, sem = 'absent', ''

        if blocking:
            grade_count[grade] = grade_count.get(grade, 0) + 1
        else:
            grade_count[grade] = grade_count.get(grade, 0) + 1

        rows.append([aid, f, an.get('page', ''), page if page else '',
                     grade, off if off is not None else '',
                     'yes' if blocking else 'no', prov,
                     typ or '(empty)', type_ok, col, color_state, sem,
                     oc if oc is not None else '',
                     (an.get('quote') or '').replace('\n', ' ')[:160], detail])

    n = len(annos)
    n_block = sum(1 for r in rows if r[6] == 'yes')
    n_exact = grade_count.get('exact', 0)
    n_soft = grade_count.get('whitespace', 0) + grade_count.get('cross_page', 0)
    ids = [an.get('anno_id', '') for an in annos]
    dup_ids = len(ids) - len(set(ids))
    if dup_ids:
        problems.append(f'anno_id 重复 {dup_ids} 条，破坏可追溯性')

    checks = [
        ('annotations_counted', n, len(rows)),
        ('unique_anno_ids', n, len(set(ids))),
        ('blocking_zero', 0, n_block),
        ('vague_types_zero', 0, sum(1 for r in rows if r[9] == 'lost')),
        ('grade_sum_eq_total', n, sum(grade_count.values())),
        ('type_sum_eq_total', n, sum(type_count.values())),
    ]
    fails = [c for c in checks if c[1] != c[2]]

    empty_input = (n == 0)
    stats = {
        'script_version': SCRIPT_VERSION,
        'status_hint': 'empty_input' if empty_input else ('partial' if n_block else 'success'),
        'counts': {'annotations': n, 'blocking': n_block,
                   'exact': n_exact, 'soft_match': n_soft,
                   'distinct_types': len([t for t in type_count if t != '(empty)']),
                   'distinct_colors': len(color_count),
                   'column_serialization_warnings': len(col_hits_all)},
        'grade_distribution': grade_count,
        'type_distribution': type_count,
        'color_distribution': color_count,
        'color_legend_present': legend_present,
        'source_provenance': {f: {'provenance': v[1], 'note': v[2], 'pages': len(v[0])}
                              for f, v in cache.items()},
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems and not empty_input,
        'problems': problems + (['输入批注为空：未产出实质锚点核验，不得声称任务完成']
                                if empty_input else []),
        'column_warnings_sample': [list(x) for x in col_hits_all[:20]],
        'limits': [
            'docx/文本载体无固定分页，页码判定降级为块内定位',
            '双栏串行为启发式警告线索，非确定结论，需人工复核',
            '无颜色图例时颜色语义标 no_legend，不臆造含义',
            'OCR 低置信度锚点一律降级，不得声称逐字保真',
        ],
    }

    def dump(name, header, data):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fo:
            w = csv.writer(fo)
            w.writerow(header)
            w.writerows(data)

    dump('anchors.csv',
         ['anno_id', 'file', 'declared_page', 'verified_page', 'anchor_grade',
          'char_offset', 'blocking', 'source_provenance', 'type', 'type_fidelity',
          'color', 'color_state', 'color_semantics', 'ocr_confidence',
          'quote_excerpt', 'detail'], rows)
    tm = [[t, c, type_count[t], 'kept' if t in VALID_TYPES else 'lost_or_unregistered']
          for t, c in sorted(type_count.items())]
    dump('type_matrix.csv', ['type', 'valid_type', 'count', 'fidelity'], tm)
    with open(os.path.join(a.out, 'anchor_stats.json'), 'w', encoding='utf-8') as fo:
        json.dump(stats, fo, ensure_ascii=False, indent=2)

    print(f'anchors: n={n} exact={n_exact} soft={n_soft} blocking={n_block} '
          f'types={len(type_count)} colors={len(color_count)}')
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems[:20]:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())