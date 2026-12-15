"""Build the three request arms and run them through an injected Responses transport."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "county-decision-retest"))
from web_request_prospective import MAX_REQUEST_TOKENS, build_request, token_count

ARMS = ("web", "assisted_web", "whiteboxx")
SOURCES = {
    "acs": ("U.S. Census Bureau American Community Survey (ACS)", "census_acs"),
    "irs": (
        "IRS Statistics of Income County-to-County Migration Data",
        "irs_county_migration_flows",
    ),
    "eia": (
        "U.S. Energy Information Administration Form EIA-861",
        "eia_861_annual_utility_sales_and_bills",
    ),
}
STR = {"type": "string"}
LIST = {"type": "array", "items": STR}
FILTER = {
    "type": "object",
    "properties": {"key": STR, "value": STR},
    "required": ["key", "value"],
    "additionalProperties": False,
}


def function(name, description, properties):
    return {
        "type": "function",
        "name": name,
        "description": description,
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


READ_FIELDS = {
    "dataset_id": STR,
    "metric_ids": LIST,
    "geo_level": STR,
    "place_codes": LIST,
    "periods": LIST,
    "history": {"type": "boolean"},
    "filters": {"type": "array", "items": FILTER},
}


LAKE_TOOLS = [
    function(
        "lake_catalog",
        "Inspect the granted source. Leave dataset_id empty to list tables.",
        {"dataset_id": STR},
    ),
    function(
        "lake_places",
        "Resolve native place codes for a table and measure.",
        {"dataset_id": STR, "metric_id": STR, "names": LIST},
    ),
    function(
        "lake_estimate",
        "Check an exact lake selector and its quoted cost without reading rows. "
        "For a named period not confirmed as newest, follow the catalog's archive guidance.",
        READ_FIELDS,
    ),
    function(
        "lake_read",
        "Read exact maintained observations. Follow the catalog's period and place guidance, "
        "use only published filters, and cite each retained row you use.",
        READ_FIELDS,
    ),
]

MAX_MODEL_CALLS = 6
MAX_LAKE_CALLS = 5
LAKE_NAMES = frozenset(tool["name"] for tool in LAKE_TOOLS)


def request_for(case, arm, previous=None):
    if arm not in ARMS:
        raise ValueError("Unknown benchmark arm")
    if bool(case.get("previous")) != (previous is not None):
        raise ValueError("A repeat needs its own earlier visible answer")
    question = case["question"]
    if arm != "web":
        source_name, _ = SOURCES[case["source"]]
        question += f"\n\nUse {source_name}."
    request = build_request(question, previous)
    request["include"].append("reasoning.encrypted_content")
    request["tool_choice"] = "required"
    if arm == "whiteboxx":
        request["tools"] += LAKE_TOOLS
        if case.get("maintained_first"):
            request["instructions"] += (
                " Check the granted maintained source first. Try an exact maintained read when "
                "its catalog offers the requested measure, scope and edition. Use public search "
                "for any part the maintained source cannot establish, including release and scope "
                "documentation. Report genuine evidence limits and cite rows you actually used."
            )
        request["tool_choice"] = {"type": "function", "name": "lake_catalog"}
        request["parallel_tool_calls"] = False
    return request


def run_attempt(case, arm, send, *, previous=None, lake=None):
    """send and lake must persist and settle their own usage before returning."""
    if (arm == "whiteboxx") != (lake is not None):
        raise ValueError("The maintained reader belongs only to the Whiteboxx arm")
    request = request_for(case, arm, previous)
    hosted_remaining = request["max_tool_calls"]
    for turn in range(MAX_MODEL_CALLS if lake else 1):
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
        if not lake or len(calls) != 1 or calls[0]["name"] not in LAKE_NAMES:
            raise RuntimeError("Unexpected function call")
        if turn >= MAX_LAKE_CALLS or turn + 1 == MAX_MODEL_CALLS:
            return {"state": "tool_limit", "answer": ""}
        call = calls[0]
        result = lake(call["name"], json.loads(call["arguments"]))
        request = {**request, "input": [*request["input"], *output]}
        request["input"].append(
            {
                "type": "function_call_output",
                "call_id": call["call_id"],
                "output": json.dumps(result, ensure_ascii=False, default=str),
            }
        )
        # Reserve the last turn for writing, even if a selector was refused.
        request["tool_choice"] = "none" if turn + 2 == MAX_MODEL_CALLS else "auto"
        if hosted_remaining == 0:
            request["tools"] = [
                tool for tool in request["tools"] if tool["type"] != "web_search"
            ]
            request.pop("max_tool_calls", None)
        else:
            request["max_tool_calls"] = hosted_remaining
    return {"state": "tool_limit", "answer": ""}
