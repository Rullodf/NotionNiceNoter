"""Where my work on a flow is: status per stage and merge tables, counting cherry-picks and squash merges.

Stages are the remote shared branches (dev, preprod, release = Prod). A stage without branch falls back to
the FluxCD overlay. Port of Test-PendingWork, Get-MergeTables and their helpers in Invoke-Annota.ps1.
"""
from . import gitio
from .util import CIDict, contains_ci, culture_sorted, like

YES = "Sì"
SEP = gitio.SEP


class Status:
    def __init__(self, repo, scan):
        self.repo = repo
        self.scan = scan
        self._my_commits = None
        self._stage_sets = CIDict()

    def _blob(self, rev, file):
        return gitio.text(self.repo.path, ["rev-parse", "-q", "--verify", f"{rev}:{file}"], soft=True).strip()

    def _ever_had(self, rev, blob, file):
        """True if the history of rev ever had this content for file."""
        return bool(gitio.text(self.repo.path, ["log", "-1", "--format=%H", f"--find-object={blob}", rev, "--", file], soft=True).strip())

    def pending_work(self, flow, stage_ref, refs):
        """My commits on a flow that a stage does not have yet (patch-equivalent ones do not count)."""
        repo = self.repo
        for r in refs:
            if (repo.tips.get(r) or "").lower() == (repo.tips.get(stage_ref) or "").lower():
                continue
            files, mine = [], False
            for l in gitio.lines(repo.path, ["log", "--no-merges", "--cherry-pick", "--right-only", "--name-only",
                                             f"--format={SEP}%an{SEP}%ae", f"{stage_ref}...{r}", "--"]):
                if l[0] == SEP:
                    a = l.split(SEP)
                    mine = repo.is_mine(a[1], a[2])
                elif mine and like(l, "src/main/*") and flow.has_file(l) and l not in files:
                    files.append(l)
            # A squash merge has other commits: the work arrived if the stage ever had the same file content.
            for file in files:
                blob, here = self._blob(r, file), self._blob(stage_ref, file)
                if blob.lower() == here.lower():
                    continue
                # Deleted on the branch but still on the stage.
                if not blob:
                    return True
                if not self._ever_had(stage_ref, blob, file):
                    return True
        return False

    def my_commits(self, refs):
        """My commits on any reachable branch, with their files: read once per run, shared by all flows."""
        if self._my_commits is not None:
            return self._my_commits
        res = []
        revs = []
        for r in refs:
            sha = self.repo.tips.get(r)
            if sha and sha not in revs:
                revs.append(sha)
        if revs:
            cur = None
            for l in gitio.lines(self.repo.path, ["log", "--no-merges", "--name-only", f"--format={SEP}%H{SEP}%aI{SEP}%an{SEP}%ae"] + revs + ["--"]):
                if l[0] == SEP:
                    a = l.split(SEP)
                    cur = None
                    if self.repo.is_mine(a[3], a[4]):
                        cur = {"sha": a[1], "day": a[2][:10], "files": []}
                        res.append(cur)
                elif cur is not None:
                    cur["files"].append(l)
        self._my_commits = res
        return res

    def stage_set(self, stage):
        if stage not in self._stage_sets:
            s = set()
            for r in self.repo.stage_refs[stage]:
                s.update(gitio.lines(self.repo.path, ["rev-list", self.repo.tips[r]]))
            self._stage_sets[stage] = s
        return self._stage_sets[stage]

    def in_stage(self, commit, files, stage):
        """A commit is on a stage when it is an ancestor, or when the stage ever had the content it produced (cherry-pick, squash)."""
        if commit["sha"] in self.stage_set(stage):
            return True
        for r in self.repo.stage_refs[stage]:
            tip = self.repo.tips[r]
            ok = True
            for f in files:
                blob = self._blob(commit["sha"], f)
                if not blob:
                    # Deleted by the commit: arrived if the stage no longer has the file.
                    if self._blob(tip, f):
                        ok = False
                        break
                elif not self._ever_had(tip, blob, f):
                    ok = False
                    break
            if ok:
                return True
        return False

    def merge_tables(self, flow, refs):
        """How far my work on a flow got on each stage, by commit day: every day up to the returned one is there.
        One table per distinct day, so a table placed on a day also covers all older days."""
        stage_refs = self.repo.stage_refs
        mine = []
        for c in self.my_commits(refs):
            files = [f for f in c["files"] if flow.has_file(f)]
            if files:
                mine.append((c, files))
        days = _sorted_unique([c["day"] for c, _ in mine])
        reached = CIDict()
        for stage in stage_refs:
            if not stage_refs[stage]:
                continue
            last = ""
            for d in days:
                if any(not self.in_stage(c, files, stage) for c, files in mine if c["day"] == d):
                    break
                last = d
            if last:
                reached[stage] = last
        tables = []
        for d in _sorted_unique(list(reached.values()), reverse=True):
            t = CIDict(date=d)
            for stage in stage_refs:
                t[stage] = "-" if not stage_refs[stage] else YES if stage in reached and reached[stage] >= d else "No"
            tables.append(t)
        return tables

    def stage_names(self):
        """Flows present on each stage branch."""
        return CIDict((stage, [f.name for r in refs for f in self.scan.find([r], names_only=True)])
                      for stage, refs in self.repo.stage_refs.items())

    def stage_status(self, flow, flux, in_stage, refs):
        """Status of a flow on each stage: Si, Parziale, No, Si (overlay) or Da verificare."""
        res = CIDict()
        for stage, stage_refs in self.repo.stage_refs.items():
            if not stage_refs:
                env = (flux or {}).get(stage) or {}
                if self.scan.platforms.get(flow.name) == "AKS" and flux is None:
                    res[stage] = "Da verificare"
                elif flux is not None and env.get("present"):
                    res[stage] = f"{YES} (overlay)"
                else:
                    res[stage] = "No"
            elif not contains_ci(in_stage[stage], flow.name):
                res[stage] = "No"
            elif self.pending_work(flow, stage_refs[0], refs):
                res[stage] = "Parziale"
            else:
                res[stage] = YES
        return res


def _sorted_unique(items, reverse=False):
    """Sort-Object -Unique on strings."""
    res = []
    for i in culture_sorted(items, reverse=reverse):
        if not res or res[-1].lower() != i.lower():
            res.append(i)
    return res
