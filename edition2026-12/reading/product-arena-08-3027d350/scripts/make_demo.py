#!/usr/bin/env python3
"""构造 pdf-structured-parser 演示输入（示意数据，非任何正式案例答案）。

生成一份 2 页双栏合成论文 PDF（纯标准库手写，文本可被 pypdf/pdftotext 抽取），
版式刻意覆盖解析器全部判据：
  * 跨栏大标题（column=0 分带插流）
  * 左右双栏正文（x=50 / x=330 两簇，中缝空白带）
  * 页眉 "Page x of 2" + 页脚 "(c) 2026 ..." （位置+模式双条件剔除，留痕 removed.csv）
  * 章节标题 / 表格（行内多空格分隔）/ 公式行尾 (1) / 参考文献条目
  * 图题 caption

并生成 case.json（含 output_contract 与 case_id）用于模拟评测输入布局。

输出目录：环境变量 SELFTEST_OUT 优先（包内禁止生成二进制产物），
否则写系统临时目录。生成后打印三条全链路冒烟命令。
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def esc(s):
    return s.replace('\\', r'\\').replace('(', r'\(').replace(')', r'\)')


def minimal_two_col_pdf():
    """2 页双栏 PDF：每行独立 BT/ET 块（各自 Tm 坐标），pypdf visitor 可取坐标。"""
    # 每行: (page, x, y, size, text)
    L = []

    def line(pg, x, y, text, size=10):
        L.append((pg, x, y, size, text))

    # ---------- 第 1 页 ----------
    line(1, 50, 750, 'Humidity-Driven Degradation Pathways in Layered Oxide Cathodes', 14)  # 跨栏标题
    line(1, 50, 735, 'A. Chen and B. Okafor', 10)
    line(1, 50, 722, 'Page 1 of 2', 8)                       # 页眉（顶部+模式 -> 剔除留痕）
    # 左栏正文
    for i, t in enumerate([
        '1. Introduction',
        'Layered oxide cathodes lose capacity when exposed to humid air.',
        'We track the degradation pathway with controlled humidity cycling.',
        'The pristine electrode delivers 182 mAh/g at 0.1 C rate.',
        '2. Experimental',
        'Powders were stored at 25 C and 60 percent relative humidity.',
        'XRD patterns were recorded every 30 minutes during exposure.',
    ]):
        line(1, 50, 700 - i * 14, t, 10)
    # 表格（行内多空格分隔 -> 触发网格识别）
    line(1, 50, 592, 'Table 1. Retention summary', 9)          # caption
    line(1, 50, 580, 'Sample    Retention(%)    Capacity(mAh/g)', 9)
    line(1, 50, 568, 'pristine  100.0            182', 9)
    line(1, 50, 556, 'aged-72h  71.0             129', 9)
    # 公式（行尾 (1) -> EQ_PAT）
    line(1, 50, 540, 'R = C_aged / C_pristime * 100 (1)', 10)
    # 右栏正文
    for i, t in enumerate([
        '3. Results and discussion',
        'Capacity retention dropped to 71 percent after 72 hours.',
        'Surface carbonate formation grew with humidity exposure.',
        'The 1450 cm-1 infrared band tracked carbonate growth.',
        'Sodium carbonate and hydroxide were both identified.',
        'Grain boundary cracking appeared in aged electrodes.',
        'These findings align with prior layered oxide reports.',
    ]):
        line(1, 330, 700 - i * 14, t, 10)
    line(1, 330, 588, 'Fig. 1. XRD before and after exposure', 9)  # caption
    line(1, 330, 576, '(c) 2026 Journal of Demo Science', 8)       # 页脚（底部+模式 -> 剔除留痕）

    # ---------- 第 2 页 ----------
    line(2, 50, 750, 'Page 2 of 2', 8)
    line(2, 50, 735, '4. Conclusion', 10)                      # 跨栏章节标题
    line(2, 50, 721, 'Humidity cycling degrades capacity via surface carbonate.', 10)
    line(2, 50, 707, 'Storage below 40 percent humidity preserved retention.', 10)
    line(2, 50, 693, 'References', 10)
    for i, t in enumerate([
        '[1] Smith J. Layered oxides for sodium batteries. 2023.',
        '[2] Lee K. Air stability of cathode materials. 2024.',
        '[3] Park M. Carbonate formation mechanisms. 2025.',
    ]):
        line(2, 50, 679 - i * 14, t, 10)
    for i, t in enumerate([
        'Supplementary XRD raw patterns are archived separately.',
        'Electrode sheets were punched into 12 mm disks.',
        'Cycling used a 0.1 C rate between 2.0 and 4.2 V.',
        'All potentials are versus sodium metal reference.',
        'Error bars show one standard deviation of triplicates.',
        'Retention was averaged over three independent cells.',
    ]):
        line(2, 330, 735 - i * 14, t, 10)
    line(2, 330, 645, '(c) 2026 Journal of Demo Science', 8)

    n = 2
    page_ids = [4 + 2 * i for i in range(n)]
    kids = ' '.join('%d 0 R' % i for i in page_ids)
    objs = {
        1: b'<< /Type /Catalog /Pages 2 0 R >>',
        2: ('<< /Type /Pages /Count %d /Kids [%s] >>' % (n, kids)).encode(),
        3: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    }
    for pid in page_ids:
        cid = pid + 1
        objs[pid] = ('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
                     '/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>' % cid).encode()
        parts = []
        pg_no = (pid - 2) // 2          # page_ids[i] = 4+2i -> 页号 i+1
        for (pg, x, y, size, text) in L:
            if pg != pg_no:
                continue
            parts.append('BT /F1 %.1f Tf %.0f %.0f Td (%s) Tj ET'
                         % (size, x, y, esc(text)))
        stream = '\n'.join(parts).encode('latin-1', 'replace')
        objs[cid] = ('<< /Length %d >>\nstream\n' % len(stream)).encode() \
            + stream + b'\nendstream'
    out = bytearray(b'%PDF-1.4\n')
    offsets = {}
    for k in sorted(objs):
        offsets[k] = len(out)
        out += ('%d 0 obj\n' % k).encode() + objs[k] + b'\nendobj\n'
    xref = len(out)
    mx = max(objs) + 1
    out += ('xref\n0 %d\n' % mx).encode() + b'0000000000 65535 f \n'
    for k in range(1, mx):
        out += ('%010d 00000 n \n' % offsets.get(k, 0)).encode()
    out += ('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n'
            % (mx, xref)).encode()
    return bytes(out)


CASE = {
    'case_id': 'demo-pdfparse-001',
    'task': 'pdf_structured_parsing',
    'output_contract': {
        'result.json': ['case_id', 'task', 'status', 'document', 'sections',
                        'paragraphs', 'tables', 'formulas', 'ocr_notes',
                        'extraction_rules', 'parse_measured', 'verbatim_check',
                        'deliverables', 'reconciliation', 'gaps',
                        'uncertainty_notes', 'changes'],
        'artifacts': ['blocks.csv', 'paragraphs.csv', 'sections.csv',
                      'tables.csv', 'formulas.csv', 'removed.csv',
                      'verbatim.csv', 'reconciliation.csv'],
    },
}


def main():
    outd = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd08_demo_')
    os.makedirs(outd, exist_ok=True)
    pdf_path = os.path.join(outd, 'demo.pdf')
    with open(pdf_path, 'wb') as fh:
        fh.write(minimal_two_col_pdf())
    with open(os.path.join(outd, 'case.json'), 'w', encoding='utf-8') as fh:
        json.dump(CASE, fh, ensure_ascii=False, indent=1)
    print('demo input ready: %s' % outd)
    print('  pdf   : %s' % pdf_path)
    print('  case  : %s' % os.path.join(outd, 'case.json'))
    print()
    print('# 全链路冒烟（三条命令，产物同目录）：')
    print('python3 "%s/scripts/pdf_layout_parse.py" %s --out %s --cols auto'
          % (os.path.dirname(HERE), pdf_path, outd))
    print('python3 "%s/scripts/verbatim_verify.py" %s %s --out %s'
          % (os.path.dirname(HERE), pdf_path,
             os.path.join(outd, 'paragraphs.csv'), outd))
    print('python3 "%s/scripts/reconcile.py" %s --out %s'
          % (os.path.dirname(HERE), os.path.join(outd, 'counts.json'), outd))
    print()
    print('# 预期（本生成器与解析器同源，判据应全部真实触发）：')
    print('  pages=2 layout=2-column；页眉页脚 4 条进 removed.csv；')
    print('  tables>=1（多空格网格）；formulas>=1（行尾 (1)）；')
    print('  verbatim 全 exact；reconcile ALL PASS。')
    print('  （示意数据，非任何正式案例答案）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
