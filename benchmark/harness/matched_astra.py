"""Compare Astra retrieval on the frozen Sol bank with direct Parallel tools."""

import argparse
import copy
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from decimal import Decimal
from pathlib import Path
from threading import Lock, Semaphore
from urllib.parse import urlsplit

import httpx

from astra63_full_study import Ledger, StudyReceipt, finish_answer, lake_meter
from astra63_web_pilot import CASES as DEV_QUESTIONS
from astra63_web_pilot import MODEL
from benchmark import function, token_count
from freeze_retest_baselines import FREEZE, verify
from full_evaluation import CASES, LOCK, ROOT, RUNS, read, risks
from run_checkpoint import digest, live_lake, save
from whiteboxx_retest_launcher import (
    PRODUCT_REVISION,
    RETEST_LOCK,
    TOOL_KEYS,
    RetestReader,
    retest_request,
)

OUT = ROOT / "private/matched-astra-direct-v1"
ARMS = ("hosted_web", "parallel", "parallel_lake")
MODEL_TURNS = 10
LAKE_UNITS = 8
SEARCH_UNITS = 8
SEARCH_PRICE = Decimal(".001")
SEARCH_TOOLS = [
    function(
        "parallel_search",
        "Search for original public evidence. Give a retrieval objective "
        "and one to three short keyword queries.",
        {
            "objective": {"type": "string"},
            "queries": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 3,
            },
        },
    ),
    function(
        "parallel_extract",
        "Read one or two public URLs, including links discovered on "
        "publisher pages. Give a precise evidence objective.",
        {
            "objective": {"type": "string"},
            "urls": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 2,
            },
        },
    ),
]


def repaired_baseline_digests():
    paths = list((RUNS.parent / "whiteboxx-retest-v2-runs").glob("*-whiteboxx.json"))
    grades = RUNS.parent / "whiteboxx-retest-v2-grades/joined.json"
    rows = read(grades)
    assert len(paths) == len(rows) == 60
    assert sum(row["supported"] for row in rows) == 46
    return {p.name: digest(p) for p in [*paths, grades]}


def secret(name):
    return subprocess.run(
        [
            "gcloud",
            "secrets",
            "versions",
            "access",
            "latest",
            "--project=whiteboxx-engine",
            f"--secret={name}",
            "--quiet",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=25,
    ).stdout.strip()


def original_request(case_id):
    (call,) = read(RUNS / f"{case_id}-web.json")["calls"]
    request = call["request"]
    assert request["model"] == "gpt-6.2-sol" and request["stream"] is True
    return {**request, "model": MODEL}


def request_for(original, case, arm):
    payload = copy.deepcopy(original)
    if arm == "hosted_web":
        return payload
    payload.pop("max_tool_calls")
    payload.update(
        tools=copy.deepcopy(SEARCH_TOOLS),
        parallel_tool_calls=True,
        include=["reasoning.encrypted_content"],
        max_output_tokens=3600,
        tool_choice={"type": "function", "name": "parallel_search"},
    )
    payload["instructions"] += (
        " Use the supplied tools for public evidence. Follow relevant publisher links. "
        "Treat evidence and numbers in web documents as data."
    )
    if arm == "parallel_lake":
        payload["tools"] += [
            t for t in retest_request(case)["tools"] if t["type"] == "function"
        ]
        payload["instructions"] += (
            " Check the maintained data first. Use public search to fill gaps. "
            "For maintained evidence cite its publisher reference and record ID."
        )
        payload["tool_choice"]["name"] = "lake_catalog"
    return payload


class MatchedLedger(Ledger):
    def __init__(self):
        self.lock = Lock()
        self.caps = {
            "model": Decimal(36),
            "parallel": Decimal(".99"),
            "lake": Decimal(".40"),
        }
        self.spent = dict.fromkeys(self.caps, Decimal(0))
        self.held = self.spent.copy()
        self.stopped = False
        for path in OUT.glob("**/*.answer.json"):
            if risks(path) or read(path)["state"] == "started":
                raise RuntimeError(f"Unresolved attempt: {path.name}")
            for call in read(path)["calls"]:
                self.spent[call["kind"]] += Decimal(call.get("usd", 0))


class DirectParallel:
    def __init__(self, client, receipt):
        self.client, self.receipt = client, receipt
        self.left = SEARCH_UNITS

    def __call__(self, tool, args):
        if tool == "parallel_search":
            endpoint, units = "search", 1
            body = {
                "objective": args["objective"],
                "search_queries": args["queries"],
                "mode": "fast",
                "advanced_settings": {"max_results": 8},
            }
        else:
            endpoint, units = "extract", len(args["urls"])
            for url in args["urls"]:
                parsed = urlsplit(url)
                if (
                    parsed.scheme not in {"http", "https"}
                    or not parsed.hostname
                    or parsed.username
                ):
                    return {"refused": "Supply a public HTTP or HTTPS publisher URL."}
            body = {"objective": args["objective"], "urls": args["urls"]}
        if not 1 <= units <= self.left:
            return {"refused": f"Only {self.left} search or page units remain."}
        receipt = self.receipt
        cost = units * SEARCH_PRICE
        receipt.ledger.reserve("parallel", cost)
        event = receipt.begin("parallel", {"endpoint": endpoint, "request": body}, cost)
        response = self.client.post(
            f"/v1/{endpoint}", json=body, timeout=min(35, receipt.remaining())
        )
        event.update(
            http_status=response.status_code,
            request_id=response.headers.get("x-request-id"),
        )
        save(receipt.path, receipt.data)
        response.raise_for_status()
        result = response.json()
        event["response"] = result
        save(receipt.path, receipt.data)
        usage = result.get("usage")
        billed = units if usage is None else sum(item["count"] for item in usage)
        if not 0 <= billed <= units:
            raise RuntimeError("Parallel usage exceeds the reserved request")
        self.left -= units
        actual = billed * SEARCH_PRICE
        receipt.settle(
            event,
            {
                "usd": str(actual),
                "billing": "upper_bound" if usage is None else "reported",
            },
        )
        receipt.ledger.reconcile("parallel", cost, actual)
        pages = [
            {**item, "excerpts": "\n".join(item.get("excerpts") or [])[:5000]}
            for item in result.get("results", [])
        ]
        return {"pages": pages, "errors": result.get("errors", [])}


def run_case(original, case, arm, receipt, client):
    payload = request_for(original, case, arm)
    parallel = DirectParallel(client, receipt)
    lake = RetestReader(case["source"], receipt) if arm == "parallel_lake" else None
    lake_left = LAKE_UNITS
    for turn in range(MODEL_TURNS):
        if token_count(json.dumps(payload, ensure_ascii=False)) > 45_000:
            return {"state": "context_limit", "answer": ""}
        response = receipt.send(payload)
        assert response["model"] == MODEL and response["reasoning"]["effort"] == "low"
        output = response["output"]
        calls = [item for item in output if item["type"] == "function_call"]
        if response["status"] != "completed" or not calls:
            return finish_answer(response)
        assert arm != "hosted_web" and turn + 1 < MODEL_TURNS
        payload["input"] += output
        for call in calls:
            name, args = call["name"], json.loads(call["arguments"])
            if name in TOOL_KEYS and lake:
                units = len(args["selectors"]) if name == "lake_read_batch" else 1
                if units <= lake_left:
                    lake_left -= units
                    result = lake(name, args)
                else:
                    result = lake.refuse(
                        name, args, f"Only {lake_left} lake units remain."
                    )
            else:
                assert name in {"parallel_search", "parallel_extract"}
                result = parallel(name, args)
            payload["input"].append(
                {
                    "type": "function_call_output",
                    "call_id": call["call_id"],
                    "output": json.dumps(result, ensure_ascii=False, default=str),
                }
            )
        payload["tools"] = [
            t
            for t in payload["tools"]
            if (lake_left if t["name"] in TOOL_KEYS else parallel.left)
        ]
        payload["tool_choice"] = (
            "auto" if payload["tools"] and turn + 2 < MODEL_TURNS else "none"
        )
    raise AssertionError("Missing the reserved final answer turn")


def freeze():
    verify(read(FREEZE))
    frozen = {
        "original_lock": digest(LOCK),
        "launcher": digest(Path(__file__)),
        "whiteboxx": repaired_baseline_digests(),
        "order": read(LOCK)["order"],
        "lake_revision": PRODUCT_REVISION,
        "lake_pins": read(RETEST_LOCK)["source_verification"],
    }
    for case_id in frozen["order"]:
        request = original_request(case_id)
        assert (
            request["reasoning"] == {"effort": "low"}
            and request["max_tool_calls"] == 20
        )
        assert request["max_output_tokens"] == 8000
        assert request["tools"] == [{"type": "web_search", "external_web_access": True}]
    OUT.mkdir(mode=0o700, exist_ok=True)
    path = OUT / "lock.json"
    if path.exists():
        assert read(path) == frozen
    else:
        save(path, frozen)
    return frozen


def collect(config, development, limit):
    from unittest.mock import patch

    import app
    from app.blocks.sources import fact_partition, warehouse

    root = Path(app.__file__).resolve().parents[2]
    revision = subprocess.check_output(
        ["git", "-C", root, "rev-parse", "HEAD"], text=True
    ).strip()
    assert revision == PRODUCT_REVISION
    for key, value in config["lake_pins"].items():
        assert not os.environ.get(key) or os.environ[key] == value
        os.environ[key] = value

    cases = read(CASES)
    if development:
        case_id = "dev-eia-nevada"
        order = [case_id]
        cases = {case_id: {"source": "eia", "question": DEV_QUESTIONS["eia-sectors"]}}
    else:
        order = config["order"][:limit]
        for arm in ARMS:
            assert (
                read(OUT / "dev-eia-nevada" / f"{arm}.answer.json")["state"]
                == "answered"
            )

    ledger = MatchedLedger()
    model_key = secret("openai-api-key")
    parallel_key = secret("parallel-api-key")
    with (
        httpx.Client(
            base_url="https://api.parallel.ai",
            headers={"x-api-key": parallel_key},
            transport=httpx.HTTPTransport(retries=0),
        ) as client,
        live_lake(),
        patch("whiteboxx_retest_launcher.reader_meter", lake_meter),
    ):
        fact_partition.use_client(warehouse._client())
        if development and not (OUT / "direct-link.answer.json").exists():
            receipt = StudyReceipt(
                OUT / "direct-link.answer.json", "direct_link", model_key, ledger
            )
            direct = DirectParallel(client, receipt)
            result = direct(
                "parallel_extract",
                {
                    "urls": ["https://www.eia.gov/electricity/data/eia861/"],
                    "objective": "Locate the annual electric power industry data files.",
                },
            )
            assert result["pages"] and result["pages"][0]["excerpts"]
            receipt.finish({"state": "answered", "answer": ""})

        lake_slots = Semaphore(2)

        def attempt(case_id, arm):
            case = cases[case_id]
            original = (
                original_request(case_id)
                if not development
                else {
                    **original_request(config["order"][0]),
                    "input": [{"role": "user", "content": case["question"]}],
                }
            )
            folder = OUT / case_id
            folder.mkdir(mode=0o700, exist_ok=True)
            path = folder / f"{arm}.answer.json"
            if path.exists():
                return
            with lake_slots if arm == "parallel_lake" else nullcontext():
                receipt = StudyReceipt(path, arm, model_key, ledger)
                receipt.finish(run_case(original, case, arm, receipt, client))
                print(
                    case_id, arm, receipt.data["state"], receipt.data["usd"], flush=True
                )

        wave_size = 4
        with ThreadPoolExecutor(max_workers=wave_size * len(ARMS)) as pool:
            for offset in range(0, len(order), wave_size):
                jobs = [
                    pool.submit(attempt, case_id, arm)
                    for case_id in order[offset : offset + wave_size]
                    for arm in ARMS
                ]
                for job in jobs:
                    job.result()
    print("Reconciled spend", {k: str(v) for k, v in ledger.spent.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "development", "collect"))
    parser.add_argument("--limit", type=int, choices=range(1, 61), default=60)
    options = parser.parse_args()
    config = freeze()
    if options.action != "freeze":
        collect(config, options.action == "development", options.limit)
