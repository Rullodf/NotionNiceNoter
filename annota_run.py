"""Collects what is new in one repository and hands it to the annota skill. Replaces Invoke-Annota.ps1.

  python annota_run.py <repo> [--trigger hourly|close|manual] [--backfill] [--dry-run] [--test-flow F] [--save-payload FILE]

--dry-run previews in out\\ without calling Claude or advancing the state. --test-flow is a real run limited to
one flow: it ignores dryRun in config and leaves the state untouched (except the page context).
--save-payload is like --dry-run but writes the payload (without sessions) to FILE.
"""
import argparse
import sys

from annota import runner


def main(argv=None):
    p = argparse.ArgumentParser(description="Annotates one repository.")
    p.add_argument("repo")
    p.add_argument("--trigger", default="manual", type=str.lower, choices=["hourly", "close", "manual"])
    p.add_argument("--backfill", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--test-flow", default="")
    p.add_argument("--save-payload", default="")
    a = p.parse_args(argv)
    return runner.run(a.repo, a.trigger, a.backfill, a.dry_run, a.test_flow, a.save_payload)


if __name__ == "__main__":
    sys.exit(main())
