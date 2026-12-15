# Official statistics and AI research

| Document | Manuscript | Source |
| --- | --- | --- |
| [Is Web Search Enough for Official Statistics?](https://doi.org/10.5281/zenodo.25233612) | [PDF](web-search/main.pdf) | [LaTeX](web-search/main.tex) |
| [Where Does Specialized Search Help?](https://doi.org/10.5281/zenodo.25233663) | [PDF](specialized-search/main.pdf) | [LaTeX](specialized-search/main.tex) |
| Before an AI Answer Becomes a Business Decision | [PDF](whitepaper/main.pdf) | [LaTeX](whitepaper/main.tex) |

The first two folders contain original empirical papers. The [benchmark materials](benchmark/README.md) contain the two question banks, their publisher keys, case-level grades, request settings, 540 scored attempt receipts, and the base code for the answering and grading runs. The third folder contains the whitepaper for corporate readers.

Gautam Mehra authored both research papers. Zenodo hosts them as open preprints under CC BY 4.0. The supporting dataset is available under CC BY 4.0 at [10.5281/zenodo.25233080](https://doi.org/10.5281/zenodo.25233080). The papers share a benchmark in part and have different research questions. The buyer whitepaper links to both preprints.

## Verify and build

With Python 3 and Tectonic installed, run:

    python3 benchmark/check.py
    tectonic -X compile web-search/main.tex --outdir web-search
    tectonic -X compile specialized-search/main.tex --outdir specialized-search
    tectonic -X compile whitepaper/main.tex --outdir whitepaper
    python3 benchmark/package_arxiv.py

The LaTeX papers use standard article packages and manual bibliographies. Each source file is self-contained. The packaging script creates one source archive per paper under build/, with benchmark materials in the arXiv ancillary directory. The receipt archive preserves final answers, tool calls and results, timings, usage, and grader records with credentials and sensitive transport fields removed. See the benchmark README for an offline inspection command and the dependencies for a live rerun.

[arXiv submission guidance](https://info.arxiv.org/help/submit/index.html) · [arXiv license options](https://info.arxiv.org/help/license/index.html)
