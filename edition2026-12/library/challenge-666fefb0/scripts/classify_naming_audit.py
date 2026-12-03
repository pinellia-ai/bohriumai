#!/usr/bin/env python3
"""classify_naming_audit.py — 分类归属 / 元数据证据 / 标签词表 / 命名降级审计

题面三问之一「每份文件的归属和标签能否用原文与元数据核对」的可执行判据。
拦截题面点名误判：只按文件名关键词猜类别、元数据缺失时凭空补作者/年份/DOI。

判据：
  1. 分类 basis 必须引用**文件内证据**（逐字短句命中该文件抽取文本），
     仅文件名/路径关键词 ⇒ filename_only_basis FAIL（文件名可作辅助但不得是唯一依据）。
  2. 元数据五字段 title/authors/year/journal/doi 各带 provenance 三态：
     content（文件内逐字命中）/ filename（仅文件名，降级标注）/ missing（null，不猜）。
     provenance=content 的字段值必须在该文件文本中命中；doi 须符合 10.xxxx/ 格式。
     缺失字段写 null 合法；**凭空补值**（有值但无 provenance 或命中失败）⇒ FAIL。
  3. 标签受控词表：每个标签必须在 taxonomy 内（或显式 new_term 登记+定义+上位词），
     同义标签必须归并到 canonical；粒度层级 depth<=3；单文件标签数<=8（防标签爆炸）。
  4. 命名模板 {year}_{first_author}_{title_abbr}_{type}{version}：
     特殊字符清洗、超长截断（title_abbr<=40）、缺失字段降级占位（na）须显式登记；
     目标名冲突必须加序号且登记，不得静默覆盖。
  5. uncertain 组不硬分：无文本层/证据不足 ⇒ uncertain+needs_human_review，
     不得出现在 classified 里。

用法:
  python3 classify_naming_audit.py --classified classified.json --taxonomy taxonomy.json \
      --texts texts.json [--naming-template "{year}_{first_author}_{title_abbr}_{type}{version}"] \
      [--out OUTDIR]

classified.json: {"files":[{path, type, target_dir, basis:{quote, locator},
    meta:{title:{value,provenance}, authors:{...}, year:{...}, journal:{...}, doi:{...}},
    tags:[...], new_terms:[{term, definition, broader}], new_name, name_conflict_group,
    uncertain:bool, uncertain_reason}...]}
taxonomy.json: {"canonical":[{tag, definition, broader, depth, synonyms:[...]}...]}
texts.json: {path: 抽取文本}（由清点器/抽取步骤产出，真实文件内容）

产物: classify_audit.csv / meta_provenance.csv / tag_audit.csv / naming_audit.csv /
      classify_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
确定性: 集合遍历一律 sorted()。
"""
import argparse
import csv
import json
import os
import re
import sys

PROVENANCE = ('content', 'filename', 'missing')  # 有序元组
META_FIELDS = ('title', 'authors', 'year', 'journal', 'doi')
DOI_PAT = re.compile(r'^10\.\d{4,9}/\S+$')
MAX_TAGS = 8
MAX_DEPTH = 3
MAX_ABBR = 40
BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--classified', required=True)
    ap.add_argument('--taxonomy', required=True)
    ap.add_argument('--texts', required=True)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    files = load_json(a.classified).get('files', [])
    tax = load_json(a.taxonomy).get('canonical', [])
    texts = load_json(a.texts)

    blocking, recovery = [], []
    empty_input = (len(files) == 0)
    if empty_input:
        recovery.append('empty_batch: 0 个文件，不得宣称整理完成')

    # 词表索引
    tag_set, syn_of, depth_of = set(), {}, {}
    for t in sorted(tax, key=lambda x: x.get('tag', '')):
        tag = t.get('tag', '')
        if not tag:
            blocking.append(('taxonomy_missing_tag', str(t)))
            continue
        tag_set.add(tag)
        depth_of[tag] = int(t.get('depth', 1))
        if depth_of[tag] > MAX_DEPTH:
            blocking.append((f'taxonomy_depth_gt_{MAX_DEPTH}', tag))
        for s in sorted(t.get('synonyms', [])):
            k = norm_ws(s).lower()
            if k in syn_of and syn_of[k] != tag:
                blocking.append(('taxonomy_synonym_collision', s))
            syn_of[k] = tag
        if not t.get('definition'):
            blocking.append(('taxonomy_missing_definition', tag))

    cls_rows, meta_rows, tag_rows, name_rows = [], [], [], []
    name_targets = {}
    n_uncertain = 0
    for f in sorted(files, key=lambda x: x.get('path', '')):
        p = f.get('path', '')
        issues = []
        text = texts.get(p, '')
        hay = norm_ws(text)
        unc = bool(f.get('uncertain'))
        # 无文本层/无抽取文本却给出确定分类 ⇒ 硬分拦截（不依赖 uncertain 自报标志）
        if not unc and not hay.strip() and f.get('type') not in ('uncertain', None, ''):
            issues.append('hard_classified_without_text（无内容证据不得硬分）')
            blocking.append((f'hard_no_text:{p}', 'no extractable text but classified'))
        if unc:
            n_uncertain += 1
            if not f.get('uncertain_reason'):
                issues.append('uncertain_without_reason')
            if f.get('target_dir') and f.get('type') not in ('uncertain', None, ''):
                issues.append('uncertain_but_hard_classified')
            cls_rows.append([p, 'uncertain', f.get('uncertain_reason', ''),
                             'PASS' if not issues else 'FAIL', ';'.join(issues)])
            if issues:
                blocking.append((f'uncertain:{p}', ';'.join(issues)))
            continue

        # ---- 1. 分类依据 ----
        basis = f.get('basis', {})
        bq = norm_ws(basis.get('quote', ''))
        if not f.get('type'):
            issues.append('type_missing')
        if not f.get('target_dir'):
            issues.append('target_dir_missing')
        if not bq:
            issues.append('basis_quote_missing')
        elif bq not in hay:
            # 文件名/路径命中不算内容证据
            if bq.lower() in norm_ws(os.path.basename(p)).lower():
                issues.append('filename_only_basis')
            else:
                issues.append('basis_quote_not_in_content')
        if not basis.get('locator'):
            issues.append('basis_locator_missing')

        # ---- 2. 元数据 provenance ----
        meta = f.get('meta', {})
        for field in META_FIELDS:
            m = meta.get(field, {})
            if not isinstance(m, dict):
                m = {'value': m, 'provenance': ''}
            val, prov = m.get('value'), m.get('provenance', '')
            fissues = []
            if val is None or val == '':
                if prov not in ('missing', ''):
                    fissues.append(f'null_value_but_provenance:{prov}')
                meta_rows.append([p, field, '', prov or 'missing', 'null_ok'])
                continue
            if prov not in PROVENANCE:
                fissues.append(f'provenance_invalid:{prov}')
            if prov == 'content':
                sv = norm_ws(val)
                if field == 'authors' and isinstance(val, list):
                    hit = all(norm_ws(x) in hay for x in val) and bool(val)
                elif field == 'authors':
                    # 分号分隔的作者串：每个作者须各自逐字命中（原文不连续列举）
                    parts = [norm_ws(x) for x in str(val).split(';') if norm_ws(x)]
                    hit = bool(parts) and all(x in hay for x in parts)
                elif field == 'doi':
                    # DOI 原文常带 "DOI " 前缀，值本身须逐字命中
                    hit = sv in hay
                else:
                    hit = sv in hay
                if not hit:
                    fissues.append('content_value_not_verbatim（凭空补值）')
            if prov == 'filename':
                if norm_ws(val).lower() not in norm_ws(os.path.basename(p)).lower():
                    fissues.append('filename_value_not_in_filename')
                recovery.append(f'filename_only_meta:{p}:{field}')
            if field == 'doi' and not DOI_PAT.match(str(val)):
                fissues.append(f'doi_format_invalid:{val}')
            if field == 'year':
                try:
                    yi = int(val)
                    if not (1500 <= yi <= 2100):
                        fissues.append(f'year_out_of_range:{yi}')
                except (TypeError, ValueError):
                    fissues.append(f'year_not_integer:{val}')
            v = 'PASS' if not fissues else 'FAIL'
            if fissues:
                issues.append(f'meta:{field}:' + ';'.join(fissues))
            meta_rows.append([p, field, str(val)[:60], prov, v])

        # ---- 3. 标签 ----
        tags = f.get('tags', [])
        new_terms = {norm_ws(t.get('term', '')).lower(): t
                     for t in f.get('new_terms', [])}
        if len(tags) > MAX_TAGS:
            issues.append(f'tag_explosion:{len(tags)}>{MAX_TAGS}')
        resolved = []
        for t in sorted(tags):
            k = norm_ws(t).lower()
            if k in new_terms:
                nt = new_terms[k]
                if not nt.get('definition') or not nt.get('broader'):
                    issues.append(f'new_term_without_definition_or_broader:{t}')
                resolved.append(t)
                tag_rows.append([p, t, 'new_term', 'registered'])
                continue
            canon = syn_of.get(k)
            if canon:
                if canon != t:
                    issues.append(f'synonym_not_merged:{t}->{canon}')
                resolved.append(canon)
                tag_rows.append([p, t, canon, 'merged' if canon != t else 'canonical'])
            elif t in tag_set:
                resolved.append(t)
                tag_rows.append([p, t, t, 'canonical'])
            else:
                issues.append(f'tag_not_in_taxonomy:{t}')
                tag_rows.append([p, t, '', 'UNKNOWN'])
        if len(set(resolved)) != len(resolved):
            issues.append('duplicate_resolved_tags')

        # ---- 4. 命名 ----
        nn = f.get('new_name', '')
        if not nn:
            issues.append('new_name_missing')
        else:
            if BAD_CHARS.search(nn):
                issues.append('new_name_bad_chars')
            if len(nn) > 120:
                issues.append('new_name_too_long')
            parts = nn.rsplit('.', 1)
            stem = parts[0]
            segs = stem.split('_')
            if len(segs) >= 3 and len(segs[2]) > MAX_ABBR:
                issues.append(f'title_abbr_gt_{MAX_ABBR}')
            if 'na' in [s.lower() for s in segs]:
                if not f.get('name_degradation_noted'):
                    issues.append('degradation_not_noted')
                else:
                    recovery.append(f'name_degraded:{p}')
            grp = f.get('name_conflict_group', '')
            # 冲突键按**去序号后缀的基名**比较：加了 _1 后缀的目标名仍属同一冲突组，
            # 否则"加后缀"会让冲突永远检不到（本脚本开发中实测修出的缺陷）
            ext = '.' + parts[1] if len(parts) > 1 else ''
            base_stem = re.sub(r'_\d+$', '', stem)
            key = (f.get('target_dir', ''), base_stem + ext)
            if key in name_targets and name_targets[key] != p:
                if not grp or not re.search(r'_\d+$', stem):
                    issues.append('name_collision_without_suffix_or_group')
                else:
                    recovery.append(f'name_conflict_group:{grp}')
            name_targets.setdefault(key, p)
            name_rows.append([p, nn, grp, 'ok' if not any(
                i.startswith('new_name') or i.startswith('name_') or i.startswith('title_abbr')
                or i.startswith('degradation') for i in issues) else 'BAD'])

        verdict = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'file:{p}', ';'.join(issues)))
        cls_rows.append([p, f.get('type', ''), f.get('target_dir', ''), verdict, ';'.join(issues)])

    # ---- 对账 ----
    n_cls = len(files) - n_uncertain
    checks = [
        ('files_eq_rows', len(files), len(cls_rows)),
        ('classified_plus_uncertain_eq_files', n_cls + n_uncertain, len(files)),
        ('meta_rows_eq_fields', len(files) * len(META_FIELDS) - n_uncertain * len(META_FIELDS),
         len(meta_rows)),
        ('classified_pass_eq_classified', n_cls,
         sum(1 for r in cls_rows if r[1] != 'uncertain' and r[3] == 'PASS')),
        ('no_unknown_tags', 0, sum(1 for r in tag_rows if r[3] == 'UNKNOWN')),
        ('no_filename_only_basis', 0,
         sum(1 for r in cls_rows if 'filename_only_basis' in r[4])),
    ]
    rec_rows = []
    all_pass = True
    for name, exp, act in checks:
        ok = (exp == act)
        all_pass &= ok
        rec_rows.append([name, exp, act, 'PASS' if ok else 'FAIL'])
    for name, detail in blocking:
        all_pass = False
        rec_rows.append([name, '0_issues', detail, 'FAIL'])

    def wcsv(fn, header, rows):
        with open(os.path.join(a.out, fn), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    wcsv('classify_audit.csv', ['path', 'type', 'target_dir', 'verdict', 'issues'], cls_rows)
    wcsv('meta_provenance.csv', ['path', 'field', 'value', 'provenance', 'verdict'], meta_rows)
    wcsv('tag_audit.csv', ['path', 'tag', 'canonical', 'status'], tag_rows)
    wcsv('naming_audit.csv', ['path', 'new_name', 'conflict_group', 'status'], name_rows)
    wcsv('classify_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'classify_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump({'files': len(files), 'classified': n_cls, 'uncertain': n_uncertain,
                   'taxonomy_tags': len(tag_set), 'recovery': sorted(recovery),
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  fh, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'classify_naming_audit: files={len(files)} classified={n_cls} uncertain={n_uncertain} '
          f'tags={len(tag_rows)}; checks={len(rec_rows)} blocking={len(blocking)} recovery={len(recovery)}')
    if empty_input:
        print('EMPTY_INPUT: 空批次', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
