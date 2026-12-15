# Official statistics and AI research

| Document | Manuscript | Source |
| --- | --- | --- |
| Is Web Search Enough for Official Statistics? | [PDF](web-search/main.pdf) | [LaTeX](web-search/main.tex) |
| Where Does Specialized Search Help? | [PDF](specialized-search/main.pdf) | [LaTeX](specialized-search/main.tex) |
| Before an AI Answer Becomes a Business Decision | [PDF](whitepaper/main.pdf) | [LaTeX](whitepaper/main.tex) |

The first two folders contain original empirical papers. The [benchmark materials](benchmark/README.md) contain the two question banks, their publisher keys, case-level grades, request settings, and a check that reproduces the headline counts. The third folder contains the whitepaper for corporate readers.

The manuscripts are author-review copies. arXiv submission requires confirmed author metadata, account access, and the selected distribution license. The papers share a benchmark in part and have different research questions. The buyer whitepaper cites the technical manuscripts by title until public identifiers are available.

## Verify and build

With Python 3 and Tectonic installed, run:

    python3 benchmark/check.py
    tectonic -X compile web-search/main.tex --outdir web-search
    tectonic -X compile specialized-search/main.tex --outdir specialized-search
    tectonic -X compile whitepaper/main.tex --outdir whitepaper

The LaTeX papers use standard article packages and manual bibliographies. Each source file is self-contained. Ancillary materials can accompany the papers or be distributed through a repository release. The repository omits raw tool transcripts, credentials, and cloud request IDs.

[arXiv submission guidance](https://info.arxiv.org/help/submit/index.html) · [arXiv license options](https://info.arxiv.org/help/license/index.html)
