"""Run three paired Astra configurations with a shared study spending ledger."""

import argparse
import json
import os
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from astra63_web_pilot import MODEL, AstraReceipt
from benchmark import build_request, function, token_count
from full_evaluation import MARKETS, ROOT, digest, openai_key, read, risks
from run_checkpoint import ATTEMPT_USD, live_lake, save
from specialized_search_grants import compile_search, search_manifest
from whiteboxx_retest_launcher import (
    PRODUCT_REVISION,
    TOOL_KEYS,
    RetestReader,
    retest_request,
)

BANK = ROOT / "private/astra63-full-scored-bank"
OUTPUT = ROOT / "private/astra63-full-scored-v1"
DEVELOPMENT = ROOT / "private/astra63-full-v1"
ARMS = ("hosted_web", "parallel", "parallel_lake")
OPENAI_ANSWERS = Decimal(36)
PARALLEL_CAP = Decimal("0.99")
LAKE_CAP = Decimal("0.40")
WEB_CALLS = 12
MODEL_CALLS = 6
OUTPUT_TOKENS = 1600
LAKE_CALLS = 5
PARALLEL_UNITS = 5
SEARCH_NAMES = {
    "parallel_search": "parallel.search",
    "parallel_extract": "parallel.extract",
}
SEARCH_TOOLS = [
    function(
        "parallel_search",
        "Search the public web for an original publisher. Use a precise query and objective. "
        "Returns up to five passages and URLs.",
        {"query": {"type": "string"}, "objective": {"type": "string"}},
    ),
    function(
        "parallel_extract",
        "Read up to two public publisher URLs from results already returned. Ask for the "
        "specific evidence needed. Check pagination, table definitions and release dates.",
        {
            "urls": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 2,
            },
            "objective": {"type": "string"},
        },
    ),
]

SHARED = (
    " Answer every material part you can verify. Cite the original publisher URL and an exact "
    "locator for each material claim or evidence limit. A search hit without the needed value "
    "does not establish it. If the evidence cannot establish a result, explain what is missing."
)


def request_for(case, arm):
    if arm == "parallel_lake":
        request = retest_request(case)
        request["input"] = build_request(case["question"])["input"]
        request["tools"] = [
            tool for tool in request["tools"] if tool["type"] != "web_search"
        ] + SEARCH_TOOLS
        request["instructions"] += (
            " The specialized search and page reader are your only web tools."
        )
    else:
        request = build_request(case["question"])
        if arm == "parallel":
            request["tools"] = SEARCH_TOOLS.copy()
            request["tool_choice"] = {"type": "function", "name": "parallel_search"}
        else:
            request["tool_choice"] = "required"
    if arm == "hosted_web":
        request["max_tool_calls"] = WEB_CALLS
    else:
        request.pop("max_tool_calls", None)
        request["parallel_tool_calls"] = True
        request["include"] = ["reasoning.encrypted_content"]
    request.update(
        model=MODEL,
        reasoning={"effort": "low"},
        max_output_tokens=OUTPUT_TOKENS,
    )
    request["instructions"] += SHARED
    return request


class Ledger:
    """Reserve before provider dispatch and reconcile from the persisted quote and usage."""

    def __init__(self):
        self.lock = Lock()
        self.caps = {
            "model": OPENAI_ANSWERS,
            "parallel": PARALLEL_CAP,
            "lake": LAKE_CAP,
        }
        self.spent = dict.fromkeys(self.caps, Decimal(0))
        self.held = dict.fromkeys(self.caps, Decimal(0))
        self.stopped = False
        for path in [*DEVELOPMENT.glob("*.answer.json"), *OUTPUT.glob("*.answer.json")]:
            if risks(path):
                raise RuntimeError(f"Unresolved first-attempt receipt: {path.name}")
            for call in read(path)["calls"]:
                self.spent[call["kind"]] += Decimal(call.get("usd", 0))

    def reserve(self, kind, amount):
        with self.lock:
            if self.stopped:
                raise RuntimeError("Stop condition recorded in the shared study ledger")
            if self.spent[kind] + self.held[kind] + amount > self.caps[kind]:
                self.stopped = True
                raise RuntimeError(
                    f"Projected provider spend would exceed the {kind} ceiling"
                )
            self.held[kind] += amount

    def reconcile(self, kind, held, actual):
        with self.lock:
            self.held[kind] -= held
            if actual is None:
                self.stopped = True
                return
            self.spent[kind] += actual
            if self.spent[kind] > self.caps[kind]:
                self.stopped = True
                raise RuntimeError(
                    f"Provider-reported spend exceeded the {kind} ceiling"
                )


class StudyReceipt(AstraReceipt):
    def __init__(self, path, arm, key, ledger):
        super().__init__(path, arm, key)
        self.ledger = ledger

    def send(self, request):
        remaining = max(Decimal(0), ATTEMPT_USD - self.spent())
        held = min(remaining, Decimal("0.38"))
        self.ledger.reserve("model", held)
        try:
            response = super().send(request)
        except Exception:
            call = self.data["calls"][-1] if self.data["calls"] else {}
            amount = Decimal(call["usd"]) if call.get("state") == "settled" else None
            self.ledger.reconcile("model", held, amount)
            raise
        self.ledger.reconcile("model", held, Decimal(self.data["calls"][-1]["usd"]))
        return response

    def provider(self, kind, request, maximum, send, actual):
        held = Decimal(maximum) / 1_000_000
        self.ledger.reserve(kind, held)
        event = self.begin(kind, {"request": request, "held_usd": str(held)}, held)
        try:
            reply = send()
            charge = actual(reply)
            raw = reply.raw or {}
            event.update(
                normalized=reply.normalized,
                status=reply.status,
                error=reply.error_code,
                job_id=raw.get("job_id"),
                query_digest=raw.get("query_digest"),
            )
            if (charge is None and held) or (
                charge is not None and not 0 <= charge <= maximum
            ):
                raise RuntimeError(
                    "Provider usage could not be reconciled to the quote"
                )
            cost = Decimal(charge or 0) / 1_000_000
            self.settle(event, {"usd": str(cost)})
        except Exception:
            paid = Decimal(event["usd"]) if event["state"] == "settled" else None
            self.ledger.reconcile(kind, held, paid)
            save(self.path, self.data)
            raise
        self.ledger.reconcile(kind, held, cost)
        return reply


def lake_meter(receipt, _kind, request, maximum, send, actual):
    return receipt.provider("lake", request, maximum, send, actual)


class Parallel:
    def __init__(self, market, receipt):
        self.manifest = search_manifest(market)
        self.market = market
        self.receipt = receipt
        self.urls = set()
        self.units = PARALLEL_UNITS

    def __call__(self, name, args):
        from app.execution.tool_calls import call_compiled

        tool = SEARCH_NAMES[name]
        if name == "parallel_search":
            units = 1
            params = {
                "objective": args["objective"],
                "queries": [args["query"]],
                "max_results": 5,
                "mode": "fast",
            }
        else:
            urls = args["urls"]
            if not 1 <= len(urls) <= 2 or any(url not in self.urls for url in urls):
                return {
                    "refused": "Open one or two URLs returned by search in this attempt."
                }
            units = len(urls)
            params = {"urls": urls, "objective": args["objective"]}
        if units > self.units:
            return {
                "refused": f"Only {self.units} Parallel search or page units remain."
            }
        self.units -= units
        compiled = compile_search(self.manifest, tool, params)

        def meter(_key, request, maximum, send, actual):
            return self.receipt.provider(
                "parallel", request, min(maximum, units * 1000), send, actual
            )

        reply = call_compiled(self.manifest, compiled, self.market, meter=meter)
        if not reply.ok and reply.status != "partial":
            return {"error": reply.error_code}
        items = []
        for row in (reply.normalized or {}).get("items", []):
            url = row.get("url") or ""
            if urlsplit(url).scheme not in {"http", "https"}:
                continue
            self.urls.add(url)
            passage = "\n".join(row.get("excerpts") or []) or row.get("snippet") or ""
            items.append(
                {"title": row.get("title"), "url": url, "evidence": passage[:1200]}
            )
        return {"pages": items}


def finish_answer(response):
    answer = "\n".join(
        part["text"]
        for item in response["output"]
        if item["type"] == "message"
        for part in item["content"]
        if part["type"] == "output_text"
    )
    state = response.get("status") or "unknown"
    return {
        "state": "answered" if state == "completed" and answer else state,
        "answer": answer,
    }


def run_case(case, arm, receipt):
    payload = request_for(case, arm)
    if arm == "hosted_web":
        response = receipt.send(payload)
        assert response["model"] == MODEL and response["reasoning"]["effort"] == "low"
        return finish_answer(response)
    search = Parallel(MARKETS[case["source"]], receipt)
    lake = RetestReader(case["source"], receipt) if arm == "parallel_lake" else None
    lake_left = LAKE_CALLS
    for turn in range(MODEL_CALLS):
        if token_count(json.dumps(payload, ensure_ascii=False)) > 45_000:
            return {"state": "context_limit", "answer": ""}
        response = receipt.send(payload)
        assert response["model"] == MODEL and response["reasoning"]["effort"] == "low"
        output = response["output"]
        calls = [item for item in output if item["type"] == "function_call"]
        if response["status"] != "completed" or not calls:
            return finish_answer(response)
        replies = []
        for call in calls:
            name, args = call["name"], json.loads(call["arguments"])
            if name in SEARCH_NAMES:
                result = search(name, args)
            elif lake and name in TOOL_KEYS:
                units = len(args["selectors"]) if name == "lake_read_batch" else 1
                if units > lake_left:
                    result = lake.refuse(
                        name, args, f"Only {lake_left} lake calls remain."
                    )
                else:
                    result = lake(name, args)
                lake_left = max(0, lake_left - units)
            else:
                raise RuntimeError(f"The model called an undeclared tool: {name}")
            replies.append(
                {
                    "type": "function_call_output",
                    "call_id": call["call_id"],
                    "output": json.dumps(result, ensure_ascii=False, default=str),
                }
            )
        payload["input"] = [*payload["input"], *output, *replies]
        payload["tools"] = [
            tool
            for tool in payload["tools"]
            if tool["name"] in SEARCH_NAMES
            and search.units
            or tool["name"] in TOOL_KEYS
            and lake_left
        ]
        payload["tool_choice"] = (
            "auto" if payload["tools"] and turn + 2 < MODEL_CALLS else "none"
        )
    raise RuntimeError("Final model turn returned an unexpected tool call")


def freeze():
    cases = read(BANK / "cases.json")
    assert len(cases) == 60 and cases.keys() == read(BANK / "publisher-key.json").keys()
    for item in cases.values():
        requests = [request_for(item, arm) for arm in ARMS]
        assert requests[0]["input"] == requests[1]["input"] == requests[2]["input"]
    slices = list(dict.fromkeys(case["source"] for case in cases.values()))
    # One per publisher in the first checkpoint. The rest follow a seeded shuffle.
    first = [
        next(key for key, case in cases.items() if case["source"] == source)
        for source in slices
    ]
    rest = [key for key in cases if key not in first]
    random.Random(63060).shuffle(rest)
    config = {
        "order": first + rest,
        "arms": list(ARMS),
        "model": MODEL,
        "effort": "low",
        "product": PRODUCT_REVISION,
        "sha256": {
            str(path.relative_to(ROOT)): digest(path)
            for path in (
                Path(__file__),
                BANK / "cases.json",
                BANK / "publisher-key.json",
                ROOT / "specialized_search_grants.py",
                ROOT / "astra63-full-study-protocol.md",
                ROOT / "grade_astra63_full_study.py",
                ROOT / "whiteboxx_retest_launcher.py",
            )
        },
    }
    OUTPUT.mkdir(mode=0o700, exist_ok=True)
    path = OUTPUT / "lock.json"
    if path.exists():
        assert read(path) == config
    else:
        path.touch(exist_ok=False)
        save(path, config)
    return config


def collect(config, limit):
    from unittest.mock import patch

    import app
    from app.blocks.connectors.catalog.parallel.client import configured
    from app.blocks.sources import fact_partition, warehouse
    from app.source_verification import asset

    revision = subprocess.check_output(
        [
            "git",
            "-C",
            str(Path(app.__file__).resolve().parents[2]),
            "rev-parse",
            "HEAD",
        ],
        text=True,
    ).strip()
    prior = read(ROOT / "private/full-eval-v1-bank/whiteboxx-retest-v2-lock.json")
    if revision != PRODUCT_REVISION or any(
        os.environ.get(k) != v for k, v in prior["source_verification"].items()
    ):
        raise RuntimeError("The product revision or lake source pins changed")
    if not configured() or asset.active() is None:
        raise RuntimeError(
            "Missing Parallel credential or active lake verification data"
        )
    cases = read(BANK / "cases.json")
    key = openai_key()
    ledger = Ledger()

    def job(case_id, arm, path):
        receipt = StudyReceipt(path, arm, key, ledger)
        receipt.finish(run_case(cases[case_id], arm, receipt))
        print(case_id, arm, receipt.data["state"], receipt.data["usd"], flush=True)

    jobs = [
        (case_id, arm, OUTPUT / f"{case_id}-{arm}.answer.json")
        for case_id in config["order"][:limit]
        for arm in ARMS
        if not (OUTPUT / f"{case_id}-{arm}.answer.json").exists()
    ]
    with (
        live_lake(),
        patch("whiteboxx_retest_launcher.reader_meter", lake_meter),
        ThreadPoolExecutor(max_workers=4) as pool,
    ):
        fact_partition.use_client(warehouse._client())
        for start in range(0, len(jobs), 4):
            wave = [pool.submit(job, *item) for item in jobs[start : start + 4]]
            for task in wave:
                task.result()
    print("Reconciled spend", {k: str(v) for k, v in ledger.spent.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "collect"))
    parser.add_argument("--limit", type=int, choices=range(1, 61), default=60)
    options = parser.parse_args()
    config = freeze()
    if options.action == "collect":
        collect(config, options.limit)
    else:
        print(
            "Frozen 60 questions with three Astra arms and six publisher checkpoints."
        )
