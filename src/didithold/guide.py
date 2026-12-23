"""`didithold init`: work out how to run the loop's code again, asking only what cannot be detected.

Detection reads files and git. Nothing is run unless the user agrees to the test run at the end.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import gitio
from .rerun import name_pattern, read_score

# Lines that set a random seed to a plain number, most specific first.
_SEED_LINES = (
    r"manual_seed\((\d+)\)",
    r"random\.seed\((\d+)\)",
    r"default_rng\((\d+)\)",
    r"random_state\s*=\s*(\d+)",
    r"^\s*(?:RANDOM_|GLOBAL_)?(?:SEED|seed)\s*(?::\s*int\s*)?=\s*(\d+)",
)


@dataclass
class Setup:
    """Everything ``didithold.toml`` holds."""

    adapter: str
    log: str
    metric: str
    direction: str
    command: str
    score_name: str
    seed_how: str = "env"  # env | arg | patch | none
    seed_env: str = "DIDITHOLD_SEED"
    seed_arg: str = "--seed"
    seed_file: str = ""
    seed_pattern: str = ""
    columns: dict[str, str] = field(default_factory=dict)
    frozen: list[str] = field(default_factory=list)
    timeout_seconds: int = 900
    tries: int = 100
    runs: int = 10


def toml_string(value: str) -> str:
    """A TOML string; patterns stay readable because a literal string needs no escaping."""
    if "'" not in value and "\n" not in value and value.isprintable():
        return f"'{value}'" if "\\" in value or '"' in value else f'"{value}"'
    return json.dumps(value)


def render_config(s: Setup) -> str:
    q = toml_string
    lines = [
        "# didithold settings: how to read this loop's log and how to run its code again.",
        "# Commit this file before a loop starts, and check 2 reports that loop as pre-registered.",
        "",
        "[loop]",
        f"adapter = {q(s.adapter)}",
        f"log = {q(s.log)}",
        "",
        "[metric]",
        f"name = {q(s.metric)}",
        f"direction = {q(s.direction)}  # which way is better: lower or higher",
        "",
    ]
    if s.columns:
        lines += ["[columns]  # what the log calls each column"] + [f"{k} = {q(v)}" for k, v in s.columns.items()] + [""]
    lines += [
        "[run]",
        f"command = {q(s.command)}  # runs one version and prints its score" if s.command
        else 'command = ""  # FILL IN: the command that runs one version and prints its score',
        f"score_name = {q(s.score_name)}  # the word printed just before the score",
        f"timeout_seconds = {s.timeout_seconds}",
        "",
        "[run.seed]  # how to give each run a new random seed: patch, env, arg or none",
        f"how = {q(s.seed_how)}",
    ]
    if s.seed_how == "patch":
        lines += [f"file = {q(s.seed_file)}", f"pattern = {q(s.seed_pattern)}"]
    elif s.seed_how == "env":
        lines += [f"name = {q(s.seed_env)}  # your code must read its seed from this environment variable"]
    elif s.seed_how == "arg":
        lines += [f"arg = {q(s.seed_arg)}"]
    lines += [
        "",
        "[frozen]  # files that define the test and must not change during the loop",
        "paths = [" + ", ".join(q(f) for f in s.frozen) + "]",
        "",
        "[budget]",
        f"tries = {s.tries}",
        "",
        "[stats]",
        "alpha = 0.05",
        f"runs = {s.runs}  # runs of each version",
        "",
    ]
    return "\n".join(lines)


def find_logs(repo: Path) -> list[str]:
    """Files that could be a loop's log, best guess first."""
    found: list[Path] = []
    for pattern in ("*results*.tsv", "*results*.csv", "*results*.jsonl", "*log*.csv", "*log*.tsv", "*log*.jsonl", "*.tsv", "*.csv", "*.jsonl"):
        found += [f for f in sorted(repo.glob(pattern)) if f.is_file() and f not in found]
    return [f.name for f in found[:8]]


def find_seed(repo: Path, commits: list[str], command: str = "") -> tuple[str, str, str] | None:
    """(file, pattern, the line) of a seed written in the code of every commit given, or None.

    Files named in the run command are looked at first.
    """
    listed = gitio.git(repo, "ls-tree", "-r", "--name-only", commits[0], check=False).stdout.splitlines()
    files = [f for f in listed if f.endswith(".py")]
    files.sort(key=lambda f: (f not in command, f.count("/"), f))
    for name in files[:40]:
        texts = [gitio.git(repo, "show", f"{c}:{name}", check=False).stdout for c in commits]
        for pattern in _SEED_LINES:
            regex = re.compile(pattern if not pattern.startswith("^") else "(?m)" + pattern)
            if all(regex.search(text) for text in texts):
                m = regex.search(texts[0])
                line = texts[0][texts[0].rfind("\n", 0, m.start()) + 1 :].lstrip("\n").split("\n", 1)[0].strip()  # type: ignore[union-attr]
                before = re.sub(r"([\\.^$*+?{}\[\]|()])", r"\\\1", m.group(0)[: m.start(1) - m.start()].lstrip())  # type: ignore[union-attr]
                after = r"\)" if m.group(0)[: m.start(1) - m.start()].endswith("(") else ""  # type: ignore[union-attr]
                plain = rf"\b{before}(\d+){after}"  # what a person would write for this line
                return name, plain if all(re.search(plain, text) for text in texts) else regex.pattern, line
    return None


def find_score_name(output: str, logged: float) -> str | None:
    """The word printed before the score: the label whose number is, within 5%, the logged score."""
    best: tuple[float, str] | None = None
    for label in re.findall(r"([A-Za-z_][\w./-]*)[\"']?\s*[:=]\s*[-+]?[\d.]", output):
        value, _ = read_score(name_pattern(label), output)
        if value is None:
            continue
        distance = abs(value - logged) / max(abs(logged), 1e-300)
        if distance <= 0.05 and (best is None or distance < best[0]):
            best = (distance, label)
    return best[1] if best else None


def ask(question: str, default: str = "", *, choices: tuple[str, ...] = (), reader: Callable[[str], str] = input) -> str:
    """One question. Enter takes the default; with ``choices``, only those are taken."""
    hint = f" ({'/'.join(choices)})" if choices else ""
    shown = f" [{default}]" if default else ""
    while True:
        answer = reader(f"{question}{hint}{shown}: ").strip() or default
        if choices and answer.lower() not in choices:
            print(f"  Please answer {' or '.join(choices)}.")
            continue
        return answer.lower() if choices else answer


def ask_yes(question: str, default: bool = True, *, reader: Callable[[str], str] = input) -> bool:
    answer = reader(f"{question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    return default if not answer else answer in ("y", "yes")
