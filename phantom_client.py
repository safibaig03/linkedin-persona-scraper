# """
# PhantomBuster API v2 client.

# Required env vars:
#     PHANTOMBUSTER_API_KEY   — your PB API key
#     PHANTOMBUSTER_AGENT_ID  — the LinkedIn Activity Scraper phantom ID

# The phantom must already be configured in PB with your LinkedIn session cookie.
# This client only handles: launch → poll → download.

# PhantomBuster phantom setup:
#     Use "LinkedIn Activity Scraper" phantom.
#     Set numberOfDaysLimit in phantom settings or pass via argument.
#     The phantom reads profile URLs from its spreadsheet argument.
# """

# from __future__ import annotations

# import csv
# import io
# import os
# import time
# from typing import Optional

# import requests

# PB_BASE = "https://api.phantombuster.com/api/v2"
# POLL_INTERVAL_S = 60
# MAX_WAIT_S = 7200  # 2 hours


# class PhantomError(Exception):
#     pass


# def _headers() -> dict:
#     key = os.environ.get("PHANTOMBUSTER_API_KEY")
#     if not key:
#         raise RuntimeError("Set PHANTOMBUSTER_AGENT_ID in your environment.")
#     return {"X-Phantombuster-Key": key}


# def _agent_id() -> str:
#     agent_id = os.environ.get("PHANTOMBUSTER_AGENT_ID")
#     if not agent_id:
#         raise RuntimeError("Set PHANTOMBUSTER_AGENT_ID in your environment.")
#     return agent_id


# def launch(linkedin_urls: list[str], days: int = 90) -> str:
#     """
#     Launch the phantom with a list of LinkedIn profile URLs.
#     Returns the container ID (used to poll status).
#     """
#     agent_id = _agent_id()
#     payload = {
#         "id": agent_id,
#         "argument": {
#             "profileUrls": linkedin_urls,
#             "numberOfDaysLimit": days,
#         },
#     }
#     resp = requests.post(f"{PB_BASE}/agents/launch", json=payload, headers=_headers(), timeout=30)
#     resp.raise_for_status()
#     data = resp.json()
#     container_id = data.get("containerId")
#     if not container_id:
#         raise PhantomError(f"Launch response missing containerId: {data}")
#     print(f"[phantom] Launched. Container ID: {container_id}")
#     return container_id


# def _get_container_status(container_id: str) -> dict:
#     resp = requests.get(
#         f"{PB_BASE}/containers/fetch",
#         params={"id": container_id},
#         headers=_headers(),
#         timeout=30,
#     )
#     resp.raise_for_status()
#     return resp.json()


# def poll_until_done(container_id: str) -> str:
#     """
#     Poll until the phantom finishes. Returns the result object URL (CSV).
#     Raises PhantomError on failure or timeout.
#     """
#     waited = 0
#     while waited < MAX_WAIT_S:
#         data = _get_container_status(container_id)
#         status = data.get("status", "")
#         print(f"[phantom] Status: {status} ({waited}s elapsed)")

#         if status == "finished":
#             result_url = data.get("resultObject")
#             if not result_url:
#                 raise PhantomError("Phantom finished but no resultObject URL in response.")
#             return result_url

#         if status in ("error", "stopped"):
#             raise PhantomError(f"Phantom ended with status={status}: {data.get('output', '')}")

#         time.sleep(POLL_INTERVAL_S)
#         waited += POLL_INTERVAL_S

#     raise PhantomError(f"Timed out after {MAX_WAIT_S}s waiting for phantom to finish.")


# def download_csv(result_url: str) -> list[dict]:
#     """Download and parse the phantom's CSV output."""
#     # PB result URLs may be relative paths on their CDN
#     if result_url.startswith("/"):
#         result_url = f"https://phantombuster.s3.amazonaws.com{result_url}"
#     resp = requests.get(result_url, timeout=60)
#     resp.raise_for_status()
#     reader = csv.DictReader(io.StringIO(resp.text))
#     return list(reader)


# def run(linkedin_urls: list[str], days: int = 90) -> list[dict]:
#     """
#     Full flow: launch → poll → download CSV rows.
#     Returns raw (un-normalized) rows from PhantomBuster.
#     """
#     container_id = launch(linkedin_urls, days)
#     result_url = poll_until_done(container_id)
#     rows = download_csv(result_url)
#     print(f"[phantom] Downloaded {len(rows)} activity rows.")
#     return rows



"""
PhantomBuster API v2 client — fixed result URL extraction.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import time

import requests

PB_BASE = "https://api.phantombuster.com/api/v2"
POLL_INTERVAL_S = 60
MAX_WAIT_S = 7200


class PhantomError(Exception):
    pass


def _headers() -> dict:
    key = os.environ.get("PHANTOMBUSTER_API_KEY")
    if not key:
        raise RuntimeError("Set PHANTOMBUSTER_API_KEY in your environment.")
    return {"X-Phantombuster-Key": key}


def _agent_id() -> str:
    agent_id = os.environ.get("PHANTOMBUSTER_AGENT_ID")
    if not agent_id:
        raise RuntimeError("Set PHANTOMBUSTER_AGENT_ID in your environment.")
    return agent_id



def launch(linkedin_urls: list[str], days: int = 90) -> str:
    agent_id = _agent_id()

    payload = {
        "id": agent_id,
        "argument": {
            "sessionCookie": os.environ.get("LINKEDIN_COOKIE"),  # ← NEW
            "profileUrls": linkedin_urls,
            "numberOfDaysLimit": days,
        },
    }

    resp = requests.post(f"{PB_BASE}/agents/launch", json=payload, headers=_headers(), timeout=30)
    resp.raise_for_status()
    data = resp.json()
    container_id = data.get("containerId")
    if not container_id:
        raise PhantomError(f"Launch response missing containerId: {data}")
    print(f"[phantom] Launched. Container ID: {container_id}")
    return container_id


def _get_container_status(container_id: str) -> dict:
    resp = requests.get(
        f"{PB_BASE}/containers/fetch",
        params={"id": container_id},
        headers=_headers(),
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _get_agent_output() -> dict:
    resp = requests.get(
        f"{PB_BASE}/agents/fetch-output",
        params={"id": _agent_id(), "mode": "most-recent"},
        headers=_headers(),
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _extract_result_url(data: dict) -> str | None:
    # Try all known field names PB has used across versions
    for key in ("resultObject", "outputObject", "s3Folder", "awsFolder", "output"):
        val = data.get(key)
        if not val or not isinstance(val, str):
            continue
        # If the field IS the URL
        if "phantombuster" in val and (".csv" in val or ".json" in val):
            return val.strip()
        # If it contains an embedded S3 URL (happens in 'output' log text)
        urls = re.findall(
            r"https://phantombuster[^\s\"']+\.(?:csv|json)", val
        )
        if urls:
            return urls[-1]
    return None


def poll_until_done(container_id: str) -> str:
    waited = 0
    while waited < MAX_WAIT_S:
        data = _get_container_status(container_id)
        status = data.get("status", "")
        print(f"[phantom] Status: {status} ({waited}s elapsed)")

        if status == "finished":
            print("[phantom] Full container response (for debugging):")
            print(json.dumps(data, indent=2, default=str))

            result_url = _extract_result_url(data)

            if not result_url:
                print("[phantom] Trying agent fetch-output fallback...")
                try:
                    agent_data = _get_agent_output()
                    print("[phantom] Agent fetch-output response:")
                    print(json.dumps(agent_data, indent=2, default=str))
                    result_url = _extract_result_url(agent_data)
                except Exception as e:
                    print(f"[phantom] fetch-output fallback failed: {e}")

            if not result_url:
                raise PhantomError(
                    "Phantom finished but could not find the CSV result URL.\n"
                    "Look at the full response printed above, find the S3 URL manually,\n"
                    "and run: python -c \"import phantom_client; print(phantom_client.download_csv('PASTE_URL_HERE'))\""
                )

            print(f"[phantom] Result URL: {result_url}")
            return result_url

        if status in ("error", "stopped"):
            raise PhantomError(f"Phantom ended with status={status}: {data.get('output', '')}")

        time.sleep(POLL_INTERVAL_S)
        waited += POLL_INTERVAL_S

    raise PhantomError(f"Timed out after {MAX_WAIT_S}s.")


def download_csv(result_url: str) -> list[dict]:
    if result_url.startswith("/"):
        result_url = f"https://phantombuster.s3.amazonaws.com{result_url}"

    print(f"[phantom] Downloading from: {result_url}")
    resp = requests.get(result_url, timeout=60)
    resp.raise_for_status()

    # PB sometimes returns JSON instead of CSV
    if "json" in resp.headers.get("content-type", "") or resp.text.strip().startswith("["):
        rows = resp.json()
        if isinstance(rows, list):
            return rows
        for key in ("data", "result", "results", "output"):
            if key in rows and isinstance(rows[key], list):
                return rows[key]

    return list(csv.DictReader(io.StringIO(resp.text)))


def run(linkedin_urls: list[str], days: int = 90) -> list[dict]:
    container_id = launch(linkedin_urls, days)
    result_url = poll_until_done(container_id)
    rows = download_csv(result_url)
    print(f"[phantom] Downloaded {len(rows)} activity rows.")
    return rows