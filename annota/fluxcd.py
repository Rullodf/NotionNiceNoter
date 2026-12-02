"""Reads a module's Kustomize overlays from fluxcd. Read only: fetch, ls-tree, grep and show, never the working tree.

Port of Annota.Flux.ps1. PowerShell -match and -replace ignore case: the same patterns use re.I here.
"""
import os
import re
import time

from . import gitio
from .util import CIDict, as_list, contains_ci, culture_sorted, dotnet_escape, like, write_log

I = re.IGNORECASE
_DOC_SPLIT = re.compile(r"^---.*$", re.M)


def is_safe_value(key, value):
    """Only addresses and triggers may reach the notes: no credentials, databases or caches."""
    if not value:
        return False
    if not re.search(r"URL|URI|HOST|PATH|ENDPOINT|SHARE|FILENAME|CRON|ENABLED|^APPLICATION_ENV$", key, I):
        return False
    if re.search(r"SQL|JDBC|DATASOURCE|REDIS|PASSW|SECRET|CREDENTIAL|CONNECTION|USER|_KEY|APIKEY|OCP|OTEL", key, I):
        return False
    if re.search("TOKEN", key, I) and not re.search(r"_(URL|URI|PATH)$", key, I):
        return False
    if re.search(r"^jdbc:|AccountKey|SharedAccess|://[^/\s]*:[^/\s]*@|://[^/\s]*@|[?&;](sig|code|key|token|password|pwd|secret|subscription-key|api[_-]?key)=", value, I):
        return False
    return True


def yaml_scalar(v):
    v = v.strip()
    m = re.match(r'^"([^"]*)"', v)
    if m:
        return m.group(1)
    m = re.match(r"^'([^']*)'", v)
    if m:
        return m.group(1)
    return re.sub(r"\s+#.*$", "", v).strip()


def add_values(text, deployment, maps, values, replicas):
    """Applies the values of one YAML file that belong to the module. replicas is a one-item list."""
    for doc in _DOC_SPLIT.split(text):
        lines = re.split(r"\r?\n", doc)
        name = ""
        m = re.search(r"^metadata:\s*\r?\n(?:\s+.*\r?\n)*?\s{2}name:\s*(\S+)", doc, I | re.M)
        if m:
            name = m.group(1).strip('"')
        if re.search(r"^kind:\s*ConfigMap\s*$", doc, I | re.M) and contains_ci(maps, name):
            inside = False
            for l in lines:
                if re.search("^data:", l, I):
                    inside = True
                elif re.search(r"^\S", l) and not re.search("^#", l):
                    inside = False
                elif inside:
                    m = re.search(r"^  ([A-Za-z0-9_.-]+):(.*)$", l, I)
                    if m:
                        values[m.group(1)] = yaml_scalar(m.group(2))
        elif re.search(r"^kind:\s*Deployment\s*$", doc, I | re.M) and name.lower() == (deployment or "").lower():
            m = re.search(r"^  replicas:\s*(\d+)", doc, I | re.M)
            if m:
                replicas[0] = int(m.group(1))
            for i in range(len(lines) - 1):
                m = re.search(r"^\s+- name:\s*([A-Z][A-Z0-9_]*)\s*$", lines[i], I)
                if m:
                    v = re.search(r"^\s+value:(.*)$", lines[i + 1], I)
                    if v:
                        values[m.group(1)] = yaml_scalar(v.group(1))
        elif re.search(r"^kind:\s*Kustomization\s*$", doc, I | re.M):
            section = cmap = ""
            for l in lines:
                m = re.search(r"^([A-Za-z]+):", l, I)
                if m:
                    section, cmap = m.group(1), ""
                elif section.lower() == "configmapgenerator":
                    m1 = re.search(r"^\s*- name:\s*(\S+)", l, I)
                    m2 = None if m1 else re.search(r"^\s+name:\s*(\S+)", l, I)
                    if m1 or m2:
                        cmap = (m1 or m2).group(1)
                    elif contains_ci(maps, cmap):
                        m = re.search(r'^\s+- "?([A-Za-z0-9_.-]+)=(.*?)"?\s*$', l, I)
                        if m:
                            values[m.group(1)] = m.group(2)


def _fetch_if_old(path, what, module, base):
    """Several modules run in a row: one fetch every ten minutes is enough."""
    head = os.path.join(path, ".git", "FETCH_HEAD")
    if not os.path.exists(head) or os.path.getmtime(head) < time.time() - 600:
        try:
            gitio.fetch(path)
        except Exception as e:
            write_log(f"{module}: {what} fetch failed, using local data: {e}", base)


def stages(cfg, module, base):
    """stage -> {present, tag, values}, or None when fluxcd cannot be read."""
    path, ref = cfg.get("fluxPath"), cfg.get("fluxRef")
    if not path or not os.path.exists(os.path.join(path, ".git")):
        return None
    _fetch_if_old(path, "fluxcd", module, base)
    every = gitio.lines(path, ["ls-tree", "-r", "--name-only", ref, "--", "namespaces"])
    if not every:
        raise RuntimeError(f"fluxcd: no namespaces in {ref}")

    def show(f):
        return gitio.text(path, ["show", f"{ref}:{f}"])

    res = CIDict()
    overlays = cfg.get("fluxOverlays") or {}
    for s in overlays:
        res[s] = CIDict(present=False, tag="-", values=CIDict())
    image = "/" + dotnet_escape(module)
    hits = [h[len(ref) + 1:] for h in gitio.lines(path, ["grep", "-lE", f"image: .*{image}(:|$)", ref, "--", "namespaces"], soft=True)]
    for file in hits:
        m = re.search(r"^(namespaces/[^/]+/workloads)/base/", file, I)
        if not m:
            continue
        root = m.group(1)
        docs = [d for d in _DOC_SPLIT.split(show(file))
                if re.search(rf"image:\s*\S*{image}(:|\s)", d, I) and re.search(r"^kind:\s*Deployment\s*$", d, I | re.M)]
        if not docs:
            continue
        m = re.search(r"^metadata:\s*\r?\n\s{2}name:\s*(\S+)", docs[0], I | re.M)
        if not m:
            continue
        deployment = m.group(1)
        maps = [x.group(1) for x in re.finditer(r"configMapRef:\s*\r?\n\s*name:\s*(\S+)", docs[0])]
        base_text = [show(f) for f in every if like(f, f"{root}/base/*.y*ml")]
        for s, names in overlays.items():
            for overlay in as_list(names):
                kfile = f"{root}/overlays/{overlay}/kustomization.yaml"
                if not contains_ci(every, kfile):
                    continue
                k = show(kfile)
                # The tag in the overlay is the version of that environment.
                m = re.search(rf"^\s*- name:\s*\S*{image}\s*\r?\n(?:\s+newName:.*\r?\n)?\s+newTag:\s*(\S+)", k, I | re.M)
                if not m:
                    continue
                tag = m.group(1).strip("\"'")
                values, replicas = CIDict(), [1]
                for t in base_text:
                    add_values(t, deployment, maps, values, replicas)
                add_values(k, deployment, maps, values, replicas)
                for f in every:
                    if like(f, f"{root}/overlays/{overlay}/*.y*ml") and f.lower() != kfile.lower() and f.split("/")[-1] in k:
                        add_values(show(f), deployment, maps, values, replicas)
                if replicas[0] < 1:
                    continue
                e = res[s]
                e["present"], e["tag"] = True, tag
                for key in culture_sorted(list(values)):
                    if is_safe_value(key, values[key]):
                        e["values"][key] = values[key]
    return res
