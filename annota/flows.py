"""Which flow a file belongs to. No naming convention is assumed.

From each @LogFlow (AKS) or @FunctionName (Azure Functions) class, the flow takes the classes it uses and the
implementations of the interfaces it reaches, inside the module; a file reached by more than maxFlowsPerFile
flows is infrastructure and is neither assigned nor crossed. A changed configuration key goes to the flows
whose code reads it. Then the branches in flows.json, then the only flow of a working branch.
Azure Functions with the same number in the name are one flow (see _group_functions).

Port of the flow functions of Invoke-Annota.ps1 (Find-Flows, Get-FlowNames and their helpers).
"""
import os
import re
from collections import deque
from pathlib import Path

from . import gitio
from .util import CIDict, as_list, contains_ci, like

I = re.IGNORECASE
UNCLASSIFIED = "Da classificare"
_FLOW_ANNOTATION = re.compile(r"@(LogFlow|FunctionName)\s*\(([^)]*)\)")
_CLASS_NAME = re.compile(r"\b[A-Z]\w*\b")
# The numbers of an Azure function name: the first number with no letter attached, and the ones joined to it by "_".
_NUMBERS = re.compile(r"(?<![A-Za-z0-9])\d+(?:_\d+)*(?![A-Za-z0-9])")
_TRIGGER = re.compile(r"@(Timer|Http|ServiceBus\w*)Trigger\b")
_TRIGGER_SUFFIX = re.compile(r"_(Scheduler|JMS|Http|SB|ServiceBus)$", re.IGNORECASE)


def unique(items):
    """Select-Object -Unique on strings: case-sensitive, first occurrence kept."""
    seen, res = set(), []
    for i in items:
        if i not in seen:
            seen.add(i)
            res.append(i)
    return res


def _stem(path):
    return os.path.splitext(re.split(r"[\\/]", path)[-1])[0]


class Flow:
    def __init__(self, name, paths, branches, text):
        self.name, self.paths, self.branches, self.text = name, paths, branches, text

    def has_file(self, file):
        f = "/" + file
        return any(p in f for p in self.paths)

    def __repr__(self):
        return f"Flow({self.name!r})"


class FlowScan:
    """Flows of one repository and the flow of each changed file. find() fills self.flows."""

    def __init__(self, repo, flow_map=None):
        self.repo = repo
        self.flow_map = flow_map or CIDict()
        self.max_flows = repo.cfg.get("maxFlowsPerFile") or 3
        self.flows = []
        self.platforms = CIDict()
        self.aliases = CIDict()  # Azure function name -> its flows (see _group_functions)
        self._functions = []
        self._triggers = CIDict()
        self._hubs = set()  # files shared by too many flows on any ref scanned
        self._sources = CIDict()
        self._keys = CIDict()
        self._branch_flows = CIDict()

    # ------------------------------------------------------------------ flow of a file
    def path_flows(self, files):
        return [f.name for f in self.flows if any(f.has_file(x) for x in files)]

    def flow_names(self, files, branch, sha=None):
        """Order: files of the flow, configuration keys it reads, flows.json, then the only flow of a working branch."""
        hits = self.path_flows(files)
        if sha:
            for file in files:
                if re.search(r"^src/main/resources/[^/]*\.(properties|ya?ml)$", file, I):
                    for k in self.config_keys(sha, file):
                        hits += self.key_flows(k)
        hits = unique(h for h in hits if h)
        if not hits:
            hits = [f.name for f in self.flows if contains_ci(f.branches, branch)]
        if not hits and branch:
            only = self.branch_flows(branch)
            if len(only) == 1:
                hits = only
        return hits or [UNCLASSIFIED]

    def branch_flows(self, branch):
        """Flows touched by the commits of a working branch that are not on a shared or ignored branch."""
        if branch in self._branch_flows:
            return self._branch_flows[branch]
        res = []
        repo = self.repo
        if not repo.is_shared(branch) and not repo.is_ignored(branch):
            ref = next((r for r in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}") if repo.tips.get(r)), None)
            if ref:
                base = ["^" + repo.tips[r] for r in repo.tips
                        if repo.is_shared(gitio.branch_name(r)) or repo.is_ignored(gitio.branch_name(r))]
                files = unique(gitio.lines(repo.path, ["log", "--no-merges", "--name-only", "--format=", repo.tips[ref]] + base + ["--"]))
                res = unique(self.path_flows(files))
        self._branch_flows[branch] = res
        return res

    # ------------------------------------------------------------------ configuration keys
    @staticmethod
    def yaml_key(lines, n):
        """Dotted path of the YAML key at line n (0-based)."""
        stack = []
        for i in range(0, min(n + 1, len(lines))):
            m = re.match(r"^(\s*)(?:-\s+)?([\w.\-]+)\s*:", lines[i])
            if m:
                indent = len(m.group(1))
                while stack and stack[-1][0] >= indent:
                    stack.pop()
                stack.append((indent, m.group(2)))
        return ".".join(k for _, k in stack)

    def config_keys(self, sha, file):
        """Changed keys of a configuration file in a commit, as dotted paths."""
        cache_id = f"{sha}:{file}"
        if cache_id in self._keys:
            return self._keys[cache_id]
        path = self.repo.path
        keys = []
        diff = gitio.lines(path, ["show", "-U0", "--format=", "--no-color", "--no-ext-diff", sha, "--", file], soft=True)
        if like(file, "*.properties"):
            for l in diff:
                m = re.match(r"^[+-](?![+-])\s*([A-Za-z0-9_.\-\[\]]+)\s*[=:]", l, I)
                if m:
                    keys.append(m.group(1))
        else:
            new = re.split(r"\r?\n", gitio.text(path, ["show", f"{sha}:{file}"], soft=True))
            old = re.split(r"\r?\n", gitio.text(path, ["show", f"{sha}^:{file}"], soft=True))
            for l in diff:
                m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", l)
                if not m:
                    continue
                os_, oc = int(m.group(1)), int(m.group(2)) if m.group(2) else 1
                ns, nc = int(m.group(3)), int(m.group(4)) if m.group(4) else 1
                keys += [self.yaml_key(old, os_ - 1 + i) for i in range(oc)]
                keys += [self.yaml_key(new, ns - 1 + i) for i in range(nc)]
        res = unique(k for k in keys if k)
        self._keys[cache_id] = res
        return res

    def key_flows(self, key):
        """Flows whose code reads a key, or its longest prefix with at least two parts (@Value, @ConfigurationProperties).

        Spring relaxed binding: case, dashes and underscores are ignored. A key read by many flows is infrastructure.
        """
        seg = key.split(".")
        for n in range(len(seg), 1, -1):
            p = re.sub(r"[-_]", "", ".".join(seg[:n]).lower())
            rx = re.compile('["{]' + re.escape(p) + '["}.:]', I)
            hits = [f.name for f in self.flows if f.text and rx.search(f.text)]
            if hits:
                return hits if len(hits) <= self.max_flows else []
        return []

    # ------------------------------------------------------------------ flows from the code
    def _flows_in_file(self, file, text, ref, found):
        """Flow names declared in a file: @LogFlow flowId (AKS) and @FunctionName (Azure Functions)."""
        names = []
        matches = list(_FLOW_ANNOTATION.finditer(text))
        for i, m in enumerate(matches):
            kind, arg = m.group(1), m.group(2)
            if kind == "LogFlow":
                a = re.search(r"flowId\s*=\s*([^,]+)", arg, I)
                if a:
                    arg = a.group(1)
            arg = re.sub(r"^value\s*=\s*", "", arg.strip(), flags=I)
            name = ""
            q = re.match(r'^"([^"]+)"', arg, I)
            c = None if q else re.match(r"^(?:(\w+)\.)?(\w+)$", arg, I)
            if q:
                name = q.group(1)
            elif c:
                # Constant: look in the named class, otherwise in this file.
                cls, const, where = c.group(1), c.group(2), text
                if cls:
                    hit = [x for x in gitio.lines(self.repo.path, ["ls-tree", "-r", "--name-only", ref], soft=True) if like(x, f"*/{cls}.java")]
                    if hit:
                        where = gitio.text(self.repo.path, ["show", f"{ref}:{hit[0]}"], soft=True)
                v = re.search(rf'\b{const}\s*=\s*"([^"]+)"', where, I)
                if v:
                    name = v.group(1)
            if not name or re.search(r"^(liveness|readiness|swaggerDocument)$", name, I):
                continue
            if kind == "LogFlow":
                # The same flow has one id per trigger.
                name = re.sub(r"_(Manually|Scheduler)$", "", name)
                p = re.search(r"(/flow/[^/]+/)", "/" + file, I)
                path = p.group(1) if p else "/" + re.split(r"[\\/]", file)[-1]
            else:
                p = re.search(r"^[A-Za-z]+_\d+_", name, I)
                path = "/" + (p.group(0) if p else name)
                # The trigger of the function: the first one up to the next annotation.
                t = _TRIGGER.search(text, m.end(), matches[i + 1].start() if i + 1 < len(matches) else len(text))
                self._triggers[name] = t.group(1).lower() if t else ""
            self.platforms[name] = "AKS" if kind == "LogFlow" else "Azure Functions"
            paths = found.setdefault(name, [])
            if path not in paths:
                paths.append(path)
            names.append(name)
        return names

    def java_sources(self, ref):
        """Java sources of a ref ('' = working tree), read in one git call."""
        path = self.repo.path
        if not ref:
            res = CIDict()
            for f in gitio.lines(path, ["ls-files", "-co", "--exclude-standard", "--", "src/main/*.java"], soft=True):
                full = Path(path) / f
                if full.is_file():
                    res[f] = full.read_bytes().decode("utf-8-sig", "replace")
            return res
        if ref in self._sources:
            return self._sources[ref]
        files = [f for f in gitio.lines(path, ["ls-tree", "-r", "--name-only", ref, "--", "src/main"], soft=True) if like(f, "*.java")]
        res = gitio.read_blobs(path, ref, files)
        self._sources[ref] = res
        return res

    def flow_files(self, sources, roots):
        """Files of each flow: classes reachable from its entry points through the names they use, plus the
        implementations of the interfaces they reach. A file reached by too many flows is infrastructure:
        it belongs to none and is not crossed, so it cannot join unrelated flows."""
        by_name = CIDict()
        for f in sources:
            by_name.setdefault(_stem(f), []).append(f)
        edges, impl = CIDict(), CIDict()
        for f in sources:
            t = re.sub(r"/\*.*?\*/", "", sources[f], flags=re.S | I)
            t = re.sub(r"^\s*//.*$", "", t, flags=re.M | I)
            t = re.sub(r"^\s*import\s+static\s.*$", "", t, flags=re.M | I)
            linked = []
            for m in _CLASS_NAME.finditer(t):
                for q in by_name.get(m.group(0), []):
                    if q.lower() != f.lower() and q not in linked:
                        linked.append(q)
            edges[f] = linked
            # Only "implements": from a base class, its other subclasses are not part of the flow.
            for m in re.finditer(r"\bimplements\s+([\w\s,.<>?]+?)\s*\{", t):
                for n in _CLASS_NAME.finditer(m.group(1)):
                    impl.setdefault(n.group(0), []).append(f)
        root_files = {f for files in roots.values() for f in files}
        # A hub is still counted where it is reached, but not crossed. Hubs are found again at each pass:
        # a subclass looks shared at first, because every flow reaches it through the common base class,
        # and stops being a hub once that base is no longer crossed.
        hubs = set()
        res = CIDict()
        for _ in range(5):
            res, count = CIDict(), CIDict()
            for name in roots:
                seen = {}
                queue = deque()
                for f in roots[name]:
                    if f not in seen:
                        seen[f] = True
                        queue.append(f)
                while queue:
                    f = queue.popleft()
                    for q in edges.get(f, []) + impl.get(_stem(f), []):
                        # Another flow's entry point is not part of this flow.
                        if q and q not in root_files and q not in seen:
                            seen[q] = True
                            if q not in hubs:
                                queue.append(q)
                res[name] = [f for f in seen if f not in hubs]
                for f in seen:
                    count[f] = count.get(f, 0) + 1
            found = {f for f in count if count[f] > self.max_flows and f not in root_files}
            if found == hubs:
                break
            hubs = found
            res = CIDict((n, [f for f in res[n] if f not in hubs]) for n in res)
        self._hubs |= hubs
        return res

    def _group_functions(self, names):
        """Azure Functions with the same number are one flow with several triggers (ERP_5739_RET_Invoices_Manually,
        ..._Scheduler, ..._ServiceBus). The numbers of a function are the first number with no letter attached and
        the ones joined to it by "_" (ERP_431_5851_FIN_Wbs_JMS belongs to the flows 431 and 5851).

        The flow takes the name of one of its functions, by trigger: scheduler, JMS (a timer with JMS in the name),
        HTTP, Service Bus, then any other; alphabetical order among equals. Other numbers of that function are
        dropped and a trailing _Scheduler, _JMS, _Http, _SB or _ServiceBus is removed. Groups cover every function
        this scan has seen, so a stage branch with only some of them still uses the same flow names."""
        for n in names:
            if self.platforms.get(n) == "Azure Functions" and not contains_ci(self._functions, n):
                self._functions.append(n)
        groups, alone = {}, []
        for n in self._functions:
            m = _NUMBERS.search(n)
            if m:
                for number in m.group(0).split("_"):
                    groups.setdefault(number, []).append(n)
            else:
                alone.append((n, n))
        self.aliases = CIDict()
        named = list(alone)
        for number, members in groups.items():
            source = min(members, key=lambda n: (self._trigger_rank(n), n.lower()))
            run = _NUMBERS.search(source)
            named.append((number, source[:run.start()] + number + source[run.end():]))
        for key, name in named:
            flow = _TRIGGER_SUFFIX.sub("", name)
            self.platforms[flow] = "Azure Functions"
            members = groups.get(key) or [key]
            for m in members:
                if flow not in self.aliases.setdefault(m, []):
                    self.aliases[m].append(flow)

    def _trigger_rank(self, name):
        if re.search(r"(^|_)JMS(_|$)", name, I):
            return 1
        trigger = self._triggers.get(name) or ""
        if trigger == "timer":
            return 0
        if trigger == "http":
            return 2
        return 3 if trigger.startswith("servicebus") else 4

    def flows_of(self, name):
        """Flows a declared name belongs to: itself, or the flows of an Azure function."""
        return self.aliases.get(name) or [name]

    def find(self, refs, worktree=False, names_only=False):
        """Flows declared at the given refs (and in the working tree), with their files. Unless names_only,
        the result also becomes self.flows, which the other methods use."""
        path = self.repo.path
        found, texts = CIDict(), CIDict()
        pattern = "@(LogFlow|FunctionName)"
        scans = []
        for r in refs:
            scans.append((r, [x[len(r) + 1:] for x in gitio.lines(path, ["grep", "-lE", pattern, r, "--", "src/main/*.java"], soft=True)]))
        if worktree:
            scans.append(("", gitio.lines(path, ["grep", "--untracked", "-lE", pattern, "--", "src/main/*.java"], soft=True)))
        declared = []
        for r, files in scans:
            sources = CIDict() if names_only else self.java_sources(r)
            per_file = []
            for file in files:
                if file in sources:
                    text = sources[file]
                elif r:
                    text = gitio.text(path, ["show", f"{r}:{file}"], soft=True)
                else:
                    text = (Path(path) / file).read_bytes().decode("utf-8-sig", "replace")
                per_file.append((file, self._flows_in_file(file, text, r or "HEAD", found)))
            declared.append((r, sources, per_file))
        self._group_functions(found)
        merged = CIDict()
        for n, paths in found.items():
            for flow in self.flows_of(n):
                into = merged.setdefault(flow, [])
                into += [p for p in paths if p not in into]
        found = merged
        for r, sources, per_file in declared:
            roots = CIDict()
            for file, names in per_file:
                for flow in (f for n in names for f in self.flows_of(n)):
                    files_of = roots.setdefault(flow, [])
                    if file not in files_of:
                        files_of.append(file)
            if names_only or not roots:
                continue
            graph = self.flow_files(sources, roots)
            for n in graph:
                for f in graph[n]:
                    if "/" + f not in found[n]:
                        found[n].append("/" + f)
                # Normalized like key_flows, to find the configuration keys the flow reads.
                texts[n] = re.sub(r"[-_]", "", "\n".join(sources[x] for x in graph[n]).lower())
        # Shared on one ref (usually the newest code) means shared: an older ref with fewer flows must not assign it.
        for n in found:
            found[n] = [p for p in found[n] if p[1:] not in self._hubs]
        module_flows = (self.flow_map.get(self.repo.module) or {}).get("flows") or []
        res = []
        for n in found:
            # flows.json only adds branches to a flow found in the code.
            extra = [b for f in as_list(module_flows) if (f.get("name") or "").lower() == n.lower() for b in as_list(f.get("branches")) if b]
            res.append(Flow(n, list(found[n]), extra, texts.get(n)))
        if not names_only:
            self.flows = res
        return res
