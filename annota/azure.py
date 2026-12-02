"""Azure Functions: per stage, the base URL of the function app and the configuration, read from that stage's branch.

The URL is the swagger "servers" entry of the environment, else functionAppName of pom.xml with ${env},
plus routePrefix of host.json ("api" when missing). Port of Get-AzureStages in Invoke-Annota.ps1.
"""
import re

from . import gitio
from .util import CIDict, as_list, contains_ci, like

STAGE_ENV = {"dev": "dev", "preprod": "preprod", "release": "prod"}


def stages(repo):
    """stage -> {present, exposedBase, values}."""
    res = CIDict()
    overlays = repo.cfg.get("fluxOverlays") or {}
    for stage, refs in repo.stage_refs.items():
        ref = refs[0] if refs else None
        env = as_list(overlays.get(stage))[0] if overlays.get(stage) else STAGE_ENV.get(stage.lower())
        env = env or ""
        e = CIDict(present=bool(ref), exposedBase="", values=CIDict())
        if ref:
            def show(f):
                return gitio.text(repo.path, ["show", f"{ref}:{f}"], soft=True)

            files = gitio.lines(repo.path, ["ls-tree", "-r", "--name-only", ref], soft=True)
            host = ""
            swagger = next((f for f in files if like(f, f"src/main/resources/swagger/{env}/*.y*ml")), None)
            m = re.search(r"^\s*-\s*url:\s*(https?://\S+)", show(swagger), re.I | re.M) if swagger else None
            if m:
                host = m.group(1).rstrip("/")
            else:
                m = re.search(r"<functionAppName>([^<]+)</functionAppName>", show("pom.xml"), re.I)
                if m:
                    host = "https://" + re.sub(r"\$\{env\}", lambda _: env, m.group(1).strip(), flags=re.I) + ".azurewebsites.net"
            prefix = "api"
            m = re.search(r'"routePrefix"\s*:\s*"([^"]*)"', show("host.json"), re.I)
            if m:
                prefix = m.group(1).strip("/")
            if host:
                e["exposedBase"] = "/".join(x for x in (host, prefix) if x)
            for f in ("src/main/resources/application.properties", f"src/main/resources/application-{env}.properties"):
                if not contains_ci(files, f):
                    continue
                for l in re.split(r"\r?\n", show(f)):
                    m = re.match(r"^\s*([^#!\s=:][^=:\s]*)\s*[=:]\s*(.*)$", l, re.I)
                    if m:
                        e["values"][m.group(1)] = m.group(2).strip()
        res[stage] = e
    return res
