"""Versioned Whiteboxx-only request and dispatch contract for the 60-question retest."""

import argparse
import json
import os
import subprocess
from pathlib import Path

from benchmark import (
    MAX_LAKE_CALLS,
    MAX_MODEL_CALLS,
    MAX_REQUEST_TOKENS,
    READ_FIELDS,
    function,
    request_for,
    token_count,
)
from freeze_retest_baselines import FREEZE, verify
from full_evaluation import (
    BANK,
    CASES,
    LOCK,
    MARKETS,
    ROOT,
    RUNS,
    SOURCES,
    EvaluationReceipt,
    MarketReader,
    read,
    risks,
)
from run_checkpoint import TOOLS, digest, live_lake, openai_key, reader_meter, save

PRODUCT_REVISION = "62e82150eb68114d81e17937d4cb0e1f2f922c44"
BATCH_NAME = "lake_read_batch"
BATCH_TOOL = "lake.read_batch"
TOOL_KEYS = {**TOOLS, BATCH_NAME: BATCH_TOOL}
BATCH_FIELDS = {
    **READ_FIELDS,
    "limit": {"type": "integer", "minimum": 1, "maximum": 25},
}
BATCH = function(
    BATCH_NAME,
    "Read two to four exact selectors from the granted source. Use separate selectors for "
    "different editions or breakdown values. Each selector counts against the read allowance. "
    "Ask for at most 25 rows total and cite each member's publisher reference and record ID.",
    {
        "selectors": {
            "type": "array",
            "minItems": 2,
            "maxItems": 4,
            "items": {
                "type": "object",
                "properties": BATCH_FIELDS,
                "required": list(BATCH_FIELDS),
                "additionalProperties": False,
            },
        }
    },
)


def retest_request(case):
    request = request_for({**case, "maintained_first": True}, "whiteboxx")
    request["tools"] = [*request["tools"], BATCH]
    request["instructions"] += (
        " Use the publisher_reference on returned rows when present, including the exact publisher "
        "locator or aggregate derivation. Preserve its distinctions between edition, measure, "
        "population and unit. For a calculated share, show the inputs and cite both source rows."
    )
    return request


def run_retest(case, send, lake):
    request = retest_request(case)
    remaining = MAX_LAKE_CALLS
    hosted_remaining = request["max_tool_calls"]
    for turn in range(MAX_MODEL_CALLS):
        if token_count(json.dumps(request, ensure_ascii=False)) > MAX_REQUEST_TOKENS:
            return {"state": "context_limit", "answer": ""}
        response = send(request)
        if (
            response["model"] != request["model"]
            or (response.get("reasoning") or {}).get("effort") != "low"
        ):
            raise RuntimeError("The effective model or reasoning changed")
        if response.get("status") != "completed":
            return {"state": response.get("status") or "unknown", "answer": ""}
        output = response["output"]
        hosted_remaining -= sum(item["type"] == "web_search_call" for item in output)
        if hosted_remaining < 0:
            raise RuntimeError("Hosted search exceeded its attempt allowance")
        calls = [item for item in output if item["type"] == "function_call"]
        if not calls:
            answer = "\n".join(
                part["text"]
                for item in output
                if item["type"] == "message"
                for part in item["content"]
                if part["type"] == "output_text"
            )
            return {
                "state": "answered" if answer else "empty_response",
                "answer": answer,
            }
        if (
            len(calls) != 1
            or calls[0]["name"] not in TOOL_KEYS
            or turn + 1 == MAX_MODEL_CALLS
        ):
            raise RuntimeError("Unexpected function call")
        (call,) = calls
        args = json.loads(call["arguments"])
        count = len(args["selectors"]) if call["name"] == BATCH_NAME else 1
        if count > remaining:
            result = lake.refuse(
                call["name"], args, f"Only {remaining} lake calls remain."
            )
        else:
            result = lake(call["name"], args)
        remaining = max(0, remaining - count)
        request = {
            **request,
            "input": [
                *request["input"],
                *output,
                {
                    "type": "function_call_output",
                    "call_id": call["call_id"],
                    "output": json.dumps(result, ensure_ascii=False, default=str),
                },
            ],
        }
        if hosted_remaining == 0:
            request["tools"] = [
                tool for tool in request["tools"] if tool["type"] != "web_search"
            ]
            request.pop("max_tool_calls", None)
        else:
            request["max_tool_calls"] = hosted_remaining
        if not remaining:
            request["tools"] = [
                tool for tool in request["tools"] if tool["type"] == "web_search"
            ]
        request["tool_choice"] = (
            "auto" if turn + 2 < MAX_MODEL_CALLS and request["tools"] else "none"
        )
    raise AssertionError("The final model turn must answer or return a provider status")


class RetestReader:
    def __init__(self, source, receipt):
        from app.scoped_agent import scope
        from app.source_verification import asset

        self.source, self.market = SOURCES[source][1], MARKETS[source]
        self.receipt = receipt
        ordinary = MarketReader(self.source, self.market)
        approved = scope.build(
            markets=[self.market], sources=[self.source], tools=list(TOOL_KEYS.values())
        )
        if asset.active() is None or set(approved.active_tools()) != set(
            TOOL_KEYS.values()
        ):
            raise RuntimeError(
                "The active verified-source scope did not grant all retest tools"
            )
        self.manifest = ordinary.manifest.model_copy(
            update={"tools": approved.active_tools()}
        )

    def refuse(self, name, args, reason):
        result = {"actual_cost_microusd": 0, "refused": reason}
        self.receipt.record_unsent(
            {
                "kind": "lake",
                "state": "not_sent",
                "tool": TOOL_KEYS[name],
                "arguments": args,
                "normalized": result,
                "usd": "0",
            }
        )
        return result

    def __call__(self, name, payload):
        from app.execution.tool_calls import call_compiled, compile_granted
        from google.api_core.exceptions import GoogleAPICallError

        args = {**payload, "source_id": self.source}
        if name == "lake_catalog" and not args["dataset_id"]:
            del args["dataset_id"]
        if name in {"lake_read", "lake_estimate"}:
            args["limit"] = 20
        try:
            members = compile_granted(self.manifest, TOOL_KEYS[name], args, self.market)
        except ValueError as error:
            return self.refuse(name, args, str(error))

        results = []
        for member in members:
            metered = False

            def meter(kind, request, maximum, send, actual):
                nonlocal metered
                metered = True
                return reader_meter(self.receipt, kind, request, maximum, send, actual)

            self.receipt.remaining()
            member_name = "lake_read" if name == BATCH_NAME else name
            try:
                reply = call_compiled(self.manifest, member, self.market, meter=meter)
            except GoogleAPICallError as error:
                if metered:
                    raise
                result = self.refuse(
                    member_name,
                    member.arguments,
                    f"Dry run failed: {type(error).__name__}",
                )
                status = "not_run"
            else:
                result = reply.normalized or {"error": reply.error_code}
                status = reply.status
                if not metered and status == "not_run":
                    self.refuse(
                        member_name,
                        member.arguments,
                        result.get("refused") or str(reply.error_code),
                    )
            results.append({"selector": member.arguments, "status": status, **result})
        if name == BATCH_NAME:
            return {"members": results}
        (result,) = results
        return result


def verify_baselines():
    verify(read(FREEZE))


RETEST_LOCK = BANK / "whiteboxx-retest-v2-lock.json"
RETEST_RUNS = RUNS.parent / "whiteboxx-retest-v2-runs"
PREFLIGHT_FILES = (
    RUNS.parent / "whiteboxx-retest-original-selector-preflight.json",
    RUNS.parent / "whiteboxx-retest-adapter-preflight.json",
)


def freeze_retest():
    selectors, adapter = map(read, PREFLIGHT_FILES)
    assert len(selectors["selectors"]) == 9 and all(
        "query_digest" in entry for entry in selectors["selectors"]
    )
    assert adapter["revision"] == PRODUCT_REVISION and adapter["reference_preserved"]
    frozen = read(LOCK)
    files = (
        Path(__file__),
        FREEZE,
        *PREFLIGHT_FILES,
        ROOT / "whiteboxx-retest.md",
        ROOT / "grade_whiteboxx_retest.py",
        *(ROOT.parent / name for name in frozen["files"]),
    )
    expected = {
        "product_revision": PRODUCT_REVISION,
        "source_verification": frozen["pins"],
        "order": frozen["order"],
        "files": {str(path.relative_to(ROOT.parent)): digest(path) for path in files},
    }
    if RETEST_LOCK.exists():
        assert expected == read(RETEST_LOCK)
    else:
        RETEST_LOCK.touch(exist_ok=False)
        save(RETEST_LOCK, expected)
    return expected


def collect(expected, limit):
    import app
    from app.blocks.sources import fact_partition, warehouse

    checkout = Path(app.__file__).resolve().parents[2]
    revision = subprocess.check_output(
        ["git", "-C", checkout, "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != expected["product_revision"] or any(
        os.environ.get(key) != value
        for key, value in expected["source_verification"].items()
    ):
        raise RuntimeError(
            "The product revision or verified-source pins differ from the retest lock"
        )
    if any(risks(path) for path in RETEST_RUNS.glob("*.json")):
        raise RuntimeError("Reconcile uncertain first-attempt receipts before resuming")
    RETEST_RUNS.mkdir(mode=0o700, exist_ok=True)
    key = openai_key()
    if not key:
        raise RuntimeError("Missing benchmark model credentials")
    with live_lake():
        fact_partition.use_client(warehouse._client())
        for case_id in expected["order"][:limit]:
            path = RETEST_RUNS / f"{case_id}-whiteboxx.json"
            if path.exists():
                continue
            case = read(CASES)[case_id]
            receipt = EvaluationReceipt(path, "whiteboxx", key)
            reader = RetestReader(case["source"], receipt)
            receipt.finish(run_retest(case, receipt.send, reader))
            print(case_id, receipt.data["state"], receipt.data["usd"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", nargs="?", default="freeze", choices=("freeze", "collect")
    )
    parser.add_argument("--limit", type=int, choices=range(1, 61), default=60)
    args = parser.parse_args()
    verify_baselines()
    expected = freeze_retest()
    if args.command == "collect":
        collect(expected, args.limit)
    else:
        print(
            f"Frozen Whiteboxx-only retest and original baselines at {PRODUCT_REVISION}."
        )


if __name__ == "__main__":
    main()
