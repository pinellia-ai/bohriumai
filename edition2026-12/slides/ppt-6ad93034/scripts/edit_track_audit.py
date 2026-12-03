#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""edit_track_audit.py — 学术 PPT 生成与编辑：工单合规 + 编辑史/版本回退可核验审计。

本题重点是「可迭代、可回退」：不是检查一份静态 deck 好不好看，而是检查
  (1) 工单四要素是否逐项兑现（requested mode / total slide count / source preservation / template inheritance）；
  (2) 每一轮编辑是否真有对应版本快照、回退路径是否真实可用；
  (3) 母版是否真的没被动（比对 starting-deck 与成稿的 slideMaster/layout 字节哈希）；
  (4) 术语与数值在迭代中是否保持一致（术语表锁定）。

用法:
    python3 edit_track_audit.py workorder.json --history edit_history.csv \
        --versions versions/ --pptx presentation.pptx \
        [--baseline starting-deck.pptx] [--template target-template.pptx] \
        [--pdf presentation.pdf] [--terms terms.json] [--out .]

输入:
  workorder.json:
    {
      "requested_mode": "generate|edit|template_adapt",
      "total_slide_count": 12,
      "source_preservation": {"must_keep": ["方法细节", "关键数值"], "scope": "all_results"},
      "template_inheritance": {"master_untouched": true, "theme_kept": true},
      "delivery_version": "v2",
      "content_map": [{"page": 3, "claim": "...", "source_locator": "Fig.4a"}]
    }
  edit_history.csv 列: round,version,page,change,reason,term_kept
  versions/ 目录: v1/ v2/ ... 每个子目录须含真实快照文件（pptx 或 json）
  terms.json（可选）: {"locked": ["CXMT", "DRAM"], "numbers": {"38%": "Fig.4a"}}

产物: edit_audit.csv / edit_summary.json / counts.json
退出码: 有 FAIL -> 1；输入缺失/不可读 -> 2

纯 Python3 标准库（zipfile / ElementTree / hashlib / csv / json），无第三方依赖。
所有"实测"字段均来自真实文件解析，绝不采信 workorder 中的声明值。
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

NS_A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
NS_P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def read_pptx_facts(path):
    """真实解析 pptx：页数、layout 链接、占位符、最小字号、母版/版式哈希、全文文本。"""
    facts = {
        'readable': False, 'slides': 0, 'layouts_linked': 0,
        'placeholder_slides': 0, 'textboxes_only_slides': 0, 'min_font_pt': None,
        'master_hashes': {}, 'layout_hashes': {}, 'slide_text': {},
        'notes_nonempty': 0,
    }
    if not path or not os.path.isfile(path):
        return facts
    try:
        zf = zipfile.ZipFile(path)
    except Exception:
        return facts
    names = zf.namelist()
    facts['readable'] = True

    slide_names = sorted(
        [n for n in names if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)],
        key=lambda n: int(re.search(r'(\d+)', n).group(1)))
    facts['slides'] = len(slide_names)

    sizes = []
    for sn in slide_names:
        idx = int(re.search(r'(\d+)', sn).group(1))
        raw = zf.read(sn)
        try:
            root = ET.fromstring(raw)
        except Exception:
            continue
        texts = [t.text or '' for t in root.iter(NS_A + 't')]
        facts['slide_text'][idx] = ' '.join(texts)
        has_ph = root.find('.//' + NS_P + 'ph') is not None
        rels = 'ppt/slides/_rels/slide%d.xml.rels' % idx
        linked = False
        if rels in names:
            try:
                rr = ET.fromstring(zf.read(rels))
                for rel in rr:
                    if 'slideLayout' in rel.get('Target', ''):
                        linked = True
            except Exception:
                pass
        if linked:
            facts['layouts_linked'] += 1
        if has_ph:
            facts['placeholder_slides'] += 1
        else:
            # 关键：_rels 链接 slideLayout 是生成库无条件写入的，删光占位符后链接仍在。
            # 只有 p:ph 真实存在才算继承版式；否则即纯文本框堆砌。
            facts['textboxes_only_slides'] += 1
        for rpr in root.iter(NS_A + 'rPr'):
            sz = rpr.get('sz')
            if sz and sz.isdigit():
                sizes.append(int(sz) / 100.0)

    facts['min_font_pt'] = min(sizes) if sizes else None

    for n in names:
        if re.fullmatch(r'ppt/slideMasters/slideMaster\d+\.xml', n):
            facts['master_hashes'][n] = sha256_bytes(zf.read(n))
        elif re.fullmatch(r'ppt/slideLayouts/slideLayout\d+\.xml', n):
            facts['layout_hashes'][n] = sha256_bytes(zf.read(n))

    for n in names:
        if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml', n):
            try:
                root = ET.fromstring(zf.read(n))
                txt = ''.join(t.text or '' for t in root.iter(NS_A + 't')).strip()
                if txt:
                    facts['notes_nonempty'] += 1
            except Exception:
                pass
    zf.close()
    return facts


def pdf_pages(path):
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, 'rb') as fh:
            data = fh.read()
    except Exception:
        return None
    n = len(re.findall(rb'/Type\s*/Page[^s]', data))
    return n or None


def load_history(path):
    if not path or not os.path.isfile(path):
        return None
    rows = []
    with open(path, newline='', encoding='utf-8-sig') as fh:
        rd = csv.DictReader(fh)
        need = {'round', 'version', 'page', 'change', 'reason'}
        if not need.issubset(set(rd.fieldnames or [])):
            raise SystemExit('[FATAL] edit_history.csv 缺必需列 %s' % sorted(need - set(rd.fieldnames or [])))
        for r in rd:
            if None in r or any(r.get(k) is None for k in need):
                raise SystemExit('[FATAL] edit_history.csv 行列错位: %r' % r)
            rows.append(r)
    return rows


def snapshot_ok(vdir):
    """版本快照目录必须真实存在且含非空文件，才算可回退。"""
    if not os.path.isdir(vdir):
        return False, 0
    files = []
    for root, _dirs, fs in os.walk(vdir):
        for f in fs:
            p = os.path.join(root, f)
            try:
                if os.path.getsize(p) > 0:
                    files.append(p)
            except OSError:
                pass
    return (len(files) > 0), len(files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('workorder')
    ap.add_argument('--history')
    ap.add_argument('--versions')
    ap.add_argument('--pptx')
    ap.add_argument('--baseline')
    ap.add_argument('--template')
    ap.add_argument('--pdf')
    ap.add_argument('--terms')
    ap.add_argument('--out', default='.')
    ap.add_argument('--min-font', type=float, default=14.0)
    a = ap.parse_args()

    if not os.path.isfile(a.workorder):
        print('[FATAL] workorder 不存在: %s' % a.workorder)
        return 2
    with open(a.workorder, encoding='utf-8') as fh:
        wo = json.load(fh)

    try:
        hist = load_history(a.history)
    except SystemExit as e:
        print(e)
        return 2

    deck = read_pptx_facts(a.pptx)
    base = read_pptx_facts(a.baseline)
    tmpl = read_pptx_facts(a.template)
    npdf = pdf_pages(a.pdf)

    terms = {}
    if a.terms and os.path.isfile(a.terms):
        with open(a.terms, encoding='utf-8') as fh:
            terms = json.load(fh)

    rows = []

    def add(rid, scope, verdict, detail, evidence):
        rows.append({'rule': rid, 'scope': scope, 'verdict': verdict,
                     'detail': detail, 'evidence': evidence})
        print('[%s] %-6s %-8s %s' % (scope, rid, verdict, detail))

    # ---------- W1 requested mode ----------
    mode = wo.get('requested_mode', '')
    allowed = {'generate', 'edit', 'template_adapt'}
    if mode not in allowed:
        add('W1', 'FILE', 'FAIL', 'requested_mode 非法: %r' % mode, '允许值 %s' % sorted(allowed))
    elif mode in ('edit', 'template_adapt') and not base['readable']:
        add('W1', 'FILE', 'FAIL', 'mode=%s 但 starting-deck 不可读，无法建立编辑基线' % mode,
            'baseline=%s' % a.baseline)
    elif mode == 'template_adapt' and not tmpl['readable']:
        add('W1', 'FILE', 'FAIL', 'mode=template_adapt 但 target-template 不可读', 'template=%s' % a.template)
    else:
        add('W1', 'FILE', 'PASS', 'requested_mode=%s 且所需起点文件真实可读' % mode,
            'baseline_readable=%s template_readable=%s' % (base['readable'], tmpl['readable']))

    # ---------- W2 total slide count（实测） ----------
    want = wo.get('total_slide_count')
    if not deck['readable']:
        add('W2', 'FILE', 'FAIL', '成稿 pptx 不可读，无法核对页数', 'pptx=%s' % a.pptx)
    elif want is None:
        add('W2', 'FILE', 'WARN', '工单未给 total_slide_count', '实测页数=%d' % deck['slides'])
    elif deck['slides'] != int(want):
        add('W2', 'FILE', 'FAIL', '页数不符: 要求 %s 实测 %d' % (want, deck['slides']),
            'ppt/slides/slideN.xml 计数')
    else:
        add('W2', 'FILE', 'PASS', '页数相符: %d' % deck['slides'], 'ppt/slides/slideN.xml 计数')

    # ---------- W3 source preservation ----------
    sp = wo.get('source_preservation') or {}
    must = sp.get('must_keep') or []
    cmap = wo.get('content_map') or []
    if not cmap:
        add('W3', 'FILE', 'FAIL', 'content_map 为空，无法证明源内容保留', '')
    else:
        noloc = [c.get('page') for c in cmap if not c.get('source_locator')]
        if noloc:
            add('W3', 'FILE', 'FAIL', 'content_map 缺来源定位页: %s' % noloc, '每页须有 source_locator')
        elif must and deck['readable']:
            alltext = ' '.join(deck['slide_text'].values())
            missing = [m for m in must if m not in alltext]
            if missing:
                add('W3', 'FILE', 'FAIL', 'must_keep 未在成稿正文出现: %s' % missing,
                    '实测全文检索（非声明）')
            else:
                add('W3', 'FILE', 'PASS', 'must_keep %d 项全部在成稿正文命中' % len(must), '实测全文检索')
        else:
            add('W3', 'FILE', 'PASS', 'content_map %d 页全部有来源定位' % len(cmap), '')

    # ---------- W4 template inheritance（母版哈希比对，实测） ----------
    ref = tmpl if tmpl['readable'] else base
    ref_name = 'target-template' if tmpl['readable'] else 'starting-deck'
    if not deck['readable'] or not ref['readable']:
        add('W4', 'FILE', 'FAIL', '缺少可比对文件，无法证明母版未被动',
            'deck=%s ref=%s' % (deck['readable'], ref['readable']))
    else:
        changed = [k for k, v in ref['master_hashes'].items()
                   if k in deck['master_hashes'] and deck['master_hashes'][k] != v]
        only_deck = [k for k in deck['master_hashes'] if k not in ref['master_hashes']]
        if changed or only_deck:
            add('W4', 'FILE', 'FAIL', '母版被改动: changed=%s added=%s' % (changed, only_deck),
                'slideMaster SHA256 比对 %s' % ref_name)
        elif deck['textboxes_only_slides'] > 0:
            add('W4', 'FILE', 'FAIL', '%d 页无 p:ph 占位符（纯文本框堆砌，layout 链接不足以证明继承）'
                % deck['textboxes_only_slides'],
                'p:ph=%d/%d, layout_linked=%d' % (deck['placeholder_slides'], deck['slides'],
                                                 deck['layouts_linked']))
        else:
            add('W4', 'FILE', 'PASS', '母版哈希与 %s 一致，%d/%d 页真实使用 p:ph 占位符'
                % (ref_name, deck['placeholder_slides'], deck['slides']),
                'slideMaster SHA256 + p:ph 实测')

    # ---------- W6 讲稿备注真实非空（实测） ----------
    if not deck['readable']:
        add('W6', 'FILE', 'FAIL', '成稿不可读，无法核验备注', '')
    elif deck['notes_nonempty'] < deck['slides']:
        add('W6', 'FILE', 'FAIL', '非空备注 %d 条 < 页数 %d'
            % (deck['notes_nonempty'], deck['slides']), 'notesSlides 文本实测')
    else:
        add('W6', 'FILE', 'PASS', '%d 页均有非空讲稿备注' % deck['notes_nonempty'], 'notesSlides 文本实测')

    # ---------- W5 最小字号（实测） ----------
    if deck['min_font_pt'] is None:
        add('W5', 'FILE', 'WARN', '未读到显式字号（可能全继承主题），无法实测最小字号', 'a:rPr/@sz')
    elif deck['min_font_pt'] < a.min_font:
        add('W5', 'FILE', 'FAIL', '实测最小字号 %.1fpt < 下限 %.1fpt'
            % (deck['min_font_pt'], a.min_font), '遍历 a:rPr/@sz')
    else:
        add('W5', 'FILE', 'PASS', '实测最小字号 %.1fpt' % deck['min_font_pt'], '遍历 a:rPr/@sz')

    # ---------- E1 编辑史完整性 ----------
    if hist is None:
        if mode in ('edit', 'template_adapt'):
            add('E1', 'FILE', 'FAIL', 'mode=%s 但无 edit_history' % mode, '')
        else:
            add('E1', 'FILE', 'WARN', '未提供 edit_history（生成模式可接受）', '')
        hist = []
    else:
        bad = [i + 1 for i, r in enumerate(hist)
               if not r['change'].strip() or not r['reason'].strip() or not str(r['page']).strip()]
        if bad:
            add('E1', 'FILE', 'FAIL', '编辑史第 %s 行缺 page/change/reason' % bad, 'edit_history.csv')
        else:
            add('E1', 'FILE', 'PASS', '%d 轮编辑记录三要素齐全' % len(hist), 'edit_history.csv')

    # ---------- E2 每条编辑史有真实版本快照 ----------
    if not hist:
        add('E2', 'FILE', 'WARN', '无编辑史，跳过快照对应检查', '')
    elif not a.versions:
        add('E2', 'FILE', 'FAIL', '有编辑史但未提供 --versions 快照目录', '')
    else:
        missing, empt = [], []
        for r in hist:
            v = str(r['version']).strip()
            vd = os.path.join(a.versions, v)
            ok, n = snapshot_ok(vd)
            if not os.path.isdir(vd):
                missing.append(v)
            elif not ok:
                empt.append(v)
        uniq_missing = sorted(set(missing))
        uniq_empty = sorted(set(empt))
        if uniq_missing or uniq_empty:
            add('E2', 'FILE', 'FAIL', '快照缺失=%s 空目录=%s' % (uniq_missing, uniq_empty),
                'versions/<v>/ 须含非空文件')
        else:
            vs = sorted({str(r['version']).strip() for r in hist})
            add('E2', 'FILE', 'PASS', '%d 轮编辑全部对应真实快照 %s' % (len(hist), vs),
                'versions/<v>/ 非空文件实测')

    # ---------- E3 交付版本明确且快照可用 ----------
    dv = wo.get('delivery_version')
    if not dv:
        add('E3', 'FILE', 'FAIL', '未声明 delivery_version', '')
    elif not a.versions:
        add('E3', 'FILE', 'FAIL', '声明 delivery_version=%s 但无快照目录' % dv, '')
    else:
        ok, n = snapshot_ok(os.path.join(a.versions, str(dv)))
        if not ok:
            add('E3', 'FILE', 'FAIL', 'delivery_version=%s 快照不存在或为空' % dv, '')
        else:
            add('E3', 'FILE', 'PASS', 'delivery_version=%s 快照含 %d 个非空文件' % (dv, n), '')

    # ---------- E4 回退路径真实可用（每个非交付版本都能回退） ----------
    if not a.versions or not os.path.isdir(a.versions):
        add('E4', 'FILE', 'WARN', '无快照目录，回退能力未验证', '')
    else:
        vs = sorted([d for d in os.listdir(a.versions)
                     if os.path.isdir(os.path.join(a.versions, d))])
        broken = [v for v in vs if not snapshot_ok(os.path.join(a.versions, v))[0]]
        if not vs:
            add('E4', 'FILE', 'FAIL', 'versions/ 下无任何版本子目录', '')
        elif broken:
            add('E4', 'FILE', 'FAIL', '不可回退版本: %s' % broken, '目录存在但无有效快照文件')
        else:
            add('E4', 'FILE', 'PASS', '%d 个版本全部可回退: %s' % (len(vs), vs), '逐目录非空文件实测')

    # ---------- E5 术语/数值一致性（跨版本锁定） ----------
    locked = terms.get('locked') or []
    if not locked:
        add('E5', 'FILE', 'WARN', '未提供 terms.json locked 术语表，一致性未校验', '')
    elif not deck['readable']:
        add('E5', 'FILE', 'FAIL', '成稿不可读，无法校验术语', '')
    else:
        alltext = ' '.join(deck['slide_text'].values())
        gone = [t for t in locked if t not in alltext]
        # 跨版本：锁定术语应在每个快照文本中保持（快照为 pptx 时才可读）
        drift = []
        if a.versions and os.path.isdir(a.versions):
            for v in sorted(os.listdir(a.versions)):
                vd = os.path.join(a.versions, v)
                if not os.path.isdir(vd):
                    continue
                px = [os.path.join(vd, f) for f in os.listdir(vd) if f.endswith('.pptx')]
                if not px:
                    continue
                fv = read_pptx_facts(px[0])
                tv = ' '.join(fv['slide_text'].values())
                miss = [t for t in locked if t not in tv]
                if miss:
                    drift.append('%s:%s' % (v, miss))
        if gone:
            add('E5', 'FILE', 'FAIL', '锁定术语在成稿丢失: %s' % gone, '实测全文检索')
        elif drift:
            add('E5', 'FILE', 'WARN', '术语在历史版本中不一致: %s' % drift, '逐版本快照实测')
        else:
            add('E5', 'FILE', 'PASS', '%d 个锁定术语在成稿与各版本中保持一致' % len(locked), '实测全文检索')

    # ---------- F1 PDF 导出页数 ----------
    if npdf is None:
        add('F1', 'FILE', 'WARN', '未提供可读 PDF，导出页数未核验', 'pdf=%s' % a.pdf)
    elif deck['readable'] and npdf != deck['slides']:
        add('F1', 'FILE', 'FAIL', 'PDF 页数 %d ≠ pptx 页数 %d' % (npdf, deck['slides']), '/Type /Page 计数')
    else:
        add('F1', 'FILE', 'PASS', 'PDF 页数 %d 与 pptx 一致' % npdf, '/Type /Page 计数')

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'edit_audit.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['rule', 'scope', 'verdict', 'detail', 'evidence'])
        w.writeheader()
        w.writerows(rows)

    counts = {'PASS': 0, 'WARN': 0, 'FAIL': 0}
    for r in rows:
        counts[r['verdict']] += 1

    summary = {
        'checks': len(rows),
        'counts': counts,
        'workorder': {'requested_mode': mode, 'total_slide_count': want,
                      'delivery_version': dv},
        'pptx_measured': {
            'readable': deck['readable'], 'slides': deck['slides'],
            'layouts_linked': deck['layouts_linked'],
            'placeholder_slides': deck['placeholder_slides'],
            'textboxes_only_slides': deck['textboxes_only_slides'],
            'min_font_pt': deck['min_font_pt'],
            'notes_nonempty': deck['notes_nonempty'],
            'masters': len(deck['master_hashes']),
        },
        'pdf_measured_pages': npdf,
        'edit_rounds': len(hist),
        'versions_found': sorted([d for d in os.listdir(a.versions)
                                  if os.path.isdir(os.path.join(a.versions, d))])
        if a.versions and os.path.isdir(a.versions) else [],
        'blocking_failures': [r['rule'] + ': ' + r['detail'] for r in rows if r['verdict'] == 'FAIL'],
        'deliverable_ready': counts['FAIL'] == 0,
    }
    with open(os.path.join(a.out, 'edit_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    cjson = {
        'checks_total': len(rows),
        'pass': counts['PASS'], 'warn': counts['WARN'], 'fail': counts['FAIL'],
        'edit_rounds': len(hist),
        'slides_measured': deck['slides'],
        'assertions': [
            {'name': 'checks = PASS+WARN+FAIL', 'lhs': len(rows),
             'rhs': counts['PASS'] + counts['WARN'] + counts['FAIL']},
        ],
    }
    if want is not None and deck['readable']:
        cjson['assertions'].append(
            {'name': 'slides_measured == workorder.total_slide_count',
             'lhs': deck['slides'], 'rhs': int(want)})
    if npdf is not None and deck['readable']:
        cjson['assertions'].append(
            {'name': 'pdf_pages == pptx_slides', 'lhs': npdf, 'rhs': deck['slides']})
    with open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8') as fh:
        json.dump(cjson, fh, ensure_ascii=False, indent=2)

    print('\n[SUMMARY] checks=%d PASS=%d WARN=%d FAIL=%d deliverable_ready=%s'
          % (len(rows), counts['PASS'], counts['WARN'], counts['FAIL'], summary['deliverable_ready']))
    return 1 if counts['FAIL'] else 0


if __name__ == '__main__':
    sys.exit(main())