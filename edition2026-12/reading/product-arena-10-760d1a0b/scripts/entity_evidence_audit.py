#!/usr/bin/env python3
"""entity_evidence_audit.py — 实体真实性 + JATS 段落证据绑定核验

本题（阅读15 文献知识图谱构建）组织方修订段的硬约束：
  * 位置是**组织方 JATS 段落 ID**，不是实际 PDF 页码；本包无 PDF 页码，
    **不得把自建页面 1 称原 PDF 页**。→ 任何 page/pdf_page 字段一律阻断。
  * 每个实质节点/边使用**独立论文 source_id + paragraph_id + 原文短引**。
  * 根 DOI/title/authors 属于**第一篇**，不得套到第二篇。
  * 实体必须是论文里真实出现的科研对象，不是模型凭常识补全的概念。
  * 正文行内公式/上下标被**线性化**，比对须容忍线性化差异但不得放过改写。

拦截四类失败：
  E1 常识补全实体（原文根本没出现该词）
  E2 定位违规（用 PDF 页码 / 缺 paragraph_id / source_id 张冠李戴）
  E3 引文非逐字（转述冒充原文、截断、段落错位）
  E4 作者自述与他人转述未区分（certainty 缺失或越界）

用法:
  python3 entity_evidence_audit.py --entities entities.json --corpus /input
        --out . [--manifest corpus-manifest.json] [--min-quote 12]

corpus 目录预期（按修订段）:
  corpus-manifest.json     各篇 DOI/作者/来源哈希/许可证
  material.json            两篇正文段落汇总索引
  primary-material.json    第一篇原文
  secondary-material.json  第二篇原文
  secondary-publisher.xml  原 JATS（留供核对）

产物: entities_audit.csv / evidence_index.csv / entity_stats.json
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

ENTITY_TYPES = {'researcher', 'material', 'method', 'task', 'metric', 'finding'}
CERTAINTY = {'direct', 'transcribed', 'inferred'}
BANNED_LOCATOR_KEYS = {'page', 'pdf_page', 'page_number', 'pageno', 'page_no',
                       'pdf_pageno', 'pages'}
WS = re.compile(r'\s+')
SUP_MAP = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻', '0123456789+-')


def norm_ws(s):
    return WS.sub(' ', s or '').strip()


def norm_lin(s):
    """线性化归一：NFKC + 上下标映射 + 去空白。命中后仍标 linearized 而非 exact。"""
    s = unicodedata.normalize('NFKC', s or '').translate(SUP_MAP)
    s = re.sub(r'[_^]\{?([^}\s]*)\}?', r'\1', s)
    return WS.sub('', s)


def load_json(p, default=None):
    if not p or not os.path.isfile(p):
        return default
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def build_paragraph_index(corpus_dir):
    """从真实材料建 {source_id: {paragraph_id: text}}。只读真实段落文本。"""
    index, provenance = {}, {}

    def ingest(sid, paras, prov):
        bucket = index.setdefault(str(sid), {})
        for it in paras or []:
            if not isinstance(it, dict):
                continue
            pid = (it.get('paragraph_id') or it.get('para_id')
                   or it.get('id') or it.get('pid') or '')
            txt = it.get('text') or it.get('content') or it.get('body') or ''
            if isinstance(txt, list):
                txt = ' '.join(str(x) for x in txt)
            if pid and txt:
                bucket[str(pid)] = str(txt)
        if bucket:
            provenance[str(sid)] = prov

    mat = load_json(os.path.join(corpus_dir, 'material.json'))
    if isinstance(mat, dict):
        papers = mat.get('papers') or mat.get('documents') or mat.get('sources')
        if isinstance(papers, list):
            for p in papers:
                sid = p.get('source_id') or p.get('id') or p.get('doi') or ''
                if sid:
                    ingest(sid, p.get('paragraphs') or p.get('paras'),
                           'material.json:papers')
        for k, v in mat.items():
            if isinstance(v, dict) and (v.get('paragraphs') or v.get('paras')):
                ingest(k, v.get('paragraphs') or v.get('paras'), 'material.json:keyed')
        if isinstance(mat.get('paragraphs'), list):
            by = {}
            for it in mat['paragraphs']:
                if isinstance(it, dict):
                    by.setdefault(str(it.get('source_id', '')), []).append(it)
            for sid, ps in by.items():
                if sid:
                    ingest(sid, ps, 'material.json:flat')
    elif isinstance(mat, list):
        by = {}
        for it in mat:
            if isinstance(it, dict):
                by.setdefault(str(it.get('source_id', '')), []).append(it)
        for sid, ps in by.items():
            if sid:
                ingest(sid, ps, 'material.json:list')

    for fn, fb in (('primary-material.json', 'primary'),
                   ('secondary-material.json', 'secondary')):
        d = load_json(os.path.join(corpus_dir, fn))
        if isinstance(d, dict):
            ingest(d.get('source_id') or d.get('id') or d.get('doi') or fb,
                   d.get('paragraphs') or d.get('paras') or d.get('body'), fn)
        elif isinstance(d, list):
            ingest(fb, d, fn)
    return {k: v for k, v in index.items() if v}, provenance


def verify_quote(quote, para_text, whole_source_text, min_quote):
    """引文判定：exact/whitespace/linearized/truncated/wrong_paragraph/
    paraphrase/mismatch/missing/too_short/no_paragraph_text。"""
    q = (quote or '').strip()
    if not q:
        return 'missing', '节点无原文短引，证据不可回查', True
    if len(q) < min_quote:
        return 'too_short', f'短引仅 {len(q)} 字符 < {min_quote}，定位不唯一', True
    if not para_text:
        return 'no_paragraph_text', '声明的 paragraph_id 在材料中无文本', True
    if q in para_text:
        i = para_text.find(q)
        rest = para_text[i + len(q):i + len(q) + 60]
        stripped = q.rstrip()
        if rest and re.match(r'[A-Za-z0-9\-]', rest[0]):
            return 'truncated', f'右侧词被切断，原文续文[{rest.strip()[:40]}]', True
        if (stripped and stripped[-1] not in '.!?;:。！？；'
                and re.match(r'^[ \t]+\S', rest)):
            return 'truncated', f'句子中途截断，原文续文[{rest.strip()[:40]}]', True
        return 'exact', '声明段落内逐字命中且边界完整', False
    nq, npt = norm_ws(q), norm_ws(para_text)
    if nq and nq in npt:
        return 'whitespace', '声明段落内命中但空白排布不同', False
    lq, lpt = norm_lin(q), norm_lin(para_text)
    if lq and lq in lpt:
        return 'linearized', '线性化归一后命中（上下标/公式压平差异），字面非完全一致', False
    if whole_source_text and (q in whole_source_text
                              or nq in norm_ws(whole_source_text)):
        return 'wrong_paragraph', '原文在本篇其他段落，声明的 paragraph_id 错位', True
    half = nq[:max(8, len(nq) // 2)]
    k = npt.find(half)
    if k >= 0:
        rest = npt[k + len(nq):k + len(nq) + 40]
        if re.match(r'^[a-z0-9,;)\-]', rest):
            return 'truncated', f'片段被截断，原文续文[{rest}]', True
    qw = set(re.findall(r'[A-Za-z\u4e00-\u9fff]{2,}', q.lower()))
    pw = set(re.findall(r'[A-Za-z\u4e00-\u9fff]{2,}', para_text.lower()))
    cov = len(qw & pw) / len(qw) if qw else 0.0
    if cov >= 0.80:
        return 'paraphrase', f'词覆盖率 {cov:.2f} 但非逐字，疑转述冒充原文', True
    return 'mismatch', f'声明段落未找到该短引（最高词覆盖 {cov:.2f}）', True


def surface_in_source(name, source_text, etype='', quote=''):
    """实体名是否真实出现在本篇（拦常识补全）。不做语义推断。

    finding 类例外：论断本身是**句子级判断**（如「残碱导致容量损失」），
    不是词面术语，要求整句逐字出现过于苛刻。改判据为：
    该 finding 的支撑短引已逐字命中，且 name 的**实义成分词**多数出现在该短引中。
    这样既允许合法论断，又不放过凭常识编的结论。
    """
    if not name or not source_text:
        return False, 'no_text'
    if name in source_text:
        return True, 'exact_surface'
    lt = source_text.lower()
    if name.lower() in lt:
        return True, 'case_insensitive'
    if norm_lin(name) and norm_lin(name) in norm_lin(source_text):
        return True, 'linearized_surface'
    core = re.sub(r'\s*\(.*?\)\s*', '', name).strip()
    if core and core != name and core.lower() in lt:
        return True, 'paren_stripped'
    if etype == 'finding' and quote:
        nw = {w for w in re.findall(r'[A-Za-z\u4e00-\u9fff]{3,}', name.lower())
              if w not in FINDING_STOP}
        qw = set(re.findall(r'[A-Za-z\u4e00-\u9fff]{3,}', quote.lower()))
        if nw:
            cov = len(nw & qw) / len(nw)
            if cov >= 0.60:
                return True, f'finding_claim_supported(cov={cov:.2f})'
            return False, f'finding_claim_unsupported(cov={cov:.2f})'
    return False, 'not_found'


# finding 名称里的通用动词/连接词，不计入实义成分
FINDING_STOP = {'causes', 'cause', 'leads', 'lead', 'results', 'result',
                'increases', 'increase', 'decreases', 'decrease', 'beyond',
                'under', 'with', 'from', 'that', 'this', 'which', 'than'}


def q_ok_pre(quote, ptext):
    """finding 例外的前置条件：支撑短引本身必须逐字/规范化命中该段落。
    否则 finding 名称的"成分覆盖"就成了无源之谈。"""
    if not quote or not ptext:
        return False
    return quote in ptext or norm_ws(quote) in norm_ws(ptext)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--entities', required=True)
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--manifest', default=None)
    ap.add_argument('--out', default='.')
    ap.add_argument('--min-quote', type=int, default=12)
    a = ap.parse_args()

    ents = load_json(a.entities)
    if not isinstance(ents, list):
        print('ERROR entities 必须为可解析 JSON 数组', file=sys.stderr)
        return 2
    if not os.path.isdir(a.corpus):
        print(f'ERROR corpus 目录不存在: {a.corpus}', file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)

    index, prov = build_paragraph_index(a.corpus)
    if not index:
        print('ERROR 未能从真实材料建段落索引（检查 material.json / '
              'primary-material.json / secondary-material.json）', file=sys.stderr)
        return 2
    src_text = {sid: '\n'.join(d.values()) for sid, d in index.items()}

    man = load_json(a.manifest or os.path.join(a.corpus, 'corpus-manifest.json'), {})
    man_sources, root_doi, first_sid = set(), '', ''
    if isinstance(man, dict):
        papers = man.get('papers') or man.get('sources') or []
        if isinstance(papers, list):
            for i, p in enumerate(papers):
                if isinstance(p, dict):
                    sid = str(p.get('source_id') or p.get('id') or p.get('doi') or '')
                    if sid:
                        man_sources.add(sid)
                    if i == 0:
                        root_doi = str(p.get('doi') or '')
                        first_sid = sid
        root_doi = root_doi or str(man.get('doi') or '')

    problems, rows, ev_rows = [], [], []
    grade_count, type_count = {}, {}
    for e in ents:
        eid = e.get('entity_id', '')
        name = e.get('name', '')
        typ = (e.get('type') or '').strip().lower()
        loc = e.get('locator') or {}
        if not isinstance(loc, dict):
            loc = {}
        sid = str(loc.get('source_id') or e.get('source_id') or '')
        pid = str(loc.get('paragraph_id') or e.get('paragraph_id') or '')
        quote = e.get('quote') or e.get('evidence') or ''
        cert = (e.get('certainty') or '').strip().lower()
        issues = []

        banned = sorted(k for k in loc if k.lower() in BANNED_LOCATOR_KEYS)
        banned += sorted(k for k in e if k.lower() in BANNED_LOCATOR_KEYS)
        if banned:
            issues.append(f'定位违规：出现 PDF 页码字段 {",".join(banned)}；'
                          f'本包无 PDF 页码，位置必须是 JATS paragraph_id')
        if not sid:
            issues.append('缺 source_id：无法确定所属论文')
        elif sid not in index:
            issues.append(f'source_id 不在材料中：{sid}')
        if not pid:
            issues.append('缺 paragraph_id：证据无法回到具体段落')
        elif sid in index and pid not in index[sid]:
            issues.append(f'paragraph_id 在本篇不存在：{pid}')

        doi = str(loc.get('doi') or e.get('doi') or '')
        if doi and root_doi and doi == root_doi and first_sid and sid != first_sid:
            issues.append(f'根 DOI 张冠李戴：{sid} 使用了第一篇的 DOI {root_doi}')

        ptext = index.get(sid, {}).get(pid, '')
        present, how = surface_in_source(name, src_text.get(sid, ''), typ,
                                         quote if q_ok_pre(quote, ptext) else '')
        if not present:
            issues.append(f'实体名未在本篇真实出现（{how}）：疑凭常识补全')
        grade, detail, blocking = verify_quote(quote, ptext, src_text.get(sid, ''),
                                               a.min_quote)
        if blocking:
            issues.append(f'引文 {grade}：{detail}')

        if typ not in ENTITY_TYPES:
            issues.append(f'实体类型未登记：{typ or "空"}')
        if cert and cert not in CERTAINTY:
            issues.append(f'certainty 越界：{cert}')
        if not cert:
            issues.append('缺 certainty：未区分作者自述与他人转述')

        grade_count[grade] = grade_count.get(grade, 0) + 1
        type_count[typ or '(empty)'] = type_count.get(typ or '(empty)', 0) + 1
        is_block = bool(issues)
        if is_block:
            problems.append(f'{eid}: ' + '；'.join(issues))
        rows.append([eid, name[:80], typ, sid, pid, grade,
                     'yes' if present else 'no', how, cert,
                     'yes' if is_block else 'no', '；'.join(issues)[:400]])
        ev_rows.append([eid, sid, pid, (quote or '').replace('\n', ' ')[:200],
                        grade, prov.get(sid, ''), len(ptext)])

    n = len(ents)
    ids = [e.get('entity_id', '') for e in ents]
    dup = n - len(set(ids))
    if dup:
        problems.append(f'entity_id 重复 {dup} 条，破坏图谱可追溯性')
    n_block = sum(1 for r in rows if r[9] == 'yes')
    n_page = sum(1 for r in rows if 'PDF 页码字段' in r[10])
    n_fab = sum(1 for r in rows if r[6] == 'no')
    sources_used = sorted({r[3] for r in rows if r[3]})

    checks = [
        ('entities_counted', n, len(rows)),
        ('unique_entity_ids', n, len(set(ids))),
        ('blocking_zero', 0, n_block),
        ('pdf_page_fields_zero', 0, n_page),
        ('fabricated_entities_zero', 0, n_fab),
        ('grade_sum_eq_total', n, sum(grade_count.values())),
        ('type_sum_eq_total', n, sum(type_count.values())),
        ('every_entity_has_paragraph', n, sum(1 for r in rows if r[4])),
    ]
    fails = [c for c in checks if c[1] != c[2]]
    empty = (n == 0)
    stats = {
        'script_version': SCRIPT_VERSION,
        'status_hint': 'empty_input' if empty else ('partial' if n_block else 'success'),
        'counts': {'entities': n, 'blocking': n_block, 'pdf_page_violations': n_page,
                   'not_in_source': n_fab, 'sources_used': len(sources_used),
                   'paragraphs_indexed': sum(len(v) for v in index.values())},
        'sources_used': sources_used,
        'paragraph_index_provenance': prov,
        'grade_distribution': grade_count,
        'type_distribution': type_count,
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems and not empty,
        'problems': problems + (['输入实体为空：未产出实质核验，不得声称完成'] if empty else []),
        'limits': [
            '位置口径为组织方 JATS paragraph_id；本包无 PDF 页码，脚本拒绝任何页码字段',
            'linearized 命中表示上下标/公式压平差异，字面非完全一致，需人工确认',
            '实体真实性按词面出现判定，不做语义推断；同义改写不识别',
            '正文行内公式已线性化，不推断其中数值',
        ],
    }

    def dump(name, header, data):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(data)

    dump('entities_audit.csv',
         ['entity_id', 'name', 'type', 'source_id', 'paragraph_id', 'quote_grade',
          'surface_present', 'surface_match', 'certainty', 'blocking', 'issues'], rows)
    dump('evidence_index.csv',
         ['entity_id', 'source_id', 'paragraph_id', 'quote_excerpt', 'grade',
          'corpus_provenance', 'paragraph_chars'], ev_rows)
    with open(os.path.join(a.out, 'entity_stats.json'), 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print(f'entities: n={n} blocking={n_block} pdf_page_violations={n_page} '
          f'not_in_source={n_fab} sources={len(sources_used)} '
          f'paragraphs_indexed={sum(len(v) for v in index.values())}')
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems[:20]:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())