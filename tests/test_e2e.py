"""End to end on throwaway repositories, ported from the tests of the PowerShell version.

Claude is replaced by a stub: nothing reaches Notion. Every check depends on the steps before it, so the
checks run in order inside one test and all failures are reported at the end. Each run is a separate process.
Set-Ticket, the guided setup and the scheduled tasks are in test_set_ticket, test_install and test_tasks.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tests.helpers import REPO, sandbox_git, tempdir

YES = "Sì"
STUB = """import os, sys
d = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(d, "args.txt"), "w", encoding="utf-8").write("|".join(sys.argv[1:]))
open(os.path.join(d, "in.txt"), "wb").write(sys.stdin.buffer.read())
print("boom" if os.path.exists(os.path.join(d, "fail")) else "done\\nANNOTA_OK")
"""
LAUNCHER = """import sys
sys.path.insert(0, {repo!r})
from annota import runner
runner.claude_command = lambda: [sys.executable, {stub!r}]
args = sys.argv[1:]
sys.exit(runner.run(args[0], args[1], save_payload=args[2] if len(args) > 2 else "", base={base!r}))
"""


class Lax(dict):
    def __missing__(self, key):
        return Lax()


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.failures, self.passed = [], 0
        T = self.T = tempdir(self)
        sandbox_git(T)
        self.base = T / "annota"
        (self.base / "skill").mkdir(parents=True)
        shutil.copy(REPO / "template.md", self.base)
        self.prof = T / "prof"
        (self.prof / ".claude" / "skills" / "annota").mkdir(parents=True)
        (self.prof / ".claude" / "skills" / "annota" / "SKILL.md").write_text("x", encoding="utf-8")
        self.bin = T / "bin"
        self.bin.mkdir()
        (self.bin / "claude_stub.py").write_text(STUB, encoding="utf-8")
        self.launcher = T / "launch.py"
        self.launcher.write_text(LAUNCHER.format(repo=str(REPO), stub=str(self.bin / "claude_stub.py"), base=str(self.base)), encoding="utf-8")
        self.cfg = {"dryRun": False, "root": str(T / "root"), "modulePattern": "api-*", "libPath": str(T / "root" / "lib"), "model": "stub",
                    "skill": "annota", "notionParentPage": "00000000-0000-0000-0000-000000000000", "fluxPath": str(T / "flux"),
                    "fluxRef": "origin/main", "appConfigPath": "", "appConfigRef": "main",
                    "fluxOverlays": {"dev": ["dev"], "preprod": ["preprod", "pre"], "release": ["prod"]},
                    "jiraBrowseUrl": "https://jira.example.com/browse/",
                    "sharedBranches": {"dev": ["dev", "develop"], "preprod": ["preprod"], "release": ["release"]},
                    "ignoredBranches": ["main", "master"], "claudeTimeoutSeconds": 60, "maxDiffChars": 120000,
                    "maxSourceChars": 80000, "maxTranscriptChars": 20000}
        self.write_config()
        (self.base / "flows.json").write_text('{"api-x":{"flows":[{"name":"F1","branches":["feature/a"]}]}}', encoding="ascii")
        self.last = self.inp = ""

    # ------------------------------------------------------------------ helpers
    def write_config(self):
        (self.base / "config.json").write_text(json.dumps(self.cfg), encoding="ascii")

    def g(self, *args, repo=None):
        subprocess.run(["git", "-C", str(repo or self.R)] + list(args), capture_output=True)

    def git_out(self, *args, repo=None):
        return subprocess.run(["git", "-C", str(repo or self.R)] + list(args), capture_output=True).stdout.decode("utf-8")

    def append(self, rel, text):
        """Add-Content: the text plus CRLF."""
        p = self.R / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "ab") as f:
            f.write((text + "\r\n").encode("utf-8"))

    def put(self, rel, text, repo=None):
        p = (repo or self.R) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))

    def commit(self, rel, msg, who="Me <me@x.it>"):
        self.append(rel, msg)
        self.g("add", "-A")
        self.g("commit", "-q", f"--author={who}", "-m", msg)

    def save(self, msg):
        self.g("add", "-A")
        self.g("commit", "-q", "-m", msg)

    def env(self):
        e = dict(os.environ)
        e["USERPROFILE"] = str(self.prof)
        return e

    def run_annota(self, trigger, save_payload=None):
        (self.bin / "in.txt").unlink(missing_ok=True)
        args = [sys.executable, str(self.launcher), str(self.R), trigger] + ([str(save_payload)] if save_payload else [])
        p = subprocess.run(args, capture_output=True, env=self.env())
        self.last = (p.stdout + p.stderr).decode("utf-8", "replace")
        f = self.bin / "in.txt"
        self.inp = f.read_bytes().decode("utf-8") if f.exists() else ""

    def check(self, name, ok):
        if ok:
            self.passed += 1
        else:
            self.failures.append(f"{name}  <{self.last.strip()}>")

    def has(self, pattern):
        return re.search(pattern, self.inp, re.I) is not None

    def head(self):
        """HEADER as JSON; a missing key reads as an empty object, so a failed check does not stop the sequence."""
        m = re.search(r"## HEADER\s*(.*?)## TEMPLATE", self.inp, re.S)
        return json.loads(m.group(1), object_pairs_hook=Lax) if m else Lax()

    def flow_of(self, subject):
        m = re.search(r'"subject":"' + subject + r'"[^\r\n]*?"flows":\[([^\]]*)\]', self.inp, re.I)
        return m.group(1) if m else None

    def log_text(self):
        return "".join(p.read_text(encoding="utf-8") for p in (self.base / "logs").glob("*.log"))

    def state_file(self, prefix="api-x-"):
        return next((self.base / "state").glob(prefix + "*.json"))

    def tickets(self, value):
        (self.base / "tickets.json").write_text(json.dumps({"api-x": value}), encoding="utf-8")

    # ------------------------------------------------------------------ the sequence
    def test_sequence(self):
        T, chk, has = self.T, self.check, self.has
        subprocess.run(["git", "init", "-q", "--bare", str(T / "origin.git")], check=True)
        self.R = T / "root" / "api-x"
        subprocess.run(["git", "clone", "-q", str(T / "origin.git"), str(self.R)], capture_output=True, check=True)
        f = "src/main/java/flow/f1/A.java"
        self.commit(f, '@LogFlow(flowId = "F1_Manually", x = 1) init')
        self.g("push", "-q", "origin", "main")
        fx = T / "fluxsrc"
        subprocess.run(["git", "init", "-q", "--bare", str(T / "flux.git")], check=True)
        subprocess.run(["git", "clone", "-q", str(T / "flux.git"), str(fx)], capture_output=True)

        def put_flux(rel, text):
            self.put("namespaces/n/workloads/" + rel, text, repo=fx)

        def fx_push(msg):
            self.g("add", "-A", repo=fx)
            self.g("commit", "-q", "-m", msg, repo=fx)
            self.g("push", "-q", "origin", "main", repo=fx)
            (T / "flux" / ".git" / "FETCH_HEAD").unlink(missing_ok=True)

        def kust(tag):
            return ("apiVersion: k/v1\nkind: Kustomization\nimages:\n  - name: r.io/api-xx\n    newTag: 9.9.9\n  - name: r.io/api-x\n"
                    f"    newTag: {tag}\nconfigMapGenerator:\n  - name: other-env\n    literals:\n      - WRONG_URL=https://wrong\n"
                    f"  - name: x-env\n    literals:\n      - SOAP_URL=https://soap-{tag}\n      - X_PASSWORD=segretissima\n"
                    "      - BAD_URL=https://u:segretissima@h\n      - DB_SQL_URL=jdbc:segretissima\n      - SIG_URL=https://h/a?sig=segretissima\n"
                    "patches:\n  - path: patch-x.yaml\n")

        put_flux("base/x.yaml", "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: x-dp\nspec:\n  replicas: 0\n  template:\n    spec:\n"
                 "      containers:\n        - name: x\n          image: r.io/api-x:TAG\n          env:\n            - name: KEY_SECRET_PATH\n"
                 "              valueFrom:\n                secretKeyRef:\n                  name: s\n          envFrom:\n            - configMapRef:\n"
                 "                name: x-env\n---\napiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: x-env\ndata:\n  BASE_URL: \"https://base\" # c\n")
        patch = ("apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: x-dp\nspec:\n  replicas: 1\n  template:\n    spec:\n      containers:\n"
                 "        - name: x\n          env:\n            - name: SERVLET_CONTEXT_PATH\n              value: /n-dev/x/api\n")
        put_flux("overlays/dev/kustomization.yaml", kust("1.0.0"))
        put_flux("overlays/dev/patch-x.yaml", patch)
        fx_push("a")
        subprocess.run(["git", "clone", "-q", str(T / "flux.git"), str(T / "flux")], capture_output=True)
        (T / "flux" / "mio.txt").write_text("lavoro locale", encoding="ascii")
        self.g("checkout", "-q", "-b", "dev")
        self.g("push", "-q", "-u", "origin", "dev")
        self.g("checkout", "-q", "-b", "feature/a")

        run = self.run_annota
        run("hourly"); chk("first run records only the baseline", "baseline" in self.last and not self.inp)
        run("hourly"); chk("nothing new: no Claude", "nothing new" in self.last and not self.inp)
        self.commit(f, "mio-uno"); self.commit(f, "collega-uno", "Other <o@x.it>")
        run("hourly"); chk("my branch: mine and colleague commits", has("mio-uno") and has('"author":"Other"') and "annotated" in self.last)
        chk("flow recognized", has(r'"flows":\["F1"\]'))
        chk("source included", has(r"## SOURCE \(feature/a\)"))
        a = (self.bin / "args.txt").read_text(encoding="utf-8")
        chk("limited tools", "dontAsk" in a and "Skill,ToolSearch" in a and not re.search("Bash|delete", a, re.I))
        chk("slash command first, without BOM", self.inp.startswith("/annota\n\n## HEADER"))
        run("hourly"); chk("already noted is not repeated", "nothing new" in self.last)
        self.g("checkout", "-q", "dev"); self.g("merge", "-q", "--no-ff", "feature/a", "-m", "mrg"); self.g("push", "-q", "origin", "dev")
        run("hourly"); chk("arrival on dev detected", has(r'"presentIn":\["dev"\]') and has('"alreadyAnnotated":true'))
        chk("dev: colleague excluded", not has('"author":"Other"'))
        chk("missing preprod = not foreseen", has(r'"preprod":\s+false'))
        self.g("checkout", "-q", "-b", "preprod"); self.g("push", "-q", "origin", "preprod"); self.g("checkout", "-q", "-b", "feature/b", "dev")
        run("hourly")
        self.commit("README.txt", "x-doc"); self.g("checkout", "-q", "preprod"); self.g("merge", "-q", "feature/b"); self.g("push", "-q", "origin", "preprod")
        run("hourly"); chk("preprod detected", has(r'"presentIn":\["preprod"\]'))
        chk("file without flow = Da classificare", has("Da classificare"))
        self.g("checkout", "-q", "-b", "other", "dev"); self.commit(f, "altrui", "Other <o@x.it>"); self.g("push", "-q", "origin", "other")
        self.g("checkout", "-q", "dev"); self.g("branch", "-D", "other")
        run("hourly"); chk("untouched branch ignored", not self.inp)
        self.g("checkout", "-q", "main"); self.commit(f, "su-main"); self.g("checkout", "-q", "feature/b")
        run("hourly"); chk("main ignored", not self.inp)
        self.append(f, "wip-riga")
        run("hourly"); chk("hourly: uncommitted work not noted", not self.inp)
        run("close"); chk("close: uncommitted work noted", has("wip-riga") and has(r'"workInProgress":\s+"changed"'))
        run("close"); chk("same uncommitted work not repeated", not self.inp)
        (self.bin / "fail").write_text("", encoding="ascii")
        self.commit(f, "mio-due")
        run("hourly"); chk("Claude failure reported", "ERROR" in self.last)
        (self.bin / "fail").unlink()
        run("hourly"); chk("retries after a failure, uncommitted work cleared", has("mio-due") and has('"cleared"'))
        self.commit(f, "accenti à€"); run("hourly"); chk("UTF-8 intact", "accenti à€" in self.inp)

        # --save-payload: the payload is written without sessions, Claude is not called and the state does not move.
        self.commit(f, "mio-salvato")
        tdir = self.prof / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(self.R).rstrip("\\"))
        tdir.mkdir(parents=True)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        (tdir / "s.jsonl").write_text('{"type":"user","timestamp":"' + now + '","message":{"content":"sessione-segreta"}}\n', encoding="ascii")
        sf = self.state_file()
        st0 = sf.read_bytes()
        run("hourly", save_payload=T / "saved.md")
        sv = (T / "saved.md").read_text(encoding="utf-8") if (T / "saved.md").exists() else ""
        chk("save payload: written, Claude not called", "mio-salvato" in sv and not (self.bin / "in.txt").exists())
        chk("save payload: sessions counted, not saved", re.search(r"\[[1-9]\d* characters, not saved\]", sv) and "sessione-segreta" not in sv)
        chk("save payload: state untouched", sf.read_bytes() == st0)
        self.commit(f, "mio-tre")
        procs = [subprocess.Popen([sys.executable, str(self.launcher), str(self.R), "hourly"], env=self.env(),
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(2)]
        for p in procs:
            p.wait()
        log = self.log_text().splitlines()[-2:]
        chk("two runs at once: only one notes", sum("annotated" in l for l in log) == 1 and sum("nothing new" in l for l in log) == 1)
        chk("sessions sent to Claude", "sessione-segreta" in self.inp or "sessione-segreta" in (self.bin / "in.txt").read_text(encoding="utf-8"))

        for sb in ("dev", "preprod", "release"):
            if sb == "release":
                self.g("checkout", "-q", "-b", "release", "preprod")
            else:
                self.g("checkout", "-q", sb)
            run("hourly")
            self.append(f, f"sporco-{sb}"); run("close"); chk(f"{sb}: uncommitted work ignored", not self.inp and "nothing new" in self.last)
            self.commit(f, f"commit-{sb}"); run("close"); chk(f"{sb}: commit noted", has(f"commit-{sb}") and not has("WORK IN PROGRESS"))
        self.append(f, "resta-sporco"); self.commit(f, "x-misto"); self.append(f, "solo-locale"); run("close")
        chk("commit + dirty tree: only the commit", has("x-misto") and not has("solo-locale"))
        self.g("checkout", "-q", "-b", "feature/c"); run("close"); chk("working branch: uncommitted work still noted", has("solo-locale"))

        self.g("reset", "-q", "--hard"); self.g("checkout", "-q", "-b", "feature/d")
        self.commit("src/main/java/flow/nuovo/B.java", '@LogFlow(triggerType = T.S, flowId = "DI_9_Nuovo_Scheduler")')
        run("hourly"); chk("AKS: new flowId recognized", has(r'"flows":\["DI_9_Nuovo"\]'))
        self.commit("src/main/java/impl/Demo_7_Prova.java", 'String FUNCTION_NAME = "Demo_7_Prova";')
        self.commit("src/main/java/trigger/Demo_7_ProvaFunction.java", "@FunctionName(Demo_7_Prova.FUNCTION_NAME)")
        self.commit("src/main/java/trigger/Live.java", '@FunctionName("liveness")')
        run("hourly"); chk("Azure: FunctionName from a constant", has(r'"flows":\["Demo_7_Prova"\]'))
        chk("liveness is not a flow", not has(r'"flows":\["liveness'))
        self.put("src/main/java/flow/wip/C.java", '@LogFlow(flowId = "DI_10_Wip_Manually")\r\n')
        run("close"); chk("uncommitted flow recognized", has("flows=DI_10_Wip"))

        self.g("reset", "-q", "--hard"); self.g("clean", "-fdq"); run("hourly"); run("hourly"); chk("clean start", not self.inp)

        def flux_state():
            files = "".join(f"{p.name}{p.stat().st_size}{p.stat().st_mtime_ns}" for p in sorted((T / "flux").rglob("*")) if p.is_file() and ".git" not in p.relative_to(T / "flux").parts)
            return self.git_out("rev-parse", "HEAD", repo=T / "flux") + self.git_out("branch", "--show-current", repo=T / "flux") + \
                self.git_out("status", "--porcelain", repo=T / "flux") + files

        fs0 = flux_state()

        def state_utc():
            return json.loads(self.state_file().read_text(encoding="utf-8"))["transcriptUtc"]

        before = state_utc()
        self.tickets({"F1": "ABC-80"})
        run("hourly"); hd = self.head()
        chk("ticket: noted without commits, with link", hd.get("pages", {}).get("F1", {}).get("ticket") == "[ABC-80](https://jira.example.com/browse/ABC-80)")
        chk("change: only F1", hd.get("contextChanged") == ["F1"])
        chk("ticket: unknown = UNKNOWN", hd.get("pages", {}).get("DI_9_Nuovo", {}).get("ticket") == "UNKNOWN")
        chk("template sent", has("## TEMPLATE") and has(">Endpoint chiamati<"))
        chk("source included without commits", has("## SOURCE"))
        chk("sessions not consumed", state_utc() == before)
        run("hourly"); chk("ticket: not repeated", not self.inp)
        self.tickets({"F1": "ABC-80, XYZ-1"}); run("hourly"); chk("ticket: several tickets", re.search(r"ABC-80\), \[XYZ-1\]", str(self.head()["pages"]["F1"]["ticket"])))
        hd = self.head()
        chk("flux: right tag for the module", hd["fluxcd"]["dev"]["tag"] == "1.0.0" and hd["fluxcd"]["dev"]["present"])
        chk("flux: missing environment", hd["fluxcd"]["release"]["present"] is False and hd["fluxcd"]["release"]["tag"] == "-")
        v = hd["fluxcd"]["dev"]["values"]
        chk("flux: base, generator and patch merged", v.get("BASE_URL") == "https://base" and v.get("SOAP_URL") == "https://soap-1.0.0" and v.get("SERVLET_CONTEXT_PATH") == "/n-dev/x/api")
        chk("flux: no secrets and no other module", not has("segretissima") and not has("https://wrong") and not has('"KEY_SECRET_PATH"'))
        put_flux("overlays/dev/kustomization.yaml", kust("1.0.1")); fx_push("b")
        run("hourly"); chk("flux: new tag updates the pages", self.head().get("fluxcd", {}).get("dev", {}).get("tag") == "1.0.1" and len(self.head()["contextChanged"]) >= 2)
        run("hourly"); chk("flux: not repeated", not self.inp)
        put_flux("overlays/prod/kustomization.yaml", kust("1.0.1")); put_flux("overlays/prod/patch-x.yaml", patch.replace("replicas: 1", "replicas: 0")); fx_push("c")
        run("hourly"); chk("flux: zero replicas = not present", not self.inp)
        chk("flux: folder untouched", flux_state() == fs0)
        self.g("checkout", "-q", "-b", "feature/e", "dev"); self.commit(f, "solo-feature"); run("hourly")
        hd = self.head()
        chk("status: work not on dev = Parziale", hd["pages"]["F1"]["status"]["dev"] == "Parziale")
        chk("status: flow never carried = No", hd["pages"]["DI_9_Nuovo"]["status"]["dev"] == "No")
        chk("status: no branch and no overlay = No", hd["pages"]["F1"]["status"]["release"] == "No")
        self.g("checkout", "-q", "dev"); self.g("push", "-q", "origin", "dev"); self.g("checkout", "-q", "feature/e"); self.g("checkout", "-q", "dev")
        for b in self.git_out("for-each-ref", "--format=%(refname:short)", "refs/heads").split():
            if b not in ("main", "dev", "feature/e"):
                self.g("branch", "-q", "-D", b)
        self.g("push", "-q", "origin", "--delete", "preprod"); self.g("fetch", "-q", "--prune")
        self.g("merge", "-q", "--squash", "feature/e"); self.g("commit", "-q", "-m", "sq"); self.g("push", "-q", "origin", "dev")
        run("hourly"); run("hourly"); self.commit(f, "ultimo"); self.g("push", "-q", "origin", "dev"); run("hourly")
        chk("status: squash, then dev moves on = Yes", has("ultimo") and self.head()["pages"]["F1"]["status"]["dev"] == YES)
        self.g("checkout", "-q", "feature/e"); self.g("merge", "-q", "-X", "theirs", "dev"); self.commit("README.txt", "z"); run("hourly")
        chk("status: all on dev = Yes", self.head()["pages"]["F1"]["status"]["dev"] == YES)
        put_flux("overlays/preprod/kustomization.yaml", kust("2.0.0")); put_flux("overlays/preprod/patch-x.yaml", patch); fx_push("d")
        run("hourly"); chk("status: overlay without branch", self.head().get("pages", {}).get("F1", {}).get("status", {}).get("preprod") == f"{YES} (overlay)")
        good = self.cfg["fluxPath"]
        self.cfg["fluxPath"] = str(T / "assente"); self.write_config()
        run("hourly"); chk("flux unreadable: no false update", not self.inp)
        self.cfg["fluxPath"] = good; self.write_config()
        run("hourly"); chk("flux readable again: nothing new", not self.inp)
        (self.base / "tickets.json").unlink(); run("hourly"); chk("ticket: removed goes back to UNKNOWN", self.head().get("pages", {}).get("F1", {}).get("ticket") == "UNKNOWN")
        (self.base / "template.md").rename(self.base / "t2.md"); self.commit(f, "senza-template"); run("hourly")
        chk("missing template: stops without writing", not self.inp and "template.md is missing" in self.last)
        (self.base / "t2.md").rename(self.base / "template.md"); run("hourly"); chk("template back: resumes", has("senza-template"))

        # Merge tables: one per day my work reached a stage, counting squash merges.
        self.g("reset", "-q", "--hard"); self.g("checkout", "-q", "dev")
        f2 = "src/main/java/flow/f2/B.java"
        os.environ["GIT_AUTHOR_DATE"] = "2026-01-01T10:00:00+01:00"; self.commit(f2, '@LogFlow(flowId = "F2")'); self.g("push", "-q", "origin", "dev")
        self.g("checkout", "-q", "-b", "feature/f2")
        os.environ["GIT_AUTHOR_DATE"] = "2026-01-02T10:00:00+01:00"; self.commit(f2, "f2-second"); del os.environ["GIT_AUTHOR_DATE"]
        run("hourly"); mt = self.head()["pages"]["F2"]["mergeTables"]
        chk("merge table: stops at the last merged day", len(mt) == 1 and mt[0]["date"] == "2026-01-01" and mt[0]["dev"] == YES and mt[0]["release"] == "-")
        chk("merge table: unmerged day left out", "2026-01-02" not in [t["date"] for t in mt])
        self.g("checkout", "-q", "dev"); self.g("merge", "-q", "--squash", "feature/f2"); self.g("commit", "-q", "-m", "squash f2"); self.g("push", "-q", "origin", "dev")
        self.g("checkout", "-q", "feature/f2")
        run("hourly"); mt = self.head()["pages"]["F2"]["mergeTables"]
        chk("merge table: squash merge counted", len(mt) == 1 and mt[0]["date"] == datetime.now().strftime("%Y-%m-%d") and mt[0]["dev"] == YES)
        run("hourly"); chk("merge table: not repeated", not self.inp)

        # Flow of a file from the code, whatever the file names: dependencies, configuration keys, branch.
        self.g("reset", "-q", "--hard"); self.g("checkout", "-q", "-b", "feature/edi", "dev")
        self.put("src/main/java/trigger/Edi5Function.java", 'class Edi5Function { @FunctionName("ERP_5_Edi") void run() { new EdiService(); } }')
        self.put("src/main/java/service/EdiService.java", "interface EdiService { }")
        self.put("src/main/java/service/impl/EdiServiceImpl.java", "class EdiServiceImpl implements EdiService { EdiUtil u; }")
        self.put("src/main/java/util/EdiUtil.java", 'class EdiUtil { @Value("${edi.5.auth.user}") String user; }')
        self.put("src/main/resources/application.properties", "edi.5.auth.user=a\nother.key=b\n")
        self.save("edi-create"); run("hourly")
        self.put("src/main/java/util/EdiUtil.java", 'class EdiUtil { @Value("${edi.5.auth.user}") String user; int changed; }'); self.save("edi-util")
        self.put("src/main/resources/application.properties", "edi.5.auth.user=c\nother.key=b\n"); self.save("edi-config")
        self.put("docs/notes.txt", "x"); self.save("edi-docs")
        run("hourly")
        chk("dependencies: file reached through an interface", self.flow_of("edi-util") == '"ERP_5_Edi"')
        chk("configuration: key read by the flow", self.flow_of("edi-config") == '"ERP_5_Edi"')
        chk("branch: only flow of the branch", self.flow_of("edi-docs") == '"ERP_5_Edi"')
        self.g("checkout", "-q", "dev"); self.put("src/main/resources/application-other.properties", "other.key=z\n"); self.save("other-config"); self.g("push", "-q", "origin", "dev")
        run("hourly"); chk("configuration: unknown key on dev stays unclassified", self.flow_of("other-config") == '"Da classificare"')
        self.g("merge", "-q", "--no-edit", "feature/edi")
        self.put("pom.xml", "<project><properties><functionAppName>edi-func-${env}-we</functionAppName></properties></project>")
        self.put("src/main/resources/application.properties", "edi.5.auth.user=c\nedi.5.auth.password=segretissima\nedi.5.web.host=https://edi.example.com\nother.key=z\n")
        self.put("src/main/resources/application-dev.properties", "edi.5.web.host=https://edi-dev.example.com\nspring.datasource.host=db.example.com\n")
        self.save("azure-config"); self.g("push", "-q", "origin", "dev")
        run("hourly"); az = self.head()["pages"]["ERP_5_Edi"]["azure"]
        chk("azure: exposed base from pom.xml", az["dev"]["exposedBase"] == "https://edi-func-dev-we.azurewebsites.net/api" and az["dev"]["present"])
        chk("azure: environment value wins, secrets and databases left out",
            az["dev"]["values"].get("edi.5.web.host") == "https://edi-dev.example.com" and not any(re.search("password|datasource", k) for k in az["dev"]["values"]))
        chk("azure: stage without branch", az["release"]["present"] is False and not az["release"]["exposedBase"])

        # APP_CONFIGURATION from a Liquibase repository: contexts, ignore, include order, update, rename, delete.
        cm = T / "common"
        subprocess.run(["git", "init", "-q", str(cm)], capture_output=True)
        lb = "src/main/resources/database/changelog"
        self.put(f"{lb}/changelog-master.xml", '<databaseChangeLog><!-- <include file="/database/changelog/x.xml"/> --><include file="/database/changelog/app-dev.xml" context="dev"/><include file="/database/changelog/app-prod.xml" context="prod"/></databaseChangeLog>', repo=cm)
        ins = "INSERT INTO DATA_COMMON.APP_CONFIGURATION ([resource-group], module, [consumer-source], [key], value) VALUES"
        self.put(f"{lb}/app-dev.xml", "<databaseChangeLog>\r\n"
                 f"<changeSet id=\"1\" author=\"a\" context=\"dev\"><sql>{ins} (N'rg', N'old-name', N'default', N'key.edi.5.web.path', N'/v1/old'), ('rg', 'old-name', 'default', 'key.edi.5.auth.password', 'segretissima');</sql></changeSet>\r\n"
                 "<changeSet id=\"2\" author=\"a\" context=\"dev\"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET module = 'api-x' WHERE module = 'old-name';\r\n"
                 "UPDATE DATA_COMMON.APP_CONFIGURATION SET value = '/v1/it''s-new' WHERE [key] = 'key.edi.5.web.path' AND module = 'api-x';</sql></changeSet>\r\n"
                 "<changeSet id=\"3\" author=\"a\" context=\"dev\" ignore=\"true\"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET value = 'ignored' WHERE [key] = 'key.edi.5.web.path';</sql></changeSet>\r\n"
                 "<changeSet id=\"4\" author=\"a\" context=\"prod\"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET value = 'wrong context' WHERE module = 'api-x';</sql></changeSet>\r\n"
                 f"<changeSet id=\"5\" author=\"a\" context=\"dev\"><sql>{ins} ('rg', 'api-x', 'default', 'key.edi.5.web.host', 'https://gone');\r\n"
                 "DELETE FROM DATA_COMMON.APP_CONFIGURATION WHERE [key] = 'key.edi.5.web.host';\r\n"
                 "UPDATE DATA_COMMON.APP_CONFIGURATION SET value = REPLACE(value, 'a', 'b') WHERE module = 'api-x';</sql></changeSet>\r\n"
                 "</databaseChangeLog>\r\n", repo=cm)
        self.put(f"{lb}/app-prod.xml", "<databaseChangeLog/>", repo=cm)
        self.g("add", "-A", repo=cm); self.g("commit", "-q", "-m", "lb", repo=cm)
        self.cfg["appConfigPath"] = str(cm); self.write_config()
        self.put("src/main/java/util/EdiUtil.java", 'class EdiUtil { @Value("${edi.5.auth.user}") String user; @Value("${edi.5.web.path}") String path; }')
        self.save("edi-path"); self.g("push", "-q", "origin", "dev")
        run("hourly"); ac = self.head()["pages"]["ERP_5_Edi"]["appConfig"]
        chk("app config: replayed in order, renamed module, quotes", ac["dev"].get("key.edi.5.web.path") == "/v1/it's-new")
        chk("app config: deleted row gone, secrets left out", not ac["dev"].get("key.edi.5.web.host") and not has("segretissima"))
        chk("app config: other environment untouched", ac["release"] == {})
        chk("app config: unsupported SQL logged, not guessed", "statements not understood" in self.log_text() and not has("REPLACE"))
        run("hourly"); chk("app config: cached, not repeated", not self.inp and (self.base / "state" / "appconfig.json").exists())

        print(f"\n{self.passed} passed, {len(self.failures)} failed")
        self.assertEqual(self.failures, [])


if __name__ == "__main__":
    unittest.main()
