"""Finish only the frozen plain-web screen with traceable, non-retried requests."""

import argparse
import asyncio
import json
import time
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import httpx

from benchmark import ROOT, run_attempt
from run_checkpoint import Receipt, bill, digest, frozen_case, openai_key, save

ENDPOINT = "https://api.openai.com/v1/responses"
TERMINAL_EVENTS = {"response.completed", "response.incomplete", "response.failed"}


async def response_stream(http, request, key, client_id, on_headers, on_event):
    headers = {"Authorization": f"Bearer {key}", "X-Client-Request-Id": client_id}
    async with http.stream("POST", ENDPOINT, json=request, headers=headers) as incoming:
        on_headers(incoming)
        incoming.raise_for_status()
        data = []
        async for line in incoming.aiter_lines():
            if line.startswith("data:"):
                data.append(line.removeprefix("data:").lstrip(" "))
                continue
            if line or not data:
                continue
            payload = "\n".join(data)
            data.clear()
            if payload == "[DONE]":
                break
            event = json.loads(payload)
            on_event(event)
            if event["type"] in TERMINAL_EVENTS:
                return event["response"]
            if event["type"] == "error":
                raise RuntimeError(
                    "OpenAI returned a stream error before usage settled"
                )
    raise RuntimeError("OpenAI ended the stream without final usage")


class StreamingReceipt(Receipt):
    price = staticmethod(bill)

    def send(self, payload):
        client_id = str(uuid4())
        request = {**payload, "stream": True}
        event = self.begin(
            "model",
            {
                "request": request,
                "client_request_id": client_id,
                "stage": "awaiting_headers",
            },
        )

        def on_headers(incoming):
            event.update(
                request_id=incoming.headers.get("x-request-id"),
                http_status=incoming.status_code,
                stage="awaiting_terminal_event",
                headers_after_seconds=round(time.monotonic() - self.start, 3),
            )
            save(self.path, self.data)

        def on_event(item):
            if item["type"] == "response.created":
                event["response_id"] = item["response"]["id"]
            if item["type"] in {"response.created", "error"}:
                event["last_event"] = item["type"]
                save(self.path, self.data)

        async def receive():
            async with (
                asyncio.timeout(self.remaining()),
                httpx.AsyncClient(
                    transport=httpx.AsyncHTTPTransport(retries=0), timeout=None
                ) as http,
            ):
                return await response_stream(
                    http, request, self.key, client_id, on_headers, on_event
                )

        try:
            result = asyncio.run(receive())
            event.update(
                response=result, stage="settling_usage", response_id=result.get("id")
            )
            save(self.path, self.data)
            self.settle(event, self.price(result))
        except (
            TimeoutError,
            httpx.HTTPError,
            ValueError,
            KeyError,
            RuntimeError,
        ) as error:
            if event["state"] != "settled":
                event.update(state="usage_unknown", failure=type(error).__name__)
                self.data.update(
                    state="provider_usage_unknown",
                    answer="",
                    confirmed_usd=str(
                        sum(
                            (
                                Decimal(item["usd"])
                                for item in self.data["calls"]
                                if "usd" in item
                            ),
                            Decimal(0),
                        )
                    ),
                    elapsed_seconds=round(time.monotonic() - self.start, 3),
                )
                save(self.path, self.data)
            raise
        return result


def pending_web_cases(cases, previous_dir, output) -> Iterator[tuple[str, Path]]:
    """Skip only settled requests. Fail closed on an unconfirmed submitted request."""
    if not previous_dir.is_dir():
        raise ValueError("The original attempt directory is missing")
    pending = []
    for case in cases:
        name = f"{case}-web.json"
        old, new = previous_dir / name, output / name
        if old.exists() and new.exists():
            raise ValueError(f"Two first-attempt receipts exist for {case}")
        current = old if old.exists() else new
        if current.exists():
            receipt = json.loads(current.read_text())
            if (
                receipt["arm"] != "web"
                or "answer" not in receipt
                or not receipt["calls"]
                or any(item["state"] != "settled" for item in receipt["calls"])
            ):
                raise RuntimeError(f"Unresolved plain-web receipt for {case}")
        else:
            pending.append((case, new))
    yield from pending


def collect(lock_path, output):
    lock = json.loads(lock_path.read_text())
    directory = ROOT / lock["bank"]
    original = ROOT / lock["original_attempts"]
    for name, expected in lock["sha256"].items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"Frozen web-screen input differs: {name}")
    cases = {
        name: frozen_case(directory / f"{name}.lock.json") for name in lock["order"]
    }
    prior = ROOT / lock["existing_web"]["path"]
    if digest(prior) != lock["existing_web"]["sha256"]:
        raise ValueError("The existing plain-web receipt differs from the freeze")
    output.mkdir(mode=0o700, exist_ok=True)
    pending = list(pending_web_cases(cases, original, output))
    if not pending:
        print("No pending plain-web requests.")
        return
    key = openai_key()
    if not key:
        raise RuntimeError("Missing OpenAI credential")
    for name, target in pending:
        case = cases[name]
        earlier = None
        if previous := case.get("previous"):
            old = original / f"{previous}-web.json"
            earlier_path = old if old.exists() else output / f"{previous}-web.json"
            earlier = json.loads(earlier_path.read_text())["answer"]
        receipt = StreamingReceipt(target, "web", key)
        receipt.finish(run_attempt(case, "web", receipt.send, previous=earlier))
        print(name, receipt.data["state"], receipt.data["usd"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lock", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    collect(args.lock, args.output)


if __name__ == "__main__":
    main()
