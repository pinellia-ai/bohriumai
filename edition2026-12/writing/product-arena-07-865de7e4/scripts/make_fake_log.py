#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构造真实格式的 pdflatex .log 片段，用于验证 build_verify.py 的根因分类器。

这些是 pdflatex 实际输出的文本格式（含文件栈、! 错误行、l.N 行号行），
用于在**无 TeX 环境**下仍能真实检验解析逻辑是否正确。
明确标注：这是解析器测试夹具，不是真实编译产物。
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))

LOG = r"""This is pdfTeX, Version 3.141592653-2.6-1.40.25 (TeX Live 2023) (preloaded format=pdflatex)
 restricted \write18 enabled.
entering extended mode
(./main.tex
LaTeX2e <2023-11-01> patch level 1
(/usr/local/texlive/2023/texmf-dist/tex/latex/base/article.cls
Document Class: article 2023/05/17 v1.4n Standard LaTeX document class
) (./sections/intro.tex

! Undefined control sequence.
l.6 Surface coating is a \includegraphics
                                          route.
! LaTeX Error: Environment equation undefined.

See the LaTeX Manual for explanation.
Type  H <return>  for immediate help.
 ...

l.12 \begin{equation}

! Missing $ inserted.
<inserted text>
                $
<to be read again>
                   \alpha
l.18 The value \alpha
                      is significant.

! File `figures/retention.pdf' not found.

See the LaTeX Manual for explanation.
 ...

l.30 ...graphics[width=0.6\textwidth]{figures/retention.pdf}

! Emergency stop.
<*> main.tex

!  ==> Fatal error occurred, no output PDF file produced!
"""

LOG_WARN = r"""This is pdfTeX, Version 3.141592653-2.6-1.40.25 (TeX Live 2023)
(./main.tex
(./sections/results.tex)
Overfull \hbox (12.4pt too wide) in paragraph at lines 22--25
[]\OT1/cmr/m/n/10.95 Some very long un-breakable content here

Underfull \hbox (badness 10000) in paragraph at lines 30--31

LaTeX Warning: Reference `eq:retention' on page 1 undefined on input line 8.

LaTeX Warning: Citation `ghost2099' on page 1 undefined on input line 6.

LaTeX Warning: There were undefined references.

LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.

Package hyperref Warning: Token not allowed in a PDF string on input line 3.

Output written on main.pdf (3 pages, 45123 bytes).
"""

if __name__ == '__main__':
    d = os.path.join(HERE, 'logfixture')
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'errors.log'), 'w', encoding='utf-8').write(LOG)
    open(os.path.join(d, 'warnings.log'), 'w', encoding='utf-8').write(LOG_WARN)
    print('log fixtures written (解析器测试夹具，非真实编译产物)')
