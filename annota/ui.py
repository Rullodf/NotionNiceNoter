"""Terminal output of install.py and uninstall.py: short messages in Italian, colors only on a real console."""
import os
import sys

_color = False


def setup():
    global _color
    for stream in (sys.stdout, sys.stderr):
        # Piped output (tests, redirects) is UTF-8, so accented letters survive.
        stream.reconfigure(errors="replace") if stream.isatty() else stream.reconfigure(encoding="utf-8", errors="replace")
    if not sys.stdin.isatty():
        # Piped answers may start with a BOM, which would spoil the first one.
        sys.stdin.reconfigure(encoding="utf-8-sig")
    _color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    if _color:
        os.system("")  # turns on ANSI colors in the Windows console


def paint(text, code):
    return f"\033[{code}m{text}\033[0m" if _color else text


def banner(text):
    print()
    print(paint(f"  {text}", "1"))
    print(paint("  " + "─" * len(text), "2"))


def step(n, total, text):
    print(f"\n{paint(f'{n}/{total}', '1;36')}  {paint(text, '1')}")


def ok(text):
    print(f"   {paint('✓', '32')} {text}")


def warn(text):
    print(f"   {paint('!', '33')} {text}")


def info(text):
    print(f"   {paint(text, '2')}")


def done(text):
    print(f"\n{paint('Fatto.', '1;32')} {text}".rstrip())


def ask(label, default="", check=None, problem=""):
    while True:
        hint = " " + paint(f"[{default}]", "2") if default else ""
        answer = input(f"   {paint('›', '36')} {label}{hint}: ").strip().strip('"')
        answer = answer or str(default)
        if answer == "-":  # clears an optional value
            answer = ""
        if check is None or check(answer):
            return answer
        print(f"     {paint(problem, '33')}")


def ask_yes_no(label, default):
    choices = paint("(S/n)" if default else "(s/N)", "2")
    while True:
        answer = input(f"   {paint('›', '36')} {label} {choices}: ").strip().lower()
        if not answer:
            return default
        if answer in ("s", "si", "sì", "y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
