#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 product-arena-07-865de7e4（写作13 LaTeX 写作与编译）本地演示工程。

good/  干净可编译工程（main.tex + sections/ + refs.bib + figures/）
bad/   注入多类错误：未闭合环境、未定义标签、孤儿引用键、缺宏包、
       缺依赖文件、数学模式错误、表格列数不符、宏包顺序错
演示数据，非正式案例答案。
"""
import os
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))

MAIN_GOOD = r"""\documentclass[11pt]{article}
\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{geometry}
\usepackage{hyperref}
\usepackage{cleveref}
\title{Air Stability of P2-type Sodium Layered Oxides}
\author{A. Researcher}
\begin{document}
\maketitle
\begin{abstract}
We evaluate alumina coating for air stability of P2-type Na0.67MnO2 cathodes.
\end{abstract}
\input{sections/intro.tex}
\input{sections/results.tex}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""

INTRO_GOOD = r"""
\section{Introduction}
\label{sec:intro}
Sodium layered oxides degrade in humid air~\cite{zhang2021}.
Surface coating is a protection route~\cite{chen2023}.
As shown in \cref{sec:results}, coating improves retention.
"""

RESULTS_GOOD = r"""
\section{Results}
\label{sec:results}
Capacity retention is given by \cref{eq:retention}.
\begin{equation}
\label{eq:retention}
R = \frac{C_{\mathrm{after}}}{C_{\mathrm{initial}}} \times 100\%
\end{equation}
\begin{table}[ht]
\centering
\caption{Measured metrics.}
\label{tab:metrics}
\begin{tabular}{lcc}
\toprule
Sample & Retention & Initial capacity \\
\midrule
A & 88.0 & 142.5 \\
B & 94.0 & 138.2 \\
\bottomrule
\end{tabular}
\end{table}
See \cref{tab:metrics} and \cref{fig:retention}.
\begin{figure}[ht]
\centering
\includegraphics[width=0.6\textwidth]{figures/retention.pdf}
\caption{Retention comparison.}
\label{fig:retention}
\end{figure}
Phase transitions are reported in~\cite{kumar2022}.
"""

REFS_GOOD = r"""
@article{zhang2021,
  author = {Zhang, L. and Wang, H.},
  title = {Air stability of P2 type sodium layered oxides},
  journal = {Journal of Power Sources},
  year = {2021}, volume = {495}, pages = {229--238}
}
@article{chen2023,
  author = {Chen, Y. and Liu, M.},
  title = {Atomic layer deposition alumina coating for cathode protection},
  journal = {ACS Applied Materials},
  year = {2023}, volume = {15}, pages = {1120--1131}
}
@article{kumar2022,
  author = {Kumar, R. and Singh, P.},
  title = {Humidity induced phase transition in layered oxides},
  journal = {Solid State Ionics},
  year = {2022}, volume = {378}, pages = {115--124}
}
"""


def minimal_pdf(path, text='demo'):
    """纯标准库写一个合法单页 PDF（供 includegraphics 依赖存在性检查）。"""
    objs = []
    objs.append(b'<< /Type /Catalog /Pages 2 0 R >>')
    objs.append(b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>')
    objs.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] '
                b'/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>')
    stream = f'BT /F1 12 Tf 20 50 Td ({text}) Tj ET'.encode()
    objs.append(b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream')
    objs.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    out = bytearray(b'%PDF-1.4\n')
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f'{i} 0 obj\n'.encode() + o + b'\nendobj\n'
    xref = len(out)
    out += f'xref\n0 {len(objs)+1}\n'.encode()
    out += b'0000000000 65535 f \n'
    for off in offsets:
        out += f'{off:010d} 00000 n \n'.encode()
    out += (f'trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n').encode()
    open(path, 'wb').write(bytes(out))


def build(root, main, intro, results, refs, graphics=True):
    os.makedirs(os.path.join(root, 'sections'), exist_ok=True)
    os.makedirs(os.path.join(root, 'figures'), exist_ok=True)
    open(os.path.join(root, 'main.tex'), 'w', encoding='utf-8').write(main)
    open(os.path.join(root, 'sections', 'intro.tex'), 'w', encoding='utf-8').write(intro)
    open(os.path.join(root, 'sections', 'results.tex'), 'w', encoding='utf-8').write(results)
    open(os.path.join(root, 'refs.bib'), 'w', encoding='utf-8').write(refs)
    if graphics:
        minimal_pdf(os.path.join(root, 'figures', 'retention.pdf'), 'Retention')


good = os.path.join(HERE, 'good')
build(good, MAIN_GOOD, INTRO_GOOD, RESULTS_GOOD, REFS_GOOD)

# ---- 坏工程：注入多类错误 ----
bad = os.path.join(HERE, 'bad')
main_bad = MAIN_GOOD.replace('\\usepackage{graphicx}\n', '')          # T06 缺 graphicx
main_bad = main_bad.replace('\\usepackage{hyperref}\n\\usepackage{cleveref}\n',
                            '\\usepackage{cleveref}\n\\usepackage{hyperref}\n')  # T07 顺序
main_bad = main_bad.replace('\\input{sections/results.tex}',
                            '\\input{sections/results.tex}\n\\input{sections/missing.tex}')  # T08
intro_bad = INTRO_GOOD.replace('\\label{sec:intro}', '\\label{sec:intro}\n\\label{sec:intro}')  # T04 重号
intro_bad = intro_bad.replace('\\cref{sec:results}', '\\cref{sec:nonexistent}')   # T04 未定义
intro_bad = intro_bad.replace('~\\cite{chen2023}', '~\\cite{ghost2099}')          # T05 孤儿键
results_bad = RESULTS_GOOD.replace('\\end{equation}', '')                          # T01 未闭合
results_bad = results_bad.replace('A & 88.0 & 142.5 \\\\', 'A & 88.0 \\\\')       # T10 列数
results_bad = results_bad.replace('\\times 100\\%', '\\times 100\\% \n\n')         # T02 数学内空行
refs_bad = REFS_GOOD + '\n@article{unused2010,\n author={Doe, J.},\n title={Unrelated},\n journal={X},\n year={2010}\n}\n'
build(bad, main_bad, intro_bad, results_bad, refs_bad, graphics=False)  # T08 图缺失

print('demo written: good/ (clean) + bad/ (8 类注入错误)')
