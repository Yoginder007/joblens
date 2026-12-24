"""Turn an ``/api/ingest/status`` response (stdin) into GitHub Actions messages.

Failed sources fail the run, so GitHub emails the repository owner. Empty sources
only raise a warning: a company can genuinely have no openings. Only source names
are printed, because workflow logs of a public repository are public.
"""
import json
import sys


def report(status: dict) -> int:
    code = 0
    if status.get("state") != "done":
        print(f"::error::Refresh did not finish (state: {status.get('state', 'unknown')})")
        code = 1
    if status.get("failed"):
        print(f"::error::Sources that could not be read: {', '.join(status['failed'])}")
        code = 1
    if status.get("empty"):
        print(f"::warning::Sources with no matching jobs: {', '.join(status['empty'])}")
    if not code:
        print("All sources were read.")
    return code


if __name__ == "__main__":
    sys.exit(report(json.load(sys.stdin)))
