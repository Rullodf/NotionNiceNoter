"""Links a Jira ticket to a flow; several tickets are separated by commas. Replaces the previous value.

  python set_ticket.py --module <api-*> --flow <flow> --ticket <key or link>[,<key>...]

Replaces Set-Ticket.ps1. Accepts keys and Jira links, stores only the keys in tickets.json.
"""
import argparse
import re
import sys

from annota import config, gitio
from annota.flows import FlowScan
from annota.payload import to_json
from annota.runner import Mutex
from annota.flows import unique
from annota.util import BASE, CIDict, dotnet_strip, like, read_json, write_text

TICKET = re.compile(r"^(?:https?://\S+/browse/)?([A-Za-z][A-Za-z0-9_]*-\d+)(?:[?#/]\S*)?$", re.I)


def keys_of(text):
    keys = []
    for t in (x for x in re.split(r"[,\s]+", text) if x):
        m = TICKET.match(t)
        if not m:
            raise ValueError(f"'{t}' is not a Jira ticket")
        keys.append(m.group(1).upper())
    return unique(keys)


def azure_flow(cfg, module, name):
    """The flow of an Azure function of the module (functions with the same number are one flow), or None."""
    repo = next((p for p in config.module_repos(cfg) if p.name.lower() == module.lower()), None)
    if repo is None:
        return None
    scan = FlowScan(gitio.Repo(repo, cfg))
    scan.find(["HEAD"], worktree=True, names_only=True)
    flows = scan.aliases.get(name)
    if flows and len(flows) > 1:
        raise ValueError(f"'{name}' belongs to several flows: {', '.join(flows)}. Give one of them")
    return flows[0] if flows else None


def set_ticket(module, flow, ticket, base=BASE):
    cfg = config.load(base)
    if not like(module, cfg.get("modulePattern") or ""):
        raise ValueError(f"'{module}' is not a module ({cfg.get('modulePattern')})")
    flow = dotnet_strip(flow)
    flow = azure_flow(cfg, module, flow) or re.sub(r"_(Manually|Scheduler)$", "", flow)
    if not flow:
        raise ValueError("empty flow name")
    keys = keys_of(ticket)
    if not keys:
        raise ValueError("no ticket given")
    file = base / "tickets.json"
    mutex = Mutex("Local\\Annota-Tickets")
    try:
        if not mutex.acquire(10000):
            raise RuntimeError("tickets.json is locked")
        data = read_json(file) if file.exists() else CIDict()
        if module not in data:
            data[module] = CIDict()
        # A replaced flow moves to the end, as Add-Member -Force does.
        data[module].pop(flow, None)
        data[module][flow] = ", ".join(keys)
        write_text(file, to_json(data))
    finally:
        mutex.close()
    return f"{module} / {flow}: {', '.join(keys)}"


def main(argv=None):
    p = argparse.ArgumentParser(description="Links Jira tickets to a flow.")
    p.add_argument("--module", required=True)
    p.add_argument("--flow", required=True)
    p.add_argument("--ticket", required=True)
    a = p.parse_args(argv)
    try:
        print(set_ticket(a.module, a.flow, a.ticket))
    except (ValueError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
