"""The daily and weekly work on the live server, started by .github/workflows/maintenance.yml:

    python scripts/maintenance.py refresh    read the free sources
    python scripts/maintenance.py paid       search LinkedIn and Indeed (the server allows it once a week)
    python scripts/maintenance.py alerts     send the job alerts that are due

Each wakes the server, starts the task there, waits for its end and reports. When
something went wrong it ends with an error, so GitHub tells the owner by email.

Needs API (the server's address) and SCRAPER_API_KEY in the environment. Everything it
prints is public, so it prints names of sources and numbers only.
"""
import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ASK_EVERY_S = 20
LONGEST_REFRESH_S = 40 * 60
LONGEST_WAIT_FOR_VECTORS_S = 20 * 60


class Failed(Exception):
    pass


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    """Ask the server. Its tasks may be started twice without harm, so all calls are repeated
    when they fail."""
    request = Request(
        f"{os.environ['API']}/api/{path}", method=method, data=json.dumps(body or {}).encode() if method == "POST" else None,
        headers={"X-API-Key": os.environ["SCRAPER_API_KEY"], "Content-Type": "application/json"},
    )
    problem = ""
    for _ in range(4):
        try:
            with urlopen(request, timeout=300) as reply:
                return reply.status, json.load(reply)
        except HTTPError as error:
            if error.code < 500:
                return error.code, {}
            problem = f"HTTP {error.code}"
        except (URLError, TimeoutError, ConnectionError, ValueError) as error:
            problem = type(error).__name__
        time.sleep(15)
    raise Failed(f"The server doesn't answer /api/{path}: {problem}")


def wake() -> None:
    """The free server sleeps when nobody visits. Starting takes it one or two minutes."""
    for _ in range(20):
        try:
            with urlopen(f"{os.environ['API']}/api/alive", timeout=60):
                return
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(15)
    raise Failed("The server doesn't wake up")


# ── Refresh ──────────────────────────────────────────────────────────────────

def refresh(tier: str) -> None:
    code, answer = call("POST", "ingest", {"tier": tier})
    if code == 409:
        print("Another refresh is running already.")
        other = wait_for_the_end()
        if other["tier"] in (tier, "all"):
            return report(other)
        code, answer = call("POST", "ingest", {"tier": tier})
    if code == 200:
        early = ", ".join(answer["too_early"])
        print(f"::notice::Nothing to do. {f'Searched less than a week ago: {early}' if early else 'No source is set up.'}")
        return None
    if code != 202:
        raise Failed(f"The server refused to start the refresh: HTTP {code}")
    print(f"Reading {len(answer['sources'])} sources …")
    return report(wait_for_the_end())


def wait_for_the_end() -> dict:
    """These questions also keep the server awake."""
    end = time.monotonic() + LONGEST_REFRESH_S
    while time.monotonic() < end:
        code, status = call("GET", "ingest/status")
        if code != 200:
            raise Failed(f"The server refused to show the refresh: HTTP {code}")
        if status["state"] != "running":
            return status
        time.sleep(ASK_EVERY_S)
    raise Failed("The refresh takes too long")


def report(status: dict) -> None:
    lines = ["| Source | Read | Kept | New | Closed | Not usable | Problem |", "|---|--:|--:|--:|--:|--:|---|"]
    for one in sorted(status["results"], key=lambda one: one["source"].lower()):
        numbers = [str(one[name]) for name in ("read", "found", "inserted", "closed", "skipped")]
        lines.append(f"| {' | '.join([one['source'], *numbers, one['problem'] or ''])} |")
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")

    failed = [one["source"] for one in status["results"] if one["problem"] and not one["read"]]
    partly = [one["source"] for one in status["results"] if one["problem"] and one["read"]]
    empty = [one["source"] for one in status["results"] if not one["problem"] and not one["found"]]
    if partly:
        print(f"::warning::Sources that were read only partly: {', '.join(partly)}")
    if empty:
        print(f"::warning::Sources without a matching job: {', '.join(empty)}")
    if status["state"] != "done":
        raise Failed(f"The refresh didn't finish: {status['state']}")
    wait_for_vectors(status["outdated_vectors"])
    if failed:
        raise Failed(f"Sources that couldn't be read: {', '.join(failed)}")


def wait_for_vectors(left: int) -> None:
    """After a refresh the server makes the vectors of the new texts, as long as it is awake."""
    end = time.monotonic() + LONGEST_WAIT_FOR_VECTORS_S
    fewest, since = left, time.monotonic()
    while left and time.monotonic() < end and time.monotonic() - since < 4 * 60:
        time.sleep(ASK_EVERY_S)
        left = call("GET", "ingest/status")[1].get("outdated_vectors", left)
        if left < fewest:
            fewest, since = left, time.monotonic()
    if left:
        print(f"::notice::{left} jobs still wait for their vector. The server goes on after its next start.")


# ── Alerts ───────────────────────────────────────────────────────────────────

def alerts() -> None:
    """Each alert knows itself when it is due. What fails is tried again tomorrow."""
    code, result = call("POST", "maintenance/alerts")
    if code != 200:
        raise Failed(f"The server refused to send the alerts: HTTP {code}")
    print(f"Sent: {result['sent']}, nothing new: {result['nothing_new']}, failed: {result['failed']}")
    if result["email"] != "on":
        print("::notice::Email alerts are switched off (DEPLOY.md, step 8)")
    if result["failed"]:
        raise Failed("Some alerts couldn't be sent")


TASKS = {"refresh": lambda: refresh("free"), "paid": lambda: refresh("paid"), "alerts": alerts}


def main(task: str) -> int:
    try:
        wake()
        TASKS[task]()
    except Failed as problem:
        print(f"::error::{problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
