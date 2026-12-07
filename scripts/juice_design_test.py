#!/usr/bin/env python3
"""Manual, opt-in Juice design test. Not called by the Horizon build."""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

BASE = "https://api.tryjuice.ai/v1"
REFERENCE = "ailina-horizon-design-test-v1"
PROMPT = """Create a responsive Russian-language editorial AI news digest, AiLina / Horizon.
Restrained lavender/violet palette, large readable typography, news photography above headlines,
balanced editorial grid, accessible contrast, mobile-first iPhone layout. Include priority TAAFT
news, AI tools, AI devices, research and archive. Use fictional sample content explicitly marked
as DEMO, not actual reporting. No invented statistics. No external data or user information.
Create a standalone HTML design concept, not a production replacement."""

def request(key, path, method="GET", payload=None, idem=None, raw=False):
    headers = {"Authorization": "Bearer " + key,
               "Accept": "text/html" if raw else "application/json"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if idem:
        headers["Idempotency-Key"] = idem
    req = Request(BASE + path, headers=headers, method=method,
                  data=json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None)
    try:
        with urlopen(req, timeout=30) as response:
            data = response.read()
        return data if raw else json.loads(data)
    except HTTPError as exc:
        raise RuntimeError(f"Juice HTTP {exc.code}; check API access, credits or job status.") from None
    except URLError:
        raise RuntimeError("Cannot connect to Juice.") from None

def run(key, *, generate=False, job_id=None, output="horizon_juice_demo.html",
        call=request, sleep=time.sleep, clock=time.monotonic):
    if not key.startswith("ms_live_"):
        raise RuntimeError("Set Gpt to a valid Juice API key in the trusted runtime.")
    if generate and job_id:
        raise ValueError("Choose either --generate or --job-id.")
    call(key, "/me")
    print("Juice authentication OK.")
    if not generate and not job_id:
        return
    if generate:
        job = call(key, "/generations", "POST",
                   {"model": "juice-1", "prompt": PROMPT, "count": 1,
                    "external_reference": REFERENCE}, idem=REFERENCE)
        job_id = job["id"]
    if not isinstance(job_id, str) or not re.fullmatch(r"gen_[A-Za-z0-9]+", job_id):
        raise RuntimeError("Unexpected generation ID.")
    print("Generation ID:", job_id, flush=True)
    deadline = clock() + 480
    while clock() < deadline:
        job = call(key, "/generations/" + job_id)
        status = job.get("status")
        print("Status:", status, flush=True)
        if status == "completed":
            html = call(key, "/generations/" + job_id + "/html", raw=True)
            Path(output).write_bytes(html)
            print("Saved untrusted design HTML:", output)
            return
        if status in ("failed", "canceled", "deleted"):
            raise RuntimeError("Generation ended: " + status)
        if status not in ("pending", "processing"):
            raise RuntimeError("Unexpected job status.")
        sleep(8)
    raise RuntimeError("Polling timed out; resume with --job-id " + job_id)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--generate", action="store_true", help="Start ONE potentially billable design")
    mode.add_argument("--job-id", help="Resume a generation, without creating another")
    parser.add_argument("--output", default="horizon_juice_demo.html")
    args = parser.parse_args()
    try:
        run(os.environ.get("Gpt", "").strip(), generate=args.generate,
            job_id=args.job_id, output=args.output)
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        print("Error:", exc, file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
