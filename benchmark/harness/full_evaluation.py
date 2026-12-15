"""Collect the frozen 60-question evaluation with the pilot's receipt transport."""

import argparse
import json
import os
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal
from functools import partial
from pathlib import Path

from benchmark import SOURCES, request_for, run_attempt
from run_checkpoint import (
    Reader,
    bill,
    digest,
    live_lake,
    openai_key,
    reader_meter,
    save,
)
from web_screen import StreamingReceipt

ROOT = Path(__file__).resolve().parent
BANK = ROOT / "private/full-eval-v1-bank"
CASES = BANK / "cases.json"
KEY = BANK / "publisher-key.json"
LOCK = BANK / "lock.json"
RUNS = ROOT / "private/full-eval-v1-runs"
REVISION = "5f82b275f2f4955643eff06388147eeab2bd2053"
EXTRA_SOURCES = {
    "ibge": (
        "Brazilian IBGE Cadastro Central de Empresas (CEMPRE)",
        "br_cempre_business_local_economy",
    ),
    "fr": ("France’s RappelConso V2 recall register", "fr_rappelconso_recalls"),
    "hces": (
        "India’s MoSPI Household Consumption Expenditure Survey (HCES)",
        "mospi_hces_2023_24",
    ),
}
SOURCES.update(EXTRA_SOURCES)
MARKETS = {
    "ibge": "BR",
    "fr": "FR",
    "hces": "IN",
    "acs": "US",
    "irs": "US",
    "eia": "US",
}
ARMS = ("web", "assisted_web", "whiteboxx")
FILES = (
    Path(__file__),
    ROOT / "benchmark.py",
    ROOT / "web_screen.py",
    ROOT / "run_checkpoint.py",
    ROOT / "full-eval-protocol.md",
    ROOT / "citation-rubric.md",
    ROOT / "score_full_eval.py",
    ROOT.parent / "county-decision-retest/paid_web.py",
    ROOT.parent / "county-decision-retest/web_request.py",
    ROOT.parent / "county-decision-retest/web_request_prospective.py",
    CASES,
)
PINS = (
    "VERIFIED_SOURCES_ASSET_SHA256",
    "PREPARED_AVAILABILITY_MANIFEST_SHA256",
    "PREPARATION_CATALOG_FACTS_SHA256",
)


def read(path):
    return json.loads(path.read_text())


def create_lock():
    from collections import Counter

    cases, key = read(CASES), read(KEY)
    assert len(cases) == 60 and cases.keys() == key.keys()
    assert all(
        n == 2
        for n in Counter(
            (item["source"], key[i]["type"]) for i, item in cases.items()
        ).values()
    )
    order = list(cases)
    random.Random(60260).shuffle(order)
    for item in cases.values():
        plain, hinted, maintained = (request_for(item, arm) for arm in ARMS)
        assert plain["tools"] == hinted["tools"] and len(plain["tools"]) == 1
        assert plain["tools"][0]["type"] == "web_search"
        assert (
            hinted["input"] == maintained["input"] and hinted["input"] != plain["input"]
        )
        assert maintained["tool_choice"] == {"type": "function", "name": "lake_catalog"}
    with LOCK.open("x") as handle:
        json.dump(
            {
                "files": {
                    str(path.relative_to(ROOT.parent)): digest(path) for path in FILES
                },
                "key_sha256": digest(KEY),
                "revision": REVISION,
                "order": order,
                "sources": MARKETS,
                "pins": {name: os.environ[name] for name in PINS},
            },
            handle,
            indent=2,
        )
    print(
        "Frozen 60 questions across six source families, with 180 request slots.",
        flush=True,
    )


class MarketReader(Reader):
    def __init__(self, source, market):
        super().__init__(source, market=market)


def validate():
    lock = read(LOCK)
    for path, expected in lock["files"].items():
        if digest(ROOT.parent / path) != expected:
            raise ValueError(f"Frozen file changed: {path}")
    return lock


def check_product(lock):
    import app
    from app.blocks.sources import warehouse

    backend = Path(app.__file__).resolve().parents[2]
    revision = subprocess.check_output(
        ["git", "-C", backend, "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != lock["revision"] or any(
        os.environ.get(name) != value for name, value in lock["pins"].items()
    ):
        raise RuntimeError("Product checkout or source pins differ from the lock")

    def free(_kind, _request, maximum, send, _actual):
        if maximum != 0:
            raise RuntimeError("Catalog admission must be nonbillable")
        return send()

    with warehouse.without_billable_reads():
        for source, market in MARKETS.items():
            reader = MarketReader(SOURCES[source][1], market)
            result = reader.call("lake_catalog", {"dataset_id": ""}, free)
            if not result.get("tables"):
                raise RuntimeError(f"No scoped tables available for {source}")
            print(f"{source}: {len(result['tables'])} scoped tables", flush=True)


def price_with_meter(response):
    actions = [
        item for item in response.get("output", []) if item["type"] == "web_search_call"
    ]
    missing = [item for item in actions if not (item.get("action") or {}).get("type")]
    if not missing:
        return bill(response)
    count = ((response.get("tool_usage") or {}).get("web_search") or {}).get(
        "num_requests"
    )
    if type(count) is not int or not 0 <= count <= len(actions):
        raise ValueError("A provider meter is required when action details are missing")
    if any(item.get("status") != "completed" for item in missing):
        raise ValueError("The provider marked a search action as incomplete")
    copy = deepcopy(response)
    for item in copy["output"]:
        if item["type"] == "web_search_call" and not (item.get("action") or {}).get(
            "type"
        ):
            item["action"] = {"type": "open_page"}
    usage = bill(copy)
    usage["actions"] = [(item.get("action") or {}).get("type") for item in actions]
    usage["search_request_count_source"] = "provider_meter"
    return usage


class EvaluationReceipt(StreamingReceipt):
    price = staticmethod(price_with_meter)


def reconcile_public():
    cases = read(CASES)
    for path in RUNS.glob("*.json"):
        attempt = read(path)
        arm = attempt["arm"]
        if (
            arm not in ("web", "assisted_web")
            or attempt["state"] != "provider_usage_unknown"
        ):
            continue
        if len(attempt["calls"]) != 1:
            continue
        (call,) = attempt["calls"]
        response = call.get("response")
        if not response or response.get("status") != "completed":
            continue
        if (charge := price_with_meter(response)) and Decimal(charge["usd"]) > Decimal(
            ".65"
        ):
            raise RuntimeError(
                "The retained provider response exceeded the attempt target"
            )
        case = cases[path.stem.removesuffix("-" + arm)]

        def reuse(request, call=call, response=response):
            assert {**request, "stream": True} == call["request"]
            return response

        result = run_attempt(case, arm, reuse)
        with (BANK / (path.stem + "-before-usage-reconciliation.json")).open(
            "x"
        ) as archive:
            json.dump(attempt, archive, indent=2)
        call.update(charge, state="settled", stage="reconciled_from_terminal_response")
        save(path, {**attempt, **result, "usd": charge["usd"]})
        print(
            arm,
            path.name,
            "reconciled from original response",
            charge["usd"],
            flush=True,
        )


def risks(path):
    receipt = read(path)
    return (
        receipt["state"] == "started"
        or any(
            call["state"] not in {"settled", "not_sent"} for call in receipt["calls"]
        )
        or Decimal(receipt.get("usd", "0")) > Decimal(".65")
    )


def collect(lock, arm, limit):
    cases = read(CASES)
    if arm != "web" and not (BANK / "continue.json").is_file():
        raise RuntimeError(
            "Grade the complete plain-web screen before launching other arms"
        )
    if arm != "web" and (
        (stage := read(BANK / "continue.json"))["lock_sha256"] != digest(LOCK)
        or stage["web_supported"] >= 60
    ):
        raise RuntimeError("The frozen plain-web screen did not admit the other arms")
    RUNS.mkdir(mode=0o700, exist_ok=True)
    if any(risks(path) for path in RUNS.glob("*.json")):
        raise RuntimeError(
            "One or more first-attempt receipts need billing reconciliation"
        )
    key = openai_key()
    if not key:
        raise RuntimeError("Missing provider access")

    def run_one(question_id, path):
        item = cases[question_id]
        if arm == "whiteboxx":
            item = {**item, "maintained_first": True}
        receipt = EvaluationReceipt(path, arm, key)
        if arm == "whiteboxx":
            reader = MarketReader(SOURCES[item["source"]][1], MARKETS[item["source"]])
            lake = partial(
                reader.call,
                meter=partial(reader_meter, receipt),
                on_unsent=receipt.record_unsent,
            )
        else:
            lake = None
        result = run_attempt(item, arm, receipt.send, lake=lake)
        receipt.finish(result)
        print(arm, question_id, result["state"], receipt.data["usd"], flush=True)

    pending = [
        (question_id, RUNS / f"{question_id}-{arm}.json")
        for question_id in lock["order"][:limit]
    ]
    pending = [
        (question_id, path) for question_id, path in pending if not path.exists()
    ]
    # Stop taking new work if any active attempt leaves provider usage unresolved.
    width = 1 if arm == "whiteboxx" else 4
    with ThreadPoolExecutor(max_workers=width) as pool:
        for offset in range(0, len(pending), width):
            jobs = [
                pool.submit(run_one, question_id, path)
                for question_id, path in pending[offset : offset + width]
            ]
            for job in jobs:
                job.result()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("freeze", "preflight", "reconcile-public", *ARMS)
    )
    parser.add_argument("--limit", type=int, choices=range(1, 61), default=60)
    args = parser.parse_args()
    if args.command == "freeze":
        create_lock()
        return
    lock = validate()
    if args.command == "preflight":
        check_product(lock)
    elif args.command == "reconcile-public":
        reconcile_public()
    elif args.command == "whiteboxx":
        check_product(lock)
        with live_lake():
            collect(lock, args.command, args.limit)
    else:
        collect(lock, args.command, args.limit)


if __name__ == "__main__":
    main()
