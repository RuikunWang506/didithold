"""The command line. docs/SPEC.md section 2.

Exit codes: 0 finished and no check "does not hold" or is "not valid"; 1 a check "does not hold" or is
"not valid" (with --strict, also "could not tell"); 2 could not start; 3 refused; 4 the trial run or a rerun failed.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, final as final_mod, gitio, guide, rules as rules_mod
from .card import render_svg
from .ledger import ADAPTERS, Columns, Ledger, LogError, build_ledger, read_direction, read_header
from .report import build_badge, build_report, exit_code, render_markdown, render_terminal
from .rerun import (
    RerunError,
    RunRecord,
    RunSpec,
    check_seed_setting,
    compare_with_log,
    load_runs,
    name_pattern,
    rerun,
    trial_run,
)

CONFIG_NAME = "didithold.toml"
DEFAULT_RUNS = 10  # the owner's decision of 1 Dec 2026, after the CPU demo; see docs/methods/replicate.md


def _config(repo: Path) -> dict:
    path = repo / CONFIG_NAME
    if not path.exists():
        return {}
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(_fail(2, f"{CONFIG_NAME} cannot be read: {exc}")) from exc


def _say(text: str) -> None:
    print(text, file=sys.stderr)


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


def _settings(args: argparse.Namespace, *, quiet_direction: bool = False) -> dict:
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
    if direction not in ("lower", "higher") and not quiet_direction:
        if not log.exists():
            raise SystemExit(_fail(2, _no_log_words(repo, log)))
        raise SystemExit(_fail(2, "say which way the score is better: --direction lower or --direction higher"))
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


def _no_log_words(repo: Path, log: Path) -> str:
    """No log: say what was looked for, and name files here that could be it."""
    others = [f for f in guide.find_logs(repo) if f != log.name]
    hint = (
        f"If the log is one of these, name it with --log: {', '.join(others)}"
        if others
        else "Run this in the folder your loop ran in, or name the log with --log"
    )
    return f"no log found at {log}\n  {hint}"


def _ledger(s: dict) -> Ledger:
    if not s["log"].exists():
        raise SystemExit(_fail(2, _no_log_words(s["repo"], s["log"])))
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


def _run_spec(args: argparse.Namespace, cfg: dict, metric: str) -> RunSpec:
    """How to run one version. Without a score name or pattern, the score is the number after the metric's name."""
    command = _pick(args, "command", cfg, "run", "command")
    if not command:
        raise SystemExit(
            _fail(2, "it is not known yet how to run this loop's code.\n  Set it up once with: didithold init\n  or give the command with --command")
        )
    if args.score_pattern or args.score_name:
        pattern = args.score_pattern or name_pattern(args.score_name)
    else:
        run = cfg.get("run", {})
        pattern = run.get("score_pattern") or name_pattern(run.get("score_name") or metric)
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


def _usable(runs: list[RunRecord]) -> list[RunRecord]:
    """Runs of the batches that showed something. A batch that failed for a whole version (a mistyped
    command, say) compared nothing: it is not a look at the winner and says nothing about the noise."""
    needed = {"noise": ("baseline",), "replicate": ("baseline", "winner"), "final": ("baseline", "winner")}
    scored = {(r.batch, r.role) for r in runs if r.score is not None}
    ok = {b for b in {r.batch for r in runs} if all((b, role) in scored for role in needed.get(b.rsplit("-", 1)[-1], ()))}
    return [r for r in runs if r.batch in ok]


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
    runs = _usable(load_runs(s["out"] / "runs.jsonl"))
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
        configured=bool(s["cfg"].get("run", {}).get("command")),
    )
    s["out"].mkdir(parents=True, exist_ok=True)
    (s["out"] / "ledger.jsonl").write_text(ledger.to_jsonl())
    (s["out"] / "report.json").write_text(json.dumps(rep, indent=2, default=float) + "\n")
    (s["out"] / "badge.json").write_text(json.dumps(build_badge(rep), indent=2) + "\n")
    (s["out"] / "report-card.svg").write_text(render_svg(rep))
    text = render_markdown(rep)
    (s["out"] / "report.md").write_text(text)
    print(text if args.full else render_terminal(rep, _short_path(s["out"] / "report.md")))
    code = exit_code(rep, args.strict)
    return 4 if failed and code == 0 else code


def _short_path(path: Path) -> str:
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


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
    spec = _run_spec(args, s["cfg"], s["metric"])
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
    problem = check_seed_setting(s["repo"], spec, plan)
    if problem:
        return _fail(2, problem)
    total = len(plan) * s["runs"]
    versions = " and ".join(f"the {role} ({commit[:7]})" for role, commit in plan)
    _say(f"didithold {kind}: {s['runs']} runs each of {versions}, {total} in all, with `{spec.command}`.")
    if not args.no_trial:
        _say("  First comes one trial run of the baseline, to check the settings. It is not part of the result.")
    _say(
        "  These runs execute the loop's own code, written by an agent. Run them where the loop ran (its sandbox or\n"
        "  container), without credentials it did not have. Your branch is not touched."
    )
    seal = None
    if kind == "final":
        if not spec.final_pattern:
            return _fail(2, "the final test needs --final-pattern (and usually --final-command)")
        seal = final_mod.load_seal(s["out"])
        if seal is None:
            return _fail(3, "no seal found: say what the final set is first, with `didithold seal`")
        if final_mod.data_changed(seal):
            return _fail(3, f"the sealed file {seal['data_file']} has changed since it was sealed")
        uses = final_mod.counted_uses(seal)
        if uses and not args.again:
            return _fail(
                3,
                f"the final set was already used on {uses[-1]['at']}. A second look turns it into a "
                f"validation set. To look anyway, pass --again; the report will show the number of uses.",
            )
    if args.dry_run:
        return 0
    if not args.yes and not sys.stdin.isatty():
        return _fail(3, "refusing to run the loop's code without --yes")
    if not args.no_trial:
        if not args.yes and not guide.ask_yes("Do the trial run now?", False):
            return 3
        try:
            stop = _trial(s, ledger, spec, base, total)
        except (RerunError, gitio.GitError) as exc:
            return _fail(2, str(exc))
        except KeyboardInterrupt:
            return _fail(4, "stopped during the trial run; nothing was recorded")
        if stop:
            return stop
    if not args.yes and not guide.ask_yes(f"Do the {total} runs?", False):
        return 3
    batch = _new_batch_name(s["out"], kind)
    if seal is not None:
        final_mod.record_use(s["out"], seal, batch=batch, baseline=base, winner=winner, runs=s["runs"])
    used: set[int] = set()
    if kind == "replicate":
        every = load_runs(s["out"] / "runs.jsonl")
        used = {r.seed for r in every if r.seed is not None and r.commit in (base, winner)}
        earlier = _usable(every)
        # the plan is fixed by the first runs that showed something; a failed attempt fixes nothing
        planned = _planned_looks(s["out"]) if any(r.batch.endswith("-replicate") for r in earlier) else None
        asked = args.looks or s["cfg"].get("stats", {}).get("looks")
        if planned is None:
            # the plan for looking is fixed when the first reruns are made, and not changed afterwards
            planned = int(asked or 1)
            s["out"].mkdir(parents=True, exist_ok=True)
            (s["out"] / LOOKS_FILE).write_text(json.dumps({"planned": planned, "fixed_at": batch}) + "\n")
        elif asked and int(asked) != planned:
            _say(f"  the number of looks was fixed at {planned} when the first reruns were made; --looks {asked} is ignored")
        look = len(_replicate_batches(earlier, base, winner)) + 1
        if planned > 1 or look > 1:
            _say(f"  look {look} of {planned} planned")
    done = 0

    def progress(rec: RunRecord) -> None:
        nonlocal done
        done += 1
        shown = rec.score if rec.score is not None else f"failed ({rec.error})"
        if rec.final_score is not None:
            shown = f"{shown}  final {rec.final_score}"
        _say(f"  {done:3d}/{total}  {rec.role:8s} {shown}  (seed {rec.seed}, {_duration(rec.seconds)})")

    try:
        records = rerun(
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
    except KeyboardInterrupt:
        return _fail(4, f"stopped after {done} of {total} runs. The finished ones are saved, and they count: a comparison you have seen is a look.")
    if kind == "final" and all(r.final_score is None for r in records):
        final_mod.mark_unscored(s["out"], seal)  # type: ignore[arg-type]
    failed_role = next(
        (
            role
            for role, _ in plan
            if all((r.final_score if kind == "final" else r.score) is None for r in records if r.role == role)
        ),
        None,
    )
    if failed_role:
        why = next(r.error for r in records if r.role == failed_role)
        return _fail(
            4,
            f"stopped after {len(records)} of {total} runs: no run of the {failed_role} gave a score.\n  The first one said: {why}\n"
            + ("  No final-set score was seen, so the final set still counts as unused." if kind == "final" and all(r.final_score is None for r in records)
               else "  Nothing was compared, so this does not count as a look. Fix the problem and run the command again."),
        )
    return _write_report(s, ledger, args, seed_method=spec.seed_how)


def _duration(seconds: float) -> str:
    if seconds < 90:
        return f"{seconds:.1f} s" if seconds < 10 else f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} hours"


def _trial(s: dict, ledger: Ledger, spec: RunSpec, base: str, total: int) -> int:
    """One run of the baseline as the loop ran it. Returns an exit code to stop with, or 0 to go on."""
    _say("  Trial run of the baseline...")
    trial = trial_run(s["repo"], spec, base)
    if trial.score is None:
        return _fail(
            4,
            f"the trial run failed, so no more runs were made: {trial.error}\n"
            f"  The command was: {spec.command}\n  Fix it in {CONFIG_NAME} (or with --command, --score-name), then run this again.",
        )
    logged = ledger.baseline.score
    fit = compare_with_log(trial.score, logged, ledger.claimed_gain)  # type: ignore[arg-type]
    words = {
        "same": "exactly the score in the log",
        "close": f"close to the log's {logged:g}",
        "off": f"further from the log's {logged:g} than the whole claimed gain, so this machine or its data may differ from the loop's",
        "wrong": f"nothing like the log's {logged:g}",
    }[fit]
    _say(f"  Score read: {trial.score:g}, {words}.")
    if fit == "wrong":
        return _fail(
            4,
            "stopped: the wrong number is probably being read, or the code runs differently here.\n"
            f"  Check the score's name in {CONFIG_NAME} (or --score-name). If the number is right, add --no-trial to go on.",
        )
    _say(f"  One run took {_duration(trial.seconds)}; {total} runs will take about {_duration(trial.seconds * total)}.")
    return 0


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
    """Write didithold.toml: how to read the log and run the code again. Asks when there is someone to ask."""
    repo = Path(args.repo).resolve()
    path = repo / CONFIG_NAME
    if path.exists():
        return _fail(3, f"{path} already exists; it is not overwritten. Edit it, or delete it to start again.")
    asking = sys.stdin.isatty() and not args.yes
    if asking and not args.log and not _has_known_log(repo):
        found = guide.find_logs(repo)
        if found:
            _say("Files here that could be the loop's log: " + ", ".join(found))
        args.log = guide.ask("The loop's log file", found[0] if found else "results.tsv")
    columns: dict[str, str] = {}
    if asking and args.log and Path(args.log).name not in ("results.tsv", "autoresearch-results.tsv"):
        columns = _ask_columns(repo / args.log, args)
    if asking and not args.direction:
        try:
            s = _settings(argparse.Namespace(**{**vars(args), "direction": None}), quiet_direction=True)
        except SystemExit as exc:
            return int(exc.code or 2)
        if s["direction"] is None:
            args.direction = guide.ask("Which way is better for this score", "lower", choices=("lower", "higher"))
    s = _settings(args)
    if columns:
        s["columns"] = Columns(columns["score"], columns.get("status", "status"), columns.get("commit", "commit"), "description")
    ledger, commits = None, []
    if s["log"].exists():
        try:
            ledger = _ledger(s)
            commits = list(ledger.commits_for_rerun(repo))
        except SystemExit as exc:
            return int(exc.code or 2)
        except gitio.GitError as exc:
            _say(f"  Note: the baseline and the winner could not both be found in git ({exc}). Reruns need their commits.")
    karpathy = s["adapter"] == "karpathy"
    # uv runs a script in its project's environment only where there is a project
    with_uv = (repo / "uv.lock").exists() or (repo / "pyproject.toml").exists()
    guess = f"{'uv run' if with_uv else 'python'} train.py" if (repo / "train.py").exists() or karpathy else ""
    command = args.command or (guess if karpathy else "")
    if asking and not args.command:
        command = guide.ask("The command that runs one version and prints its score", guess)
    setup = guide.Setup(
        adapter=s["adapter"],
        log=str(s["log"].relative_to(repo)) if s["log"].is_relative_to(repo) else str(s["log"]),
        metric=s["metric"],
        direction=s["direction"],
        command=command,
        score_name=args.score_name or s["metric"],
        columns=columns,
        frozen=list(s["frozen"] or [f for f in s["frozen_default"] if (repo / f).exists()]),
        tries=args.budget,
        runs=s["runs"],
    )
    _choose_seed(setup, repo, commits, karpathy, asking)
    if asking and not setup.frozen:
        named = guide.ask("Files that define the test and must not change during the loop, separated by spaces (Enter for none)")
        setup.frozen = named.split()
    tested = False
    if ledger is not None and commits and setup.command and asking and guide.ask_yes("Test these settings now with one run of the baseline? (It runs the loop's code)", False):
        tested = _test_setup(setup, repo, ledger, commits[0])
    path.write_text(guide.render_config(setup))
    _say(f"\nSaved to {_short_path(path)}." + ("" if setup.command else " Fill in the run command there first."))
    if ledger is None:
        _say("Commit that file before the loop starts. When the loop is done, run: didithold audit")
    elif tested or not asking:
        _say("Next, run the baseline and the winner again: didithold replicate")
    else:
        _say("Next: didithold replicate (it starts with one trial run)")
    return 0


def _has_known_log(repo: Path) -> bool:
    return (repo / "results.tsv").exists() or any(any(repo.glob(p)) for p in ADAPTERS["uditgoenka"]["log"])


def _ask_columns(log: Path, args: argparse.Namespace) -> dict[str, str]:
    """For a log in no known format: which column is the score, and which names the commit."""
    if not log.exists():
        return {}
    try:
        header, numeric = read_header(log)
    except LogError as exc:
        raise SystemExit(_fail(2, str(exc))) from exc
    _say("Columns in the log: " + ", ".join(header))
    score = args.metric
    if not score:
        likely = [h for h in numeric if h.lower() not in ("step", "iteration", "epoch", "order", "run", "id", "seed", "timestamp", "time")]
        score = guide.ask("The column with the score", (likely or numeric or header)[0])
        args.metric = score
    if score not in header:
        raise SystemExit(_fail(2, f"the log has no column {score!r}"))
    columns = {"score": score}
    if "commit" not in header:
        commit = guide.ask("The column with the git commit of each try (Enter if there is none)")
        if commit:
            columns["commit"] = commit
    if "status" not in header:
        status = guide.ask("The column that says kept or discarded (Enter if there is none)")
        if status:
            columns["status"] = status
    return columns if len(columns) > 1 else {}


def _choose_seed(setup: guide.Setup, repo: Path, commits: list[str], karpathy: bool, asking: bool) -> None:
    """Find the seed in the code, else ask how the code gets it."""
    if karpathy and not commits:
        setup.seed_how, setup.seed_file, setup.seed_pattern = "patch", "train.py", r"manual_seed\((\d+)\)"
        return
    found = guide.find_seed(repo, commits, setup.command) if commits else None
    if found:
        file, pattern, line = found
        if not asking or guide.ask_yes(f"Found a random seed in {file}: `{line}`. Change it there for each run?"):
            setup.seed_how, setup.seed_file, setup.seed_pattern = "patch", file, pattern
            return
    if not asking:
        return
    how = guide.ask(
        "How does the code get its random seed? env = an environment variable, arg = a command-line option, none = it cannot be set",
        "env", choices=("env", "arg", "none"),
    )
    setup.seed_how = how
    if how == "env":
        setup.seed_env = guide.ask("The environment variable", setup.seed_env)
    elif how == "arg":
        setup.seed_arg = guide.ask("The option that takes the seed", setup.seed_arg)


def _test_setup(setup: guide.Setup, repo: Path, ledger: Ledger, base: str) -> bool:
    """One run of the baseline: does the command work, and which printed number is the score?"""
    _say("  Running the baseline once...")
    logged = ledger.baseline.score
    try:
        trial = trial_run(repo, RunSpec(setup.command, name_pattern(setup.score_name), setup.timeout_seconds), base)
    except (RerunError, gitio.GitError) as exc:
        _say(f"  The test could not be made: {exc}")
        return False
    if trial.score is None or compare_with_log(trial.score, logged, ledger.claimed_gain) == "wrong":  # type: ignore[arg-type]
        name = guide.find_score_name(trial.output, logged) if trial.output else None  # type: ignore[arg-type]
        if name:
            _say(f"  The score is printed after the word {name!r}.")
            setup.score_name = name
            return True
        if trial.score is None:
            _say(f"  It did not work: {trial.error}")
        else:
            _say(f"  It read {trial.score:g}, but the log says {logged:g}. That is probably the wrong number.")
        _say("  The settings are saved anyway; correct them in the file before you go on.")
        return False
    _say(f"  It works. Score read: {trial.score:g} (the log says {logged:g}). One run took {_duration(trial.seconds)}.")
    return True


OVERVIEW = """How much of an agent loop's claimed gain comes back when you look again?

Start here, in the folder your loop ran in:
  didithold audit        read the loop's log and git history; runs nothing
  didithold init         set up how to run the loop's code again (once)
  didithold replicate    run the baseline and the winner again, and report what came back

More:
  noise       run only the baseline again, to measure how much its score moves
  seal        name the data you kept back from the loop
  final       test the winner on that data, once
  report      write the report again from saved runs
  ledger      print the count of tries as JSON
  selftest    check the statistics on this machine

Help for one command: didithold replicate --help"""


def build_parser(show_all: bool = False) -> argparse.ArgumentParser:
    """The parser. Options most people never need are left out of --help unless ``show_all``."""
    parser = argparse.ArgumentParser(
        prog="didithold", usage="didithold COMMAND [options]", description=OVERVIEW, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--version", action="version", version=f"didithold {__version__}")
    sub = parser.add_subparsers(dest="cmd", metavar="COMMAND", help=argparse.SUPPRESS)

    def expert(p: argparse.ArgumentParser, *names: str, help: str, **kw) -> None:
        p.add_argument(*names, help=help if show_all else argparse.SUPPRESS, **kw)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--repo", default=".", metavar="FOLDER", help="the loop's repository (default: this folder)")
        p.add_argument("--log", metavar="FILE", help="the loop's log file (default: found by itself)")
        p.add_argument("--metric", metavar="COLUMN", help="the log's column with the score")
        p.add_argument("--direction", choices=["lower", "higher"], help="which way is better for the score")
        p.add_argument("--frozen", action="append", metavar="FILE",
                       help="a file that defines the test and must not change during the loop (repeatable)")
        expert(p, "--adapter", choices=sorted(ADAPTERS), help="log format (default: detected)")
        expert(p, "--branch", help="the run's branch (default: HEAD)")
        expert(p, "--segment", type=int,
               help="which part of the log to report on, when it has several baseline rows (default: the largest)")
        expert(p, "--tries", type=int, help="the true number of tries, if larger than the log shows")
        expert(p, "--noise", type=float, help="a known run-noise value (standard deviation of one run)")
        expert(p, "--noise-dof", dest="noise_dof", type=int,
               help="degrees of freedom behind --noise (runs minus one); default: treated as exact")
        expert(p, "--alpha", type=float, help="false-positive rate for verdicts, one-sided (default 0.05)")
        expert(p, "--out", metavar="FOLDER", help="where reports and saved runs go (default: <repo>/.didithold)")
        expert(p, "--title", help="title of the report")

    def output(p: argparse.ArgumentParser) -> None:
        p.add_argument("--full", action="store_true", help="print the full report, not the short version")
        expert(p, "--strict", action="store_true", help='exit 1 on "could not tell" as well')

    def runs(p: argparse.ArgumentParser) -> None:
        p.add_argument("--runs", type=int, metavar="N", help=f"runs of each version, at least 3 (default {DEFAULT_RUNS})")
        p.add_argument("--command", help="runs one version and prints its score (default: from didithold.toml)")
        p.add_argument("--score-name", dest="score_name", metavar="WORD",
                       help="the word printed just before the score (default: the metric's name)")
        p.add_argument("--dry-run", dest="dry_run", action="store_true", help="show the plan and run nothing")
        p.add_argument("--yes", action="store_true", help="do not ask before running the loop's code")
        expert(p, "--score-pattern", dest="score_pattern", help="regular expression with one group around the score, in place of --score-name")
        expert(p, "--no-trial", dest="no_trial", action="store_true", help="skip the trial run of the baseline that checks the settings")
        expert(p, "--timeout", type=float, help="seconds before a run is killed (default 900)")
        expert(p, "--seed-how", dest="seed_how", choices=["env", "arg", "patch", "none"], help="how to change the seed")
        expert(p, "--seed-env", dest="seed_env", help="environment variable for the seed (method env)")
        expert(p, "--seed-file", dest="seed_file", help="file holding the seed (method patch)")
        expert(p, "--seed-pattern", dest="seed_pattern", help="pattern with one group around the seed (method patch)")
        expert(p, "--baseline-commit", dest="baseline_commit", help="the baseline's commit, if the log does not name it")
        expert(p, "--seeds-from", dest="seeds_from", type=int,
               help="draw the rerun seeds from this number, to make an audit repeatable (default: at random)")
        expert(p, "--looks", type=int,
               help="how many times you plan to run replicate and look (default 1); fixed at the first run")

    def add(name: str, func, text: str) -> argparse.ArgumentParser:
        more = "" if show_all else f"More options, rarely needed: didithold {name} --help-all"
        p = sub.add_parser(name, description=text, epilog=more, usage=f"didithold {name} [options]")
        p.add_argument("--help-all", action="help", help=argparse.SUPPRESS)
        p.set_defaults(func=func)
        return p

    for name, func, text in (
        ("audit", cmd_audit, "Read the loop's log, its git history and any saved reruns, and write the report. Runs nothing."),
        ("report", cmd_audit, "The same as audit: write the report again from what is saved. Runs nothing."),
        ("ledger", cmd_ledger, "Count the recorded tries, compare the log with git, and print the result as JSON."),
        ("noise", cmd_noise, "Run the baseline again with new seeds, to measure how much one run's score moves by itself."),
        ("replicate", cmd_replicate, "Run the baseline and the winner again with new seeds, and report how much of the gain comes back."),
        ("final", cmd_final, "Score reruns of the baseline and the winner on the sealed data the loop never saw, once."),
        ("seal", cmd_seal, "Name the data you kept back from the loop, before it is used."),
    ):
        p = add(name, func, text)
        common(p)
        if name not in ("ledger", "seal"):
            output(p)
        if name in ("noise", "replicate", "final"):
            runs(p)
        if name == "final":
            p.add_argument("--final-command", dest="final_command", help="command that trains and also scores the final set")
            p.add_argument("--final-pattern", dest="final_pattern", help="regular expression with one group around the final-set score")
            p.add_argument("--again", action="store_true", help="use the final set again; the use is recorded and shown")
        if name == "seal":
            p.add_argument("--what", required=True, help="what the final set is, in a sentence")
            p.add_argument("--file", help="a data file to fingerprint (optional)")
            p.add_argument("--token", action="append", help="a name of the final set to look for in the run's code (repeatable)")
    p = add("init", cmd_init, "Set up how to read the loop's log and run its code again. Asks a few questions and writes didithold.toml.")
    common(p)
    p.add_argument("--command", help="runs one version and prints its score")
    p.add_argument("--score-name", dest="score_name", metavar="WORD", help="the word printed just before the score")
    p.add_argument("--yes", action="store_true", help="ask nothing; write what can be detected")
    expert(p, "--runs", type=int, help=f"runs of each version (default {DEFAULT_RUNS})")
    p.add_argument("--budget", type=int, default=100, metavar="N", help="the number of tries planned, if the loop has not started (default 100)")
    p = add("selftest", cmd_selftest, "Run the known-answer checks on this machine and print the measured error rates.")
    p.add_argument("--quick", action="store_true", help="fewer simulated loops (seconds, wider tolerance)")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = build_parser(show_all="--help-all" in argv)
    args = parser.parse_args(argv)
    if args.cmd is None:
        parser.print_help()
        return 2
    if getattr(args, "runs", None) is not None and args.runs < 3:
        return _fail(2, "--runs must be at least 3")
    try:
        return args.func(args)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    except (KeyboardInterrupt, EOFError):
        print(file=sys.stderr)
        return _fail(3, "stopped; nothing more was run")


if __name__ == "__main__":
    sys.exit(main())
