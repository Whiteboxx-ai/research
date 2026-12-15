"""Build source-only arXiv archives with benchmark materials under anc/."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "README.md",
    "check.py",
    "questions.json",
    "scores.csv",
    "source-hints.json",
    "request-settings.json",
    "second-bank-questions.json",
    "second-bank-scores.csv",
    "second-bank-settings.json",
)


def main():
    output = ROOT / "build"
    output.mkdir(exist_ok=True)
    for paper in ("web-search", "specialized-search"):
        source = ROOT / paper / "main.tex"
        assert "Gautam Mehra" in source.read_text()
        destination = output / f"{paper}-arxiv.zip"
        with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(source, "main.tex")
            for name in FILES:
                archive.write(ROOT / "benchmark" / name, f"anc/{name}")
        with ZipFile(destination) as archive:
            assert archive.testzip() is None
        print(destination)


if __name__ == "__main__":
    main()
