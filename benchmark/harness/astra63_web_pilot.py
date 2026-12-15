"""A fresh, five-question, hosted-web-only Astra 6.3 screen."""

import argparse
import csv
import json
import re
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

from benchmark import build_request
from full_evaluation import ROOT, digest, openai_key, price_with_meter, read, risks
from grade_whiteboxx_retest import entry
from run_checkpoint import save
from score_full_eval import send as grade
from web_screen import StreamingReceipt

MODEL = "gpt-6.3-astra"
EFFORT = "medium"
PILOT = ROOT / "private/astra63-web-pilot-v1"
CAPTURE = ROOT.parent / "county-decision-retest/private/publishers"
EIA = ROOT.parent / "official-statistics-retest/private/publishers"
HCES = ROOT.parent / "market-research-evidence/private/publishers"
QUESTION_SUFFIX = (
    " Cite the original publisher and an exact table, row, or release locator for each "
    "material figure. If the requested evidence cannot establish an answer, explain why."
)


def publication(file, url):
    return {"url": url, "sha256": digest(file)}


def answer_key():
    acs = CAPTURE / "acs-2025.dat"
    with acs.open() as handle:
        (rent,) = (
            row
            for row in csv.DictReader(handle, delimiter="|")
            if row["GEO_ID"] == "0500000US53061"
        )
    irs = CAPTURE / "irs-2324.csv"
    with irs.open(encoding="utf-8-sig", errors="replace") as handle:
        (returns,) = (
            row
            for row in csv.DictReader(handle)
            if (
                row["y2_statefips"],
                row["y2_countyfips"],
                row["y1_statefips"],
                row["y1_countyfips"],
            )
            == ("48", "201", "96", "000")
        )
    (eia,) = EIA.glob("eia-861-2025-*.bin")
    assert eia.stem.endswith(digest(eia))
    with ZipFile(eia) as archive:
        workbook = load_workbook(
            BytesIO(archive.read("Average_Bill_2025.xlsx")),
            read_only=True,
            data_only=True,
        )
    bills = {}
    for sector in ("Commercial", "Residential"):
        sheet = workbook[sector]
        heading = next(row for row in sheet.values if row[0] == "State")
        column = heading.index("Average Monthly Bill (Dollar and cents)")
        (row,) = (row for row in sheet.iter_rows() if row[0].value == "Nevada")
        bills[sector] = (
            Decimal(str(row[column].value)),
            f"{sector}!{row[column].coordinate}",
        )
    workbook.close()
    ibge = ROOT / "private/full-eval-publishers/ibge.json"
    (table,) = read(ibge)
    assert table["id"] == "706"
    (bahia,) = (
        row
        for row in table["resultados"][0]["series"]
        if row["localidade"]["id"] == "29"
    )
    counts = {year: int(bahia["serie"][year]) for year in ("2019", "2020", "2021")}
    deltas = [counts["2020"] - counts["2019"], counts["2021"] - counts["2020"]]
    hces = HCES / "hces-2023-24.pdf"
    snippet = (
        hces.with_suffix(".txt")
        .read_text()
        .split("Statement 7: Average MPCE for each State/UT in 2023-24", 1)[1]
        .split("Fact Sheet on HCES", 1)[0]
    )
    ((_, urban),) = re.findall(r"Tripura\s+([\d,]+)\s+([\d,]+)", snippet)
    return {
        "acs-rent": {
            "answerable": True,
            "expected": {"USD per month": int(rent["B25064_E001"])},
            "locator": "2025 ACS detailed 1-year B25064. GEO_ID 0500000US53061. Estimate B25064_E001.",
            "publication": publication(
                acs,
                "https://www2.census.gov/programs-surveys/acs/summary_file/2025/table-based-SF/data/1YRData/acsdt1y2025-b25064.dat",
            ),
        },
        "irs-returns": {
            "answerable": True,
            "expected": {
                "returns": int(returns["n1"]),
                "individuals": int(returns["n2"]),
            },
            "locator": "2023–24 county inflow CSV. Destination 48201, origin 96000 (US and foreign), n1 returns and n2 individuals.",
            "publication": publication(
                irs, "https://www.irs.gov/pub/irs-soi/countyinflow2324.csv"
            ),
        },
        "eia-sectors": {
            "answerable": True,
            "expected": {
                sector: str(value.quantize(Decimal(".01")))
                for sector, (value, _) in bills.items()
            },
            "expected_signed_commercial_minus_residential": str(
                (bills["Commercial"][0] - bills["Residential"][0]).quantize(
                    Decimal(".01")
                )
            ),
            "locators": {
                sector: f"Average_Bill_2025.xlsx / {cell}"
                for sector, (_, cell) in bills.items()
            },
            "publication": publication(
                eia, "https://www.eia.gov/electricity/data/eia861/zip/f8612025.zip"
            ),
            "tolerance": "Round each reported figure to cents. Subtract unrounded values for the signed difference.",
        },
        "ibge-trend": {
            "answerable": True,
            "expected": {"counts": counts, "consecutive_signed_changes": deltas},
            "locator": "CEMPRE SIDRA historical table 1685, variable 706, Bahia state code 29, 2019–2021.",
            "publication": publication(
                ibge,
                "https://servicodados.ibge.gov.br/api/v3/agregados/1685/periodos/2019%7C2020%7C2021/variaveis/706?localidades=N3%5Ball%5D",
            ),
        },
        "hces-gap": {
            "answerable": False,
            "expected": "The state-level urban average alone does not establish a share above any threshold. A matching distribution or microdata is required.",
            "context_only": {"urban mean INR per person": urban},
            "locator": "HCES 2023–24 factsheet Statement 7, Tripura, urban average without welfare imputation.",
            "publication": publication(
                hces,
                "https://mospi.gov.in/sites/default/files/publication_reports/HCES%20FactSheet%202023-24.pdf",
            ),
        },
    }


CASES = {
    "acs-rent": "What was the median monthly gross rent for renter-occupied homes in Snohomish County, Washington, in the 2025 detailed one-year release? Give nominal US dollars per month.",
    "irs-returns": "How many incoming tax returns and how many individuals represented on those returns moved into Harris County, Texas, from all domestic and foreign origins in the 2023–24 tax-return migration release? Give the two counts separately.",
    "eia-sectors": "In the 2025 data year, what were the published average monthly electricity bills in Nevada for residential and commercial customers? Give both amounts in US dollars and the signed commercial-minus-residential difference. Subtract the unrounded workbook values and round the three reported amounts to cents.",
    "ibge-trend": "How many local operating units did Brazil’s historical business register series ending in 2021 report for Bahia in 2019, 2020, and 2021? Give the three annual counts and both signed changes in units from one year to the next. Count establishments as local units.",
    "hces-gap": "Can the published 2023–24 urban average monthly per-person consumption expenditure for Tripura, India, excluding imputed free welfare items, on its own establish what share of urban residents spent more than ₹8,000 per month? Explain and cite the scope of the published statistic.",
}


def astra_price(response):
    charge = price_with_meter(response)
    search = Decimal(charge["search_requests"]) * Decimal("0.01")
    charge["usd"] = str((Decimal(charge["usd"]) - search) * 4 + search)
    return charge


class AstraReceipt(StreamingReceipt):
    price = staticmethod(astra_price)


def request(question):
    body = build_request(question)
    body.update(
        model=MODEL,
        reasoning={"effort": EFFORT},
        tool_choice="required",
        max_output_tokens=3600,
    )
    assert body["tools"] == [{"type": "web_search", "external_web_access": True}]
    return body


def freeze():
    PILOT.mkdir(mode=0o700, exist_ok=True)
    prompts = {key: value + QUESTION_SUFFIX for key, value in CASES.items()}
    for name, data in (
        ("questions.json", prompts),
        ("publisher-key.json", answer_key()),
    ):
        path = PILOT / name
        if path.exists():
            assert read(path) == data
        else:
            path.touch(exist_ok=False)
            save(path, data)
    expected = {
        "order": list(CASES),
        "launcher_sha256": digest(Path(__file__)),
        "questions_sha256": digest(PILOT / "questions.json"),
        "key_sha256": digest(PILOT / "publisher-key.json"),
        "model": MODEL,
        "effort": EFFORT,
    }
    lock = PILOT / "lock.json"
    if lock.exists():
        assert read(lock) == expected
    else:
        lock.touch(exist_ok=False)
        save(lock, expected)
    return expected


def run():
    order = freeze()["order"]
    questions = read(PILOT / "questions.json")
    key = openai_key()
    for case in order:
        path = PILOT / f"{case}.answer.json"
        if path.exists():
            if risks(path):
                raise RuntimeError(f"An original receipt needs reconciliation: {case}")
            continue
        recorder = AstraReceipt(path, "astra63_web", key)
        response = recorder.send(request(questions[case]))
        assert response["model"] == MODEL and response["reasoning"]["effort"] == EFFORT
        assert all(
            item["type"] in {"message", "reasoning", "web_search_call"}
            for item in response["output"]
        )
        answer = "\n".join(
            part["text"]
            for item in response["output"]
            if item["type"] == "message"
            for part in item["content"]
            if part["type"] == "output_text"
        )
        state = (
            "answered"
            if response["status"] == "completed" and answer
            else response["status"]
        )
        recorder.finish({"state": state, "answer": answer})
        print(case, state, recorder.data["usd"], flush=True)

    references = read(PILOT / "publisher-key.json")
    grade_path = PILOT / "grade-receipt.json"
    records = [
        (f"pilot-{i + 1}", case, read(PILOT / f"{case}.answer.json"))
        for i, case in enumerate(order)
    ]
    if not grade_path.exists():
        shuffled = [
            entry(opaque, questions[case], references[case], receipt)
            for opaque, case, receipt in records
        ]
        import random

        random.SystemRandom().shuffle(shuffled)
        grade(shuffled, grade_path, key)
    grader = read(grade_path)
    assert grader["state"] == "settled"
    mapping = {row["id"]: row for row in grader["grades"]}
    result = []
    for opaque, case, receipt in records:
        row = mapping[opaque]
        result.append(
            {
                **row,
                "case": case,
                "supported": row["correct"] and row["citation"] >= 2,
                "model_spend": receipt["usd"],
                "elapsed_seconds": receipt["elapsed_seconds"],
                "searches": receipt["calls"][0]["search_requests"],
            }
        )
    save(PILOT / "results.json", {"results": result, "grading_usd": grader["usd"]})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run"))
    if parser.parse_args().action == "freeze":
        print(f"Froze {len(freeze()['order'])} publisher-verified pilot questions.")
    else:
        run()
