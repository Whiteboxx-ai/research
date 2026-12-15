"""Export sanitized scored receipts for both papers from the study workspace."""

import argparse
import ast
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SECRET_FIELDS = {
    "authorization", "api_key", "apikey", "access_token", "refresh_token",
    "password", "private_key", "cookie", "set_cookie", "headers",
    "request_id", "client_request_id", "provider_request_id", "job_id",
    "previous_response_id", "user_id", "workspace_id", "organization_id",
}
PATTERNS = (
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_.+/=-]{12,}"), "Bearer [redacted]"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{15,}|AIza[A-Za-z0-9_-]{30,}|gsk_[A-Za-z0-9_-]{15,}|gh[pousr]_[A-Za-z0-9]{20,}|ya29\.[A-Za-z0-9_-]+|AKIA[0-9A-Z]{16})\b"), "[redacted token]"),
    (re.compile(r"(?i)([?&](?:api[_-]?key|key|token|access_token|signature|x-goog-signature)=)[^&#\s\"']+"), r"\1[redacted]"),
    (re.compile(r"/(?:Users/[^/]+|private/tmp)/[^ \t\r\n\"'<>]+"), "[local path]"),
    (re.compile(r"\b(?:resp|req|chatcmpl|fc|ws|rs)_[a-f0-9]{24,}\b"), "[provider ID]"),
)


def scrub(value):
    if isinstance(value, str):
        for pattern, replacement in PATTERNS:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, dict):
        return {
            key: "[redacted]" if key.lower().replace("-", "_") in SECRET_FIELDS else scrub(item)
            for key, item in value.items()
        }
    return value


def read(path):
    return json.loads(path.read_text())


def export_records(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as archive:
            for record in records:
                archive.write((json.dumps(scrub(record), ensure_ascii=False) + "\n").encode())


def collect(study):
    source = study / "private"
    primary = read(ROOT / "questions.json")
    secondary = read(ROOT / "second-bank-questions.json")
    for arm in ("sol_web", "sol_hint", "sol_whiteboxx", "hosted_web", "parallel", "parallel_lake"):
        def receipt(case):
            if arm == "sol_whiteboxx":
                return source / "whiteboxx-retest-v2-runs" / f"{case}-whiteboxx.json"
            if arm in ("sol_web", "sol_hint"):
                old = "web" if arm == "sol_web" else "assisted_web"
                return source / "full-eval-v1-runs" / f"{case}-{old}.json"
            return source / "matched-astra-direct-v1" / case / f"{arm}.answer.json"
        export_records(
            ROOT / "receipts/primary" / f"{arm}.jsonl.gz",
            ({"case": case, "setup": arm, **read(receipt(case))} for case in sorted(primary)),
        )
    for arm in ("hosted_web", "parallel", "parallel_lake"):
        export_records(
            ROOT / "receipts/second-bank" / f"{arm}.jsonl.gz",
            ({"case": case, "setup": arm, **read(source / "astra63-full-scored-v1" / f"{case}-{arm}.answer.json")}
             for case in sorted(secondary)),
        )
    for label, folder in {
        "original-sol": source / "full-eval-v1-grade-final",
        "sol-lake": source / "whiteboxx-retest-v2-grades",
        "matched": source / "matched-astra-direct-v1/grades",
        "second-bank": source / "astra63-full-scored-v1/grading",
    }.items():
        records = [{"kind": "grades", "file": "joined.json", "data": read(folder / "joined.json")}]
        if (audit := folder / "decision-audit.json").exists():
            records.append({"kind": "audit", "file": audit.name, "data": read(audit)})
        records.extend({"kind": "grader_receipt", "file": path.name, "data": read(path)}
                       for path in sorted(folder.glob("[0-9]*.json")))
        export_records(ROOT / "receipts/grading" / f"{label}.jsonl.gz", records)
    notes = ROOT / "harness/methods"
    notes.mkdir(parents=True, exist_ok=True)
    for name in (
        "full-eval-protocol.md", "matched-astra-protocol.md", "astra63-full-study-protocol.md",
        "citation-rubric.md", "full-eval-results.md", "matched-astra-results.md",
        "whiteboxx-retest-results.md", "astra63-full-study-results.md",
    ):
        (notes / name).write_text(scrub((study / name).read_text()))


def copy_harness(study):
    pending = [
        "full_evaluation", "whiteboxx_retest_launcher", "matched_astra", "astra63_full_study",
        "score_full_eval", "grade_whiteboxx_retest", "grade_matched_astra", "grade_astra63_full_study",
    ]
    seen = set()
    destination = ROOT / "harness"
    destination.mkdir(exist_ok=True)
    while pending:
        name = pending.pop()
        source = study / f"{name}.py"
        if name in seen or not source.is_file():
            continue
        seen.add(name)
        code = source.read_text()
        (destination / source.name).write_text(code)
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.Import):
                pending.extend(item.name.split(".")[0] for item in node.names)
            if isinstance(node, ast.ImportFrom) and node.module:
                pending.append(node.module.split(".")[0])
    return seen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    args = parser.parse_args()
    collect(args.study)
    print("Archived 540 scored attempts and four grading series.")
    print("Copied", len(copy_harness(args.study)), "harness modules.")


if __name__ == "__main__":
    main()
