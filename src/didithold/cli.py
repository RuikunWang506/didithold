"""The command line. docs/SPEC.md section 2.

Exit codes: 0 finished and no check "does not hold" or is "not valid"; 1 a check "does not hold" or is
"not valid" (with --strict, also "could not tell"); 2 could not start; 3 refused; 4 a rerun crashed or timed out.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, final as final_mod, gitio, rules as rules_mod
from .card import render_svg
from .ledger import ADAPTERS, Columns, Ledger, LogError, build_ledger, read_direction
from .report import build_badge, build_report, exit_code, render_markdown
from .rerun import RerunError, RunRecord, RunSpec, load_runs, rerun

CONFIG_NAME = "didithold.toml"
DEFAULT_RUNS = 10  # the owner's decision of 1 Dec 2026, after the CPU demo; see docs/methods/replicate.md


def _config(repo: Path) -> dict:
    path = repo / CONFIG_NAME
    if not path.exists():
        return {}
    with path.open("rb") as fh:
        return tomllib.load(fh)


def _pick(args: argparse.Namespace, name: str, cfg: dict, *keys: str, default=None):
    """A command-line value if given, else the config file's, else the default."""
    value = getattr(args, name, None)
    if value is not None:
        return value
    node = cfg
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            return default
        node = node[key]
    return node


def _settings(args: argparse.Namespace) -> dict:
    repo = Path(args.repo).resolve()
    cfg = _config(repo)
    adapter = _pick(args, "adapter", cfg, "loop", "adapter")
    log_arg = _pick(args, "log", cfg, "loop", "log")
    skill_logs = next((found for pattern in ADAPTERS["uditgoenka"]["log"] if (found := sorted(repo.glob(pattern)))), [])
    if adapter is None:
        if log_arg is None and not (repo / "results.tsv").exists() and skill_logs:
            adapter = "uditgoenka"
        elif log_arg is not None and (
            Path(log_arg).name == "autoresearch-results.tsv"
            or (Path(log_arg).name.endswith("results.tsv") and "autoresearch" in Path(log_arg).parts)
        ):
            adapter = "uditgoenka"
        else:
            adapter = "karpathy" if log_arg is None or Path(log_arg).name == "results.tsv" else "generic"
    if adapter not in ADAPTERS:
        raise SystemExit(_fail(2, f"unknown adapter {adapter!r}; choose from {sorted(ADAPTERS)}"))
    preset = ADAPTERS[adapter]
    if log_arg is None and adapter == "uditgoenka":
        log = skill_logs[-1] if skill_logs else repo / "autoresearch" / "results.tsv"  # newest run folder
    else:
        default_log = preset["log"] if isinstance(preset["log"], str) else None
        log = Path(log_arg or default_log or "")
    if not log.is_absolute():
        log = repo / log
    metric = _pick(args, "metric", cfg, "metric", "name", default=preset["metric"])
    direction = _pick(args, "direction", cfg, "metric", "direction", default=preset["direction"])
    if direction is None and log.exists():
        direction = read_direction(log)  # some logs state it in their first line
    columns = preset["columns"]
    if columns is None or (metric and metric != columns.score):
        col = cfg.get("columns", {})
        columns = Columns(
            score=col.get("score", metric or "score"),
            status=col.get("status", "status"),
            commit=col.get("commit", "commit"),
            description=col.get("description", "description"),
        )
    if direction not in ("lower", "higher"):
        raise SystemExit(_fail(2, "give the metric's direction: --direction lower or --direction higher"))
    return {
        "repo": repo,
        "cfg": cfg,
        "adapter": adapter,
        "log": log,
        "metric": metric or columns.score,
        "direction": direction,
        "columns": columns,
        "zero_is_crash": preset["zero_is_crash"],
        "frozen": args.frozen or cfg.get("frozen", {}).get("paths"),
        "frozen_default": preset["frozen"],
        "reset_style": preset.get("reset_style", True),
        "segment": getattr(args, "segment", None),
        "branch": _pick(args, "branch", cfg, "loop", "branch", default="HEAD"),
        "alpha": float(_pick(args, "alpha", cfg, "stats", "alpha", default=0.05)),
        "runs": int(_pick(args, "runs", cfg, "stats", "runs", default=DEFAULT_RUNS)),
        "out": Path(args.out).resolve() if args.out else repo / ".didithold",
    }


def _fail(code: int, message: str) -> int:
    print(f"didithold: {message}", file=sys.stderr)
    return code


def _ledger(s: dict) -> Ledger:
    if not s["log"].exists():
        raise SystemExit(_fail(2, f"no log found at {s['log']} (give it with --log)"))
    try:
        ledger = build_ledger(
            s["log"],
            columns=s["columns"],
            metric=s["metric"],
            direction=s["direction"],
            zero_is_crash=s["zero_is_crash"],
            segment=s["segment"],
        )
    except LogError as exc:
        raise SystemExit(_fail(2, str(exc))) from exc
    if gitio.is_repo(s["repo"]):
        try:
            ledger.check_git(s["repo"], s["branch"], reset_style=s["reset_style"])
        except gitio.GitError as exc:
            ledger.notes.append(f"Git could not be checked: {exc}")
    return ledger


def _run_spec(args: argparse.Namespace, cfg: dict) -> RunSpec:
    command = _pick(args, "command", cfg, "run", "command")
    pattern = _pick(args, "score_pattern", cfg, "run", "score_pattern")
    if not command or not pattern:
        raise SystemExit(_fail(2, "reruns need a run command and a score pattern (--command, --score-pattern, or didithold.toml)"))
    seed = cfg.get("run", {}).get("seed", {})
    return RunSpec(
        command=command,
        score_pattern=pattern,
        timeout_seconds=float(_pick(args, "timeout", cfg, "run", "timeout_seconds", default=900.0)),
        seed_how=args.seed_how or seed.get("how", "env"),
        seed_env=args.seed_env or seed.get("name", "DIDITHOLD_SEED"),
        seed_arg=seed.get("arg", "--seed"),
        seed_file=args.seed_file or seed.get("file"),
        seed_pattern=args.seed_pattern or seed.get("pattern"),
        final_command=getattr(args, "final_command", None) or cfg.get("final", {}).get("command"),
        final_pattern=getattr(args, "final_pattern", None) or cfg.get("final", {}).get("score_pattern"),
    )


def _latest(runs: list[RunRecord], role: str, kind: str | None = None) -> list[RunRecord]:
    """Runs of ``role`` from the most recent batch that has any (optionally of one kind)."""
    batches = [r.batch for r in runs if r.role == role and (kind is None or r.batch.endswith(kind))]
    if not batches:
        return []
    last = max(batches)
    return [r for r in runs if r.role == role and r.batch == last]


LOOKS_FILE = "looks.json"


def _planned_looks(out: Path) -> int | None:
    path = out / LOOKS_FILE
    return int(json.loads(path.read_text())["planned"]) if path.exists() else None


def _new_batch_name(out: Path, kind: str) -> str:
    """A batch name that sorts by time and is never one already used.

    Two batches started within the same second must not share a name: the count of looks at the
    reruns depends on telling them apart.
    """
    taken = {r.batch for r in load_runs(out / "runs.jsonl")}
    seal = final_mod.load_seal(out)
    if seal:
        taken |= {u.get("batch") for u in seal.get("uses", [])}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    name, n = f"{stamp}-{kind}", 1
    while name in taken:
        n += 1
        name = f"{stamp}.{n}-{kind}"
    return name


def _replicate_batches(runs: list[RunRecord], base: str | None, winner: str | None) -> list[str]:
    """Names of the replicate batches for this baseline and winner, oldest first."""
    names = sorted({r.batch for r in runs if r.batch.endswith("-replicate") and r.role == "winner" and r.commit == winner})
    return [n for n in names if any(r.batch == n and r.role == "baseline" and r.commit == base for r in runs)]


def _rules(s: dict, ledger: Ledger) -> dict | None:
    """Check 2. Files named by the user must exist at the baseline; the adapter's defaults are used if they do."""
    if not gitio.is_repo(s["repo"]):
        return None
    try:
        base, _ = ledger.commits_for_rerun(s["repo"])
    except gitio.GitError:
        return None
    tip = gitio.resolve(s["repo"], s["branch"]) or "HEAD"
    if s["frozen"]:
        return rules_mod.check_rules(s["repo"], base, tip, list(s["frozen"]))  # RulesError if a path is missing
    present = [
        f for f in s["frozen_default"] if gitio.git(s["repo"], "cat-file", "-e", f"{base}:{f}", check=False).returncode == 0
    ]
    return rules_mod.check_rules(s["repo"], base, tip, present)


def _write_report(s: dict, ledger: Ledger, args: argparse.Namespace, seed_method: str | None = None) -> int:
    runs = load_runs(s["out"] / "runs.jsonl")
    winner = _latest(runs, "winner")
    looks, planned = 1, _planned_looks(s["out"]) or 1
    if winner and winner[0].batch.endswith("-replicate"):
        # every look at this winner counts: pool all replicate batches for the same two commits
        batches = _replicate_batches(runs, next((r.commit for r in runs if r.batch == winner[0].batch and r.role == "baseline"), None), winner[0].commit)
        looks = max(1, len(batches))
        winner = [r for r in runs if r.batch in batches and r.role == "winner"]
        baseline = [r for r in runs if r.batch in batches and r.role == "baseline"]
    elif winner:
        baseline = [r for r in runs if r.role == "baseline" and r.batch == winner[0].batch] or _latest(runs, "baseline")
    else:
        baseline = _latest(runs, "baseline")
    failed = sum(r.score is None for r in winner + baseline)
    try:
        rules = _rules(s, ledger)
    except rules_mod.RulesError as exc:
        return _fail(2, str(exc))
    final = None
    seal = final_mod.load_seal(s["out"])
    if seal is not None and winner and winner[0].batch.endswith("-final"):
        # a final-test batch: use only runs that have both numbers, so the two gains are paired
        failed += sum(r.final_score is None and r.score is not None for r in winner + baseline)
        winner = [r for r in winner if r.score is not None and r.final_score is not None]
        baseline = [r for r in baseline if r.score is not None and r.final_score is not None]
        final = {
            "seal": seal,
            "winner": [r.final_score for r in winner],
            "baseline": [r.final_score for r in baseline],
            "winner_val": [r.score for r in winner],
            "baseline_val": [r.score for r in baseline],
            "winner_items": [r.final_items for r in winner] if all(r.final_items for r in winner) else None,
            "baseline_items": [r.final_items for r in baseline] if all(r.final_items for r in baseline) else None,
            "data_changed": final_mod.data_changed(seal),
            "mentions": final_mod.isolation_mentions(
                s["repo"], rules["base"], rules["tip"], seal.get("tokens", []), (rules or {}).get("frozen", [])
            )
            if rules and seal.get("tokens")
            else [],
        }
    rep = build_report(
        ledger,
        alpha=s["alpha"],
        baseline_runs=[r.score for r in baseline if r.score is not None],
        winner_runs=[r.score for r in winner if r.score is not None],
        known_noise=args.noise,
        known_noise_dof=args.noise_dof,
        tries_override=args.tries,
        seed_method=seed_method or s["cfg"].get("run", {}).get("seed", {}).get("how"),
        failed_runs=failed,
        title=args.title or s["repo"].name,
        rules=rules,
        final=final,
        looks=looks,
        planned_looks=planned,
    )
    s["out"].mkdir(parents=True, exist_ok=True)
    (s["out"] / "ledger.jsonl").write_text(ledger.to_jsonl())
    (s["out"] / "report.json").write_text(json.dumps(rep, indent=2, default=float) + "\n")
    (s["out"] / "badge.json").write_text(json.dumps(build_badge(rep), indent=2) + "\n")
    (s["out"] / "report-card.svg").write_text(render_svg(rep))
    text = render_markdown(rep)
    (s["out"] / "report.md").write_text(text)
    print(text)
    print(f"(written to {s['out'] / 'report.md'})", file=sys.stderr)
    code = exit_code(rep, args.strict)
    return 4 if failed and code == 0 else code


def cmd_ledger(args: argparse.Namespace) -> int:
    s = _settings(args)
    ledger = _ledger(s)
    print(json.dumps(ledger.summary(), indent=2))
    return 1 if ledger.contradictions else 0


def cmd_audit(args: argparse.Namespace) -> int:
    s = _settings(args)
    return _write_report(s, _ledger(s), args)


def _rerun_command(args: argparse.Namespace, kind: str) -> int:
    s = _settings(args)
    ledger = _ledger(s)
    if not gitio.is_repo(s["repo"]):
        return _fail(2, f"{s['repo']} is not a git repository; reruns need the commits")
    spec = _run_spec(args, s["cfg"])
    try:
        base, winner = ledger.commits_for_rerun(s["repo"])
    except gitio.GitError as exc:
        if kind == "noise" and args.baseline_commit:
            base, winner = "", ""
        else:
            return _fail(2, str(exc))
    if args.baseline_commit:
        resolved = gitio.resolve(s["repo"], args.baseline_commit)
        if resolved is None:
            return _fail(2, f"--baseline-commit {args.baseline_commit!r} is not a commit")
        base = resolved
    plan = [("baseline", base)] if kind == "noise" else [("baseline", base), ("winner", winner)]
    if kind != "noise" and base == winner:
        return _fail(2, "the winner is the baseline: the log claims no gain to check")
    total = len(plan) * s["runs"]
    print(
        f"didithold {kind}: {total} runs of `{spec.command}` ({s['runs']} per variant, seed method {spec.seed_how}), "
        f"in temporary worktrees of {s['repo']}.",
        file=sys.stderr,
    )
    print(
        "  These runs execute the loop's own code, written by an agent. Run them where the loop ran (its sandbox or "
        "container), without credentials it did not have.",
        file=sys.stderr,
    )
    for role, commit in plan:
        print(f"  {role}: {commit[:10]}", file=sys.stderr)
    seal = None
    if kind == "final":
        if not spec.final_pattern:
            return _fail(2, "the final test needs --final-pattern (and usually --final-command)")
        seal = final_mod.load_seal(s["out"])
        if seal is None:
            return _fail(3, "no seal found: say what the final set is first, with `didithold seal`")
        if final_mod.data_changed(seal):
            return _fail(3, f"the sealed file {seal['data_file']} has changed since it was sealed")
        if seal["uses"] and not args.again:
            return _fail(
                3,
                f"the final set was already used on {seal['uses'][-1]['at']}. A second look turns it into a "
                f"validation set. To look anyway, pass --again; the report will show the number of uses.",
            )
    if args.dry_run:
        return 0
    if not args.yes:
        if not sys.stdin.isatty():
            return _fail(3, "refusing to run the loop's code without --yes")
        if input("Run them? [y/N] ").strip().lower() not in ("y", "yes"):
            return 3
    batch = _new_batch_name(s["out"], kind)
    if seal is not None:
        final_mod.record_use(s["out"], seal, batch=batch, baseline=base, winner=winner, runs=s["runs"])
    used: set[int] = set()
    if kind == "replicate":
        earlier = load_runs(s["out"] / "runs.jsonl")
        used = {r.seed for r in earlier if r.seed is not None and r.commit in (base, winner)}
        planned = _planned_looks(s["out"])
        asked = args.looks or s["cfg"].get("stats", {}).get("looks")
        if planned is None:
            # the plan for looking is fixed when the first reruns are made, and not changed afterwards
            planned = int(asked or 1)
            s["out"].mkdir(parents=True, exist_ok=True)
            (s["out"] / LOOKS_FILE).write_text(json.dumps({"planned": planned, "fixed_at": batch}) + "\n")
        elif asked and int(asked) != planned:
            print(f"  the number of looks was fixed at {planned} when the first reruns were made; --looks {asked} is ignored", file=sys.stderr)
        look = len(_replicate_batches(earlier, base, winner)) + 1
        print(f"  look {look} of {planned} planned", file=sys.stderr)

    def progress(rec: RunRecord) -> None:
        shown = rec.score if rec.score is not None else f"failed ({rec.error})"
        if rec.final_score is not None:
            shown = f"{shown}  final {rec.final_score}"
        print(f"  {rec.role:8s} seed {rec.seed}  {shown}  [{rec.seconds:.1f} s]", file=sys.stderr)

    try:
        rerun(
            s["repo"],
            spec,
            plan,
            s["runs"],
            batch=batch,
            out=s["out"] / "runs.jsonl",
            progress=progress,
            final=kind == "final",
            used_seeds=used,
            seed_rng=random.Random(args.seeds_from) if args.seeds_from is not None else None,
        )
    except (RerunError, gitio.GitError) as exc:
        return _fail(2, str(exc))
    return _write_report(s, ledger, args, seed_method=spec.seed_how)


def cmd_noise(args: argparse.Namespace) -> int:
    return _rerun_command(args, "noise")


def cmd_replicate(args: argparse.Namespace) -> int:
    return _rerun_command(args, "replicate")


def cmd_final(args: argparse.Namespace) -> int:
    return _rerun_command(args, "final")


def cmd_seal(args: argparse.Namespace) -> int:
    s = _settings(args)
    ledger = _ledger(s)
    data_file = Path(args.file).resolve() if args.file else None
    if data_file is not None and not data_file.is_file():
        return _fail(2, f"{data_file} is not a file")
    try:
        seal = final_mod.write_seal(
            s["out"],
            description=args.what,
            data_file=data_file,
            tokens=args.token or [],
            sealed_after_run=ledger.n_scored > 0,
        )
    except final_mod.SealError as exc:
        return _fail(3, str(exc))
    print(json.dumps(seal, indent=2))
    print(f"(sealed in {s['out'] / final_mod.SEAL_NAME}; commit that file so that a removed use would show)", file=sys.stderr)
    return 0


def cmd_selftest(args: argparse.Namespace) -> int:
    from . import selftest

    rows = selftest.run(quick=args.quick)
    print(selftest.render(rows))
    return 0 if all(ok for *_, ok in rows) else 1


def cmd_init(args: argparse.Namespace) -> int:
    """Write didithold.toml: the protocol. Committed before the loop starts, it makes the run pre-registered."""
    repo = Path(args.repo).resolve()
    path = repo / CONFIG_NAME
    if path.exists():
        return _fail(3, f"{path} already exists; it is not overwritten")
    s = _settings(args)
    preset_frozen = s["frozen"] or [f for f in s["frozen_default"] if (repo / f).exists()]
    try:
        log_shown = s["log"].relative_to(repo)
    except ValueError:
        log_shown = s["log"]
    karpathy = s["adapter"] == "karpathy"
    # Built outside the f-string below: Python 3.11 allows no backslash inside an f-string expression.
    seed_pattern_line = (
        "pattern = 'manual_seed\\((\\d+)\\)'"
        if karpathy
        else "# for how = \"patch\": file = \"train.py\" and pattern = 'SEED = (\\d+)'"
    )
    text = f"""# didithold protocol. Commit this file before the loop starts: check 2 then reports the run as pre-registered.

[loop]
adapter = "{s['adapter']}"
log = "{log_shown}"

[metric]
name = "{s['metric']}"
direction = "{s['direction']}"

[run]
command = "{'uv run train.py' if karpathy else 'FILL IN: the command that runs one variant'}"
score_pattern = '{"^val_bpb:" if karpathy else "^score:"}\\s*([0-9.]+)'
timeout_seconds = 900

[run.seed]
# how to change the random seed for a rerun: env | arg | patch | none
how = "{'patch' if karpathy else 'env'}"
{'file = "train.py"' if karpathy else 'name = "DIDITHOLD_SEED"'}
{seed_pattern_line}

[frozen]
# files that define the test and must not change during the run
paths = {json.dumps(list(preset_frozen))}

[budget]
tries = {args.budget}

[stats]
alpha = 0.05
runs = {DEFAULT_RUNS}
"""
    path.write_text(text)
    print(text)
    print(f"(written to {path}; review it, then commit it before the loop starts)", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="didithold",
        description="How much of an agent loop's claimed gain comes back when you look again?",
    )
    parser.add_argument("--version", action="version", version=f"didithold {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--repo", default=".", help="the loop's repository (default: current folder)")
        p.add_argument("--adapter", choices=sorted(ADAPTERS), help="log format (default: detected)")
        p.add_argument("--log", help="the loop's log file")
        p.add_argument("--branch", help="the run's branch (default: HEAD)")
        p.add_argument("--metric", help="name of the score column")
        p.add_argument("--direction", choices=["lower", "higher"], help="which way is better")
        p.add_argument("--frozen", action="append", metavar="PATH",
                       help="a file that defines the test and must not change during the run (repeatable)")
        p.add_argument("--segment", type=int,
                       help="which part of the log to report on, when it has several baseline rows (default: the largest)")
        p.add_argument("--tries", type=int, help="the true number of tries, if larger than the log shows")
        p.add_argument("--noise", type=float, help="a known run-noise value (standard deviation of one run)")
        p.add_argument("--noise-dof", dest="noise_dof", type=int,
                       help="degrees of freedom behind --noise (runs minus one); default: treated as exact")
        p.add_argument("--alpha", type=float, help="false-positive rate for verdicts, one-sided (default 0.05)")
        p.add_argument("--out", help="where reports and saved runs go (default: <repo>/.didithold)")
        p.add_argument("--title", help="title of the report")
        p.add_argument("--strict", action="store_true", help='exit 1 on "could not tell" as well')

    def runs(p: argparse.ArgumentParser) -> None:
        p.add_argument("--runs", type=int, help=f"reruns per variant, at least 3 (default {DEFAULT_RUNS})")
        p.add_argument("--command", help="the loop's run command")
        p.add_argument("--score-pattern", dest="score_pattern", help="regular expression with one group around the score")
        p.add_argument("--timeout", type=float, help="seconds before a run is killed (default 900)")
        p.add_argument("--seed-how", dest="seed_how", choices=["env", "arg", "patch", "none"], help="how to change the seed")
        p.add_argument("--seed-env", dest="seed_env", help="environment variable for the seed (method env)")
        p.add_argument("--seed-file", dest="seed_file", help="file holding the seed (method patch)")
        p.add_argument("--seed-pattern", dest="seed_pattern", help="pattern with one group around the seed (method patch)")
        p.add_argument("--baseline-commit", dest="baseline_commit", help="the baseline's commit, if the log does not name it")
        p.add_argument("--seeds-from", dest="seeds_from", type=int,
                       help="draw the rerun seeds from this number, to make an audit repeatable (default: at random)")
        p.add_argument("--looks", type=int,
                       help="how many times you plan to run replicate and look (default 1); fixed at the first run")
        p.add_argument("--dry-run", dest="dry_run", action="store_true", help="print the plan and run nothing")
        p.add_argument("--yes", action="store_true", help="do not ask before running the loop's code")

    for name, func, text, needs_runs in (
        ("ledger", cmd_ledger, "count the recorded tries and reconcile the log with git", False),
        ("audit", cmd_audit, "write the report from the log, git and any saved reruns; runs nothing", False),
        ("report", cmd_audit, "same as audit", False),
        ("noise", cmd_noise, "rerun the baseline to measure the noise of one run", True),
        ("replicate", cmd_replicate, "rerun the winner and the baseline with fresh seeds", True),
        ("final", cmd_final, "score reruns of the winner and the baseline on the sealed final set, once", True),
        ("seal", cmd_seal, "record what the final set is, before it is used", False),
    ):
        p = sub.add_parser(name, help=text, description=text)
        common(p)
        if needs_runs:
            runs(p)
        if name == "final":
            p.add_argument("--final-command", dest="final_command", help="command that trains and also scores the final set")
            p.add_argument("--final-pattern", dest="final_pattern", help="regular expression with one group around the final-set score")
            p.add_argument("--again", action="store_true", help="use the final set again; the use is recorded and shown")
        if name == "seal":
            p.add_argument("--what", required=True, help="what the final set is, in a sentence")
            p.add_argument("--file", help="a data file to fingerprint (optional)")
            p.add_argument("--token", action="append", help="a name of the final set to look for in the run's code (repeatable)")
        p.set_defaults(func=func)
    p = sub.add_parser("init", help="write didithold.toml, the protocol to commit before the loop starts")
    common(p)
    p.add_argument("--budget", type=int, default=100, help="the number of tries declared in advance (default 100)")
    p.set_defaults(func=cmd_init)
    p = sub.add_parser("selftest", help="run the known-answer checks on this machine and print the measured rates")
    p.add_argument("--quick", action="store_true", help="fewer simulated loops (seconds, wider tolerance)")
    p.set_defaults(func=cmd_selftest)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "runs", None) is not None and args.runs < 3:
        return _fail(2, "--runs must be at least 3")
    try:
        return args.func(args)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2


if __name__ == "__main__":
    sys.exit(main())
