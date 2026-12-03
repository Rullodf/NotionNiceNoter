"""Guided setup: checks the requirements, writes config.json, installs the skill and registers the scheduled tasks.

Standard library only. Safe to run again: current values are the defaults.
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from annota import tasks, ui
from annota.ui import ask, ask_yes_no
from annota.config import DEFAULTS

BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "config.json"


def is_repo(path):
    return (Path(path) / ".git").exists()


def optional_repo(path):
    return not path or is_repo(path)


def page_id(text):
    """The ID is the last 32 hex digits of a page link, with or without dashes."""
    path = re.split(r"[?#]", text)[0].replace("-", "")
    match = re.search(r"([0-9a-fA-F]{32})/?$", path)
    return str(uuid.UUID(match.group(1))) if match else ""


def jira_prefix(site):
    return re.sub(r"/(browse/?)?$", "", site) + "/browse/" if site else ""


def find_repos(folder, pattern, depth=0):
    """Same rules as config.module_repos."""
    found = []
    try:
        children = sorted(p for p in Path(folder).iterdir() if p.is_dir())
    except OSError:
        return found
    for child in children:
        if is_repo(child):
            if fnmatch.fnmatch(child.name.lower(), pattern.lower()):
                found.append(child)
        elif depth < 4:
            found += find_repos(child, pattern, depth + 1)
    return found


def write_text(path, text):
    """UTF-8 without BOM, never half written."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def check_requirements():
    if sys.platform != "win32":
        sys.exit("Serve Windows.")
    if not shutil.which("git"):
        sys.exit("Git non trovato: installa Git for Windows.")
    ui.ok("Git")
    claude = Path.home() / ".local" / "bin" / "claude.exe"
    if not claude.exists():
        sys.exit(f"Claude Code non trovato: lo cerco in {claude}")
    ui.ok("Claude Code")
    name = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, text=True, errors="replace").stdout.strip()
    if name:
        ui.ok(f"utente Git: {name}")
    else:
        ui.warn("user.name di Git non è impostato a livello globale: serve per riconoscere i tuoi commit")
    ui.info("Da verificare tu: Claude Code deve aver fatto l'accesso e avere il connettore Notion")
    ui.info("(claude.ai › Settings › Connectors).")


def configure():
    cfg = json.loads(json.dumps(DEFAULTS))
    known = CONFIG_FILE.exists()
    if known:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")))

    ui.info("Invio conferma il valore tra [ ]; «-» svuota un campo facoltativo.")
    print()
    cfg["root"] = ask("Cartella che contiene i repository", cfg["root"],
                      lambda v: v and Path(v).is_dir(), "Questa cartella non esiste")
    cfg["modulePattern"] = ask("Nome dei repository da seguire", cfg["modulePattern"], bool, "Serve un nome, anche con * (es. api-*)")
    cfg["libPath"] = ask("Repository della libreria condivisa (facoltativo)", cfg["libPath"], optional_repo, "Non è un repository git")

    print()
    ui.info("La pagina Notion in cui scrivere il diario: una pagina vuota, oppure quella che usi già")
    ui.info("(le pagine che contiene vengono aggiornate, non duplicate).")
    cfg["notionParentPage"] = page_id(ask("Link o ID della pagina Notion", cfg["notionParentPage"],
                                          page_id, "In questo testo non trovo l'ID di una pagina"))

    print()
    ui.info("Senza FluxCD versioni e indirizzi restano sconosciuti, e un ticket cambiato viene annotato solo con nuovo lavoro.")
    cfg["fluxPath"] = ask("Repository FluxCD (facoltativo, solo lettura)", cfg["fluxPath"], optional_repo, "Non è un repository git")
    if cfg["fluxPath"]:
        cfg["fluxRef"] = ask("Ref di FluxCD da leggere", cfg["fluxRef"], lambda v: v and not v.startswith("-"), "Serve un ref")
    ui.info("Il repository Liquibase della tabella APP_CONFIGURATION risolve gli indirizzi ${key...}.")
    cfg["appConfigPath"] = ask("Repository integration-common-data (facoltativo, solo lettura)", cfg["appConfigPath"], optional_repo, "Non è un repository git")
    if cfg["appConfigPath"]:
        cfg["appConfigRef"] = ask("Ref di integration-common-data da leggere", cfg["appConfigRef"], lambda v: v and not v.startswith("-"), "Serve un ref")
    cfg["jiraBrowseUrl"] = jira_prefix(ask("Sito Jira, es. https://example.atlassian.net (facoltativo)", cfg["jiraBrowseUrl"],
                                           lambda v: not v or re.fullmatch(r"https://[^/\s]+(/\S*)?", v), "Deve iniziare con https://"))

    print()
    cfg["dryRun"] = ask_yes_no("Modalità anteprima? (niente chiamate a Claude, niente su Notion)", bool(cfg["dryRun"]))

    repos = find_repos(cfg["root"], cfg["modulePattern"])
    print()
    if repos:
        ui.ok(f"Repository trovati: {len(repos)}")
        for repo in repos:
            ui.info(f"  {repo}")
    else:
        ui.warn(f"Nessun repository «{cfg['modulePattern']}» in {cfg['root']}")
    if not ask_yes_no("Salvo questa configurazione?", True):
        sys.exit("Nessuna modifica salvata.")
    if known:
        shutil.copy2(CONFIG_FILE, CONFIG_FILE.with_name("config.json.bak"))
    write_text(CONFIG_FILE, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    flows = BASE / "flows.json"
    if not flows.exists():
        write_text(flows, "{}\n")
    ui.ok("configurazione salvata in config.json")
    return cfg


def install_skill(name):
    source = BASE / "skill" / "SKILL.md"
    target = Path.home() / ".claude" / "skills" / name / "SKILL.md"
    if target.exists():
        # Git may change the line endings.
        if source.read_text(encoding="utf-8-sig") == target.read_text(encoding="utf-8-sig", errors="replace"):
            ui.ok("già aggiornata")
            return
        if not ask_yes_no("La skill installata è diversa. La sostituisco? (resta una copia .bak)", False):
            ui.info("lasciata com'è")
            return
        shutil.copy2(target, target.with_name("SKILL.md.bak"))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    ui.ok(f"installata in {target}")


def register_tasks():
    ui.info("Giro orario (lun-ven, 9-18) e watcher di IntelliJ, per l'utente corrente.")
    if not ask_yes_no("Le registro e le avvio ora?", True):
        ui.info("saltato: rilancia install.py quando vuoi")
        return
    try:
        tasks.register(BASE)
    except Exception as e:
        sys.exit(f"Attività pianificate non registrate: {e}")
    ui.ok("registrate, watcher avviato")


def main():
    ui.setup()
    ui.banner("annota · installazione")
    ui.step(1, 5, "Requisiti")
    check_requirements()
    ui.step(2, 5, "Configurazione")
    cfg = configure()
    ui.step(3, 5, "Skill")
    install_skill(cfg["skill"])
    ui.step(4, 5, "Ticket Jira in chat")
    ui.info("Perché Claude Code registri i ticket che gli dai in chat, aggiungi a ~\\.claude\\CLAUDE.md:")
    print(f"     Quando ti do il ticket Jira di un flusso, esegui: python \"{BASE / 'set_ticket.py'}\" --module <repository> --flow <flusso> --ticket <codice>")
    ui.step(5, 5, "Attività pianificate")
    register_tasks()
    ui.done("Al primo giro ogni repository registra solo il punto di partenza.")
    ui.info(f"Log: {BASE / 'logs'}")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nInterrotto.")
