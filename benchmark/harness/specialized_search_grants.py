"""Use the product's explicit search grants without changing the lake source scope."""

from full_evaluation import MARKETS

SEARCH_SOURCES = {
    "search.organic_results": "dataforseo.serp_page",
    "parallel.search": "parallel.search",
    "parallel.extract": "parallel.extract",
}
FIXTURES = {
    "search.organic_results": {
        "keyword": "official statistical publications",
        "depth": 5,
    },
    "parallel.search": {
        "objective": "Find the original publisher's statistical table",
        "max_results": 3,
    },
    "parallel.extract": {
        "urls": ["https://www.census.gov/programs-surveys/acs"],
        "objective": "Find the original publisher table",
    },
}


def search_manifest(market):
    """Use the same explicit manifest grants as provisioned research workflows."""
    from app.execution.contracts import validate_manifest

    if market not in MARKETS.values():
        raise ValueError("Market is outside the benchmark.")
    return validate_manifest(
        {
            "remit": "Find and read evidence from original publishers.",
            "markets": [market],
            "tools": list(SEARCH_SOURCES),
            "sources": [
                {"source_id": source, "operations": [tool]}
                for tool, source in SEARCH_SOURCES.items()
            ],
        },
        skill_files=[],
    )


def compile_search(manifest, tool, args):
    from app.execution.tool_calls import compile_granted
    from app.scoped_agent.scope import named_markets

    if tool not in SEARCH_SOURCES:
        raise ValueError("Search operation is outside the benchmark.")
    if {"market", "source_id", "source_ids", "country"} & args.keys():
        raise ValueError(
            "The search market and source come from the approved manifest."
        )
    (market,) = named_markets(manifest.markets)
    (compiled,) = compile_granted(manifest, tool, args, market)
    return compiled


def preflight():
    """Check registered product dispatch and scope, with no provider calls."""
    from app.engine.runs.steps import CAPABILITIES

    checks = []
    for market in sorted(set(MARKETS.values())):
        manifest = search_manifest(market)
        for tool, payload in FIXTURES.items():
            call = compile_search(manifest, tool, payload)
            assert call.capability in CAPABILITIES
            assert call.source_id == SEARCH_SOURCES[tool]
            if tool == "search.organic_results":
                assert call.arguments["market"] == market
                assert call.arguments["organic_only"] is True
            checks.append(
                {"market": market, "tool": tool, "capability": call.capability}
            )
        try:
            compile_search(
                manifest,
                "parallel.extract",
                {**FIXTURES["parallel.extract"], "market": "CN"},
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Search accepted a model-supplied market override")
    return checks
