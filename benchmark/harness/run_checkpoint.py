"""Run one authorized, matched checkpoint with persistent per-provider receipts."""

import argparse
import copy
import hashlib
import json
import os
import subprocess
import time
from contextlib import contextmanager
from decimal import Decimal
from functools import partial
from pathlib import Path
from urllib.request import Request, urlopen

from benchmark import ARMS, ROOT, SOURCES, run_attempt

# isort: split
from paid_web import bill, openai_key, save

TOOLS = {
    "lake_catalog": "lake.table",
    "lake_places": "lake.places",
    "lake_estimate": "lake.estimate",
    "lake_read": "lake.read",
}
ATTEMPT_USD = Decimal("0.65")
DEADLINE_SECONDS = 240


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen_case(lock_path):
    import app

    lock = json.loads(lock_path.read_text())
    for name, expected in lock["sha256"].items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"Frozen input differs: {name}")
    case_name = lock["case_path"]
    if case_name not in lock["sha256"]:
        raise ValueError("The case file is not pinned")
    checkout = Path(app.__file__).resolve().parents[2]
    revision = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != lock["product_revision"]:
        raise ValueError("The Whiteboxx dispatcher revision differs from the lock")
    if lock["source_verification"] != {
        name: os.environ.get(name) for name in lock["source_verification"]
    }:
        raise ValueError("The local source-verification data differs from the lock")
    return json.loads((ROOT / case_name).read_text())


class Receipt:
    def __init__(self, path, arm, key):
        self.path = path
        self.arm = arm
        self.key = key
        self.start = time.monotonic()
        self.data = {"arm": arm, "state": "started", "calls": []}
        with path.open("x") as file:
            json.dump(self.data, file)

    def remaining(self):
        seconds = DEADLINE_SECONDS - (time.monotonic() - self.start)
        if seconds <= 0:
            raise TimeoutError("Task deadline reached")
        return seconds

    def begin(self, kind, detail, reserve=Decimal(0)):
        self.remaining()
        if self.spent() + reserve >= ATTEMPT_USD:
            raise RuntimeError("Attempt spending allowance reached")
        event = {"kind": kind, "state": "submitted", **detail}
        self.data["calls"].append(event)
        save(self.path, self.data)
        return event

    def spent(self):
        return sum(Decimal(item["usd"]) for item in self.data["calls"])

    def settle(self, event, charges):
        event.update(charges, state="settled")
        save(self.path, self.data)
        if self.spent() > ATTEMPT_USD:
            raise RuntimeError("Attempt exceeded the USD 0.65 target")

    def send(self, payload):
        event = self.begin("model", {"request": copy.deepcopy(payload)})
        request = Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": "Bearer " + self.key,
                "Content-Type": "application/json",
            },
        )
        with urlopen(request, timeout=self.remaining()) as reply:
            response = json.load(reply)
            event.update(
                response=response, request_id=reply.headers.get("x-request-id")
            )
        save(self.path, self.data)
        self.settle(event, bill(response))
        return response

    def record_unsent(self, event):
        self.data["calls"].append(event)
        save(self.path, self.data)

    def finish(self, result):
        self.data.update(
            result,
            elapsed_seconds=round(time.monotonic() - self.start, 3),
            usd=str(self.spent()),
        )
        save(self.path, self.data)


class Reader:
    def __init__(self, source, *, market="US"):
        import app.engine.runs
        from app import pinned_data
        from app.core.config import settings
        from app.execution.contracts import GenericManifest, SourceGrant
        from app.scoped_agent import scope
        from app.source_verification import asset

        _ = app.engine.runs
        pinned_data.apply()
        if (
            settings.environment != "local"
            or not settings.verified_sources_only
            or settings.verified_sources_proof_sources
            or asset.active() is None
        ):
            raise RuntimeError(
                "The local, unmodified source verification gate is required"
            )
        self.market = market
        approved = scope.build(
            markets=[market],
            sources=[source],
            tools=list(TOOLS.values()),
        )
        self.source = source
        self.manifest = GenericManifest(
            remit="Read publisher observations.",
            markets=approved.markets,
            sources=[
                SourceGrant(source_id=item.source_id) for item in approved.sources
            ],
            tools=approved.active_tools(),
        )

    def call(self, name, args, meter, *, on_unsent=None):
        from app.execution.tool_calls import call_granted

        args = {**args, "source_id": self.source}
        if name == "lake_catalog" and not args["dataset_id"]:
            del args["dataset_id"]
        if name in {"lake_read", "lake_estimate"}:
            args["limit"] = 20
        [reply] = call_granted(
            self.manifest, TOOLS[name], args, self.market, meter=meter
        )
        if (
            on_unsent is not None
            and reply.status == "not_run"
            and reply.error_code == "lake_request_refused"
        ):
            on_unsent(
                {
                    "kind": "lake",
                    "state": "not_sent",
                    "tool": TOOLS[name],
                    "arguments": args,
                    "normalized": reply.normalized,
                    "usd": "0",
                }
            )
        return reply.normalized or {"error": reply.error_code}


def reader_meter(receipt, _kind, request, maximum, send, actual):
    held = Decimal(maximum) / 1_000_000
    if held > Decimal(".04"):
        raise RuntimeError("Lake quote exceeds the per-read allowance")
    event = receipt.begin("lake", {"request": request, "held_usd": str(held)}, held)
    reply = send()
    charge = actual(reply)
    raw = reply.raw or {}
    event.update(
        normalized=reply.normalized,
        job_id=raw.get("job_id"),
        query_digest=raw.get("query_digest"),
        status=reply.status,
    )
    save(receipt.path, receipt.data)
    if charge is None and held:
        raise RuntimeError("Lake call has no settlement receipt")
    if charge is not None and not 0 <= charge <= maximum:
        raise RuntimeError("Lake settlement exceeds its quote")
    receipt.settle(event, {"usd": str(Decimal(charge or 0) / 1_000_000)})
    return reply


@contextmanager
def live_lake(*, quote_only=False):
    from paid_lake import lake_client
    from pytest import MonkeyPatch

    with MonkeyPatch.context() as patch:
        client = lake_client(patch)
        query = client.query

        def read_only(sql, *, job_config, **options):
            if not sql.lstrip().upper().startswith("SELECT"):
                raise RuntimeError("Only read-only warehouse queries may be sent")
            if not job_config.dry_run:
                if quote_only:
                    raise RuntimeError("Preflight may only dry-run warehouse queries")
                if not 0 < job_config.maximum_bytes_billed <= 5 * 1024**3:
                    raise RuntimeError(
                        "Warehouse request has no admissible byte ceiling"
                    )
                options.update(retry=None, job_retry=None)
            return query(sql, job_config=job_config, **options)

        patch.setattr(client, "query", read_only)
        yield


def offline_gate():
    from app.blocks.sources import warehouse

    def free_meter(_kind, request, maximum, send, _actual):
        if maximum or request["tool"] != "lake.table":
            raise RuntimeError("Catalog preflight may only read free metadata")
        return send()

    for _, source in SOURCES.values():
        with warehouse.without_billable_reads():
            tables = Reader(source).call("lake_catalog", {"dataset_id": ""}, free_meter)
        if not tables.get("tables"):
            raise RuntimeError(f"No catalog tables under {source}")
        print(f"{source}: scoped catalog passed")
    from app.execution.tool_calls import call_granted

    reader = Reader(SOURCES["acs"][1])
    selector = {
        "source_id": reader.source,
        "dataset_id": "acs1_2024_detailed",
        "metric_ids": ["B25064_001"],
        "geo_level": "050",
        "periods": ["2024"],
        "place_codes": ["0500000US55079"],
        "history": True,
        "limit": 1,
    }
    with live_lake(quote_only=True), warehouse.without_billable_reads():
        [quote] = call_granted(
            reader.manifest,
            "lake.estimate",
            selector,
            "US",
            meter=lambda _kind, _request, _maximum, send, _actual: send(),
        )
    normalized = quote.normalized or {}
    if (
        not quote.ok
        or not normalized.get("maximum_bytes_billed")
        or Decimal(str(normalized["maximum_usd"])) > Decimal(".04")
    ):
        raise RuntimeError("The first ACS selector did not qualify for the study")
    print(
        f"First ACS selector: free dry run passed at {normalized['maximum_usd']} USD maximum",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-only", action="store_true")
    parser.add_argument("--first-triplet", type=Path)
    parser.add_argument("--lock", type=Path)
    args = parser.parse_args()
    if args.catalog_only and args.first_triplet is None:
        offline_gate()
        return
    if args.first_triplet is None or args.lock is None or args.catalog_only:
        parser.error(
            "Choose either catalog-only or a new first-triplet receipt directory with a matching study lock"
        )
    case = frozen_case(args.lock)
    reader = Reader(SOURCES[case["source"]][1])
    key = openai_key()
    if not key:
        raise RuntimeError("Missing provider credential")
    args.first_triplet.mkdir(mode=0o700, exist_ok=False)
    for arm in ARMS:
        receipt = Receipt(args.first_triplet / f"{arm}.json", arm, key)
        if arm == "whiteboxx":
            with live_lake():
                lake = partial(
                    reader.call,
                    meter=partial(reader_meter, receipt),
                    on_unsent=receipt.record_unsent,
                )
                result = run_attempt(case, arm, receipt.send, lake=lake)
        else:
            result = run_attempt(case, arm, receipt.send)
        receipt.finish(result)
        print(arm, receipt.data["state"], receipt.data["usd"], flush=True)


if __name__ == "__main__":
    main()
