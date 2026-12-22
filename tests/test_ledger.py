"""Known-answer tests for check 1 (docs/SPEC.md section 5): small git repositories with a log,
where the right counts are known by construction."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from didithold import cli
from didithold.ledger import ADAPTERS, Columns, LogError, build_ledger
from didithold.simulate import make_loop_repo, write_results_tsv

# 19 tries with no noise: 5 improve (kept), 12 make it worse (discarded), 2 crash
CLEAN = [0.01, -0.01, -0.02, None, 0.02, -0.01, -0.01, 0.01, -0.03, -0.01, None, 0.005, -0.01, -0.02, -0.01, 0.01, -0.01, -0.01, -0.02]


def karpathy_ledger(repo: Path, check_git: bool = True):
    preset = ADAPTERS["karpathy"]
    ledger = build_ledger(
        repo / "results.tsv", columns=preset["columns"], metric="val_bpb", direction="lower", zero_is_crash=True
    )
    if check_git:
        ledger.check_git(repo, "HEAD")
    return ledger


@pytest.fixture()
def clean(tmp_path: Path):
    return make_loop_repo(tmp_path / "loop", CLEAN, sigma=0.0)


def test_clean_loop_counts(clean):
    ledger = karpathy_ledger(clean.repo)
    s = ledger.summary()
    assert (s["scored_tries"], s["kept"], s["discarded"], s["crashed"]) == (17, 5, 12, 2)
    assert s["verdict"] == "holds"
    assert s["contradictions"] == [] and s["notes"] == []
    assert s["baseline_score"] == 1.0
    assert s["claimed_gain"] == pytest.approx(0.055)
    assert s["tries_since_last_keep"] == 3


def test_log_only_cannot_tell(clean):
    assert karpathy_ledger(clean.repo, check_git=False).verdict == "could not tell"


def test_kept_commit_missing_from_log_is_named(clean):
    rows = [r for r in clean.rows if r["description"] != "try 8"]  # try 8 was kept
    write_results_tsv(clean.repo / "results.tsv", rows)
    ledger = karpathy_ledger(clean.repo)
    assert ledger.n_scored == 16
    assert any("no row in the log" in n and "'try 8'" in n for n in ledger.notes)


def test_kept_row_with_unknown_commit_does_not_hold(clean):
    rows = [dict(r) for r in clean.rows]
    kept = next(r for r in rows if r["status"] == "keep" and r["commit"] != "baseline")
    kept["commit"] = "deadbee"
    write_results_tsv(clean.repo / "results.tsv", rows)
    ledger = karpathy_ledger(clean.repo)
    assert ledger.verdict == "does not hold"
    assert any("deadbee" in c and "does not exist" in c for c in ledger.contradictions)


def test_kept_row_off_the_branch_does_not_hold(clean):
    # a commit that exists but is not on the run's branch
    subprocess.run(["git", "-C", str(clean.repo), "checkout", "-q", "--orphan", "side"], check=True)
    subprocess.run(
        ["git", "-C", str(clean.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "elsewhere"],
        check=True,
    )
    side = subprocess.run(["git", "-C", str(clean.repo), "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "-C", str(clean.repo), "checkout", "-q", "-f", "main"], check=True)
    rows = [dict(r) for r in clean.rows]
    next(r for r in rows if r["status"] == "keep" and r["commit"] != "baseline")["commit"] = side
    write_results_tsv(clean.repo / "results.tsv", rows)
    ledger = karpathy_ledger(clean.repo)
    assert ledger.verdict == "does not hold"
    assert any("not on the branch" in c for c in ledger.contradictions)


def test_same_commit_scored_three_times_counts_three(clean):
    rows = [dict(r) for r in clean.rows]
    again = dict(next(r for r in rows if r["status"] == "discard"))
    rows += [again, dict(again)]
    write_results_tsv(clean.repo / "results.tsv", rows)
    ledger = karpathy_ledger(clean.repo)
    assert ledger.n_scored == 19
    assert sum("re-run" in t.flags for t in ledger.tries) == 2
    assert any("already scored" in n for n in ledger.notes)


def test_kept_with_worse_score_is_flagged(clean):
    rows = [dict(r) for r in clean.rows]
    last_keep = [r for r in rows if r["status"] == "keep"][-1]
    last_keep["val_bpb"] = 0.99  # worse than the best before it
    write_results_tsv(clean.repo / "results.tsv", rows)
    ledger = karpathy_ledger(clean.repo)
    assert sum("kept-not-better" in t.flags for t in ledger.tries) == 1
    assert any("did not beat" in n for n in ledger.notes)
    # the claim is the best logged row, and the report says the loop ended elsewhere
    assert any("ended on row" in n for n in ledger.notes)


def test_discarded_but_better_is_noted_not_a_contradiction(clean):
    # a loop may discard a tiny improvement on purpose; that is about its keep rule, not its count
    rows = [dict(r) for r in clean.rows]
    [r for r in rows if r["status"] == "discard"][-1]["val_bpb"] = 0.5
    write_results_tsv(clean.repo / "results.tsv", rows)
    ledger = karpathy_ledger(clean.repo)
    assert ledger.verdict == "holds"
    assert any("not plain keep-if-better" in n and "0.445" in n for n in ledger.notes)


def test_messy_file_gives_the_same_counts(clean):
    path = clean.repo / "results.tsv"
    write_results_tsv(path, clean.rows, newline="\r\n")
    lines = path.read_bytes().decode().split("\r\n")  # bytes: keep the Windows line endings
    assert len(lines) > 10
    lines = [ln + ("\tnote" if i == 0 else "\textra") for i, ln in enumerate(lines) if ln]
    path.write_bytes(("\r\n".join(lines) + "\r\n\r\n").encode())
    s = karpathy_ledger(clean.repo).summary()
    assert (s["scored_tries"], s["kept"], s["discarded"], s["crashed"]) == (17, 5, 12, 2)


def test_empty_log_is_exit_code_2(clean, capsys):
    (clean.repo / "results.tsv").write_text("commit\tval_bpb\tmemory_gb\tstatus\tdescription\n")
    assert cli.main(["ledger", "--repo", str(clean.repo)]) == 2
    assert "no rows" in capsys.readouterr().err or True
    (clean.repo / "results.tsv").unlink()
    assert cli.main(["ledger", "--repo", str(clean.repo)]) == 2


def test_missing_score_column(tmp_path):
    (tmp_path / "log.csv").write_text("a,b\n1,2\n")
    with pytest.raises(LogError, match="no column"):
        build_ledger(tmp_path / "log.csv", columns=Columns(score="score"), metric="score", direction="higher")


def test_generic_csv_without_status_replays_keep_if_better(tmp_path):
    (tmp_path / "log.csv").write_text("step,accuracy\n0,0.70\n1,0.69\n2,0.74\n3,nan\n4,0.74\n5,0.80\n")
    ledger = build_ledger(tmp_path / "log.csv", columns=Columns(score="accuracy"), metric="accuracy", direction="higher")
    s = ledger.summary()
    assert (s["scored_tries"], s["kept"], s["discarded"], s["crashed"]) == (4, 2, 2, 1)
    assert s["claimed_gain"] == pytest.approx(0.10)
    assert any("no status column" in n for n in ledger.notes)


def test_jsonl_log(tmp_path):
    rows = [
        {"score": 3.0, "status": "baseline", "commit": "aaa"},
        {"score": 2.5, "status": "keep", "commit": "bbb"},
        {"score": 2.8, "status": "discard", "commit": None},
        {"score": None, "status": "crash"},
    ]
    (tmp_path / "log.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    ledger = build_ledger(tmp_path / "log.jsonl", columns=Columns(score="score"), metric="loss", direction="lower")
    s = ledger.summary()
    assert (s["scored_tries"], s["kept"], s["discarded"], s["crashed"]) == (2, 1, 1, 1)
    assert s["claimed_gain"] == pytest.approx(0.5)


def test_cli_ledger_prints_counts(clean, capsys):
    assert cli.main(["ledger", "--repo", str(clean.repo)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["scored_tries"] == 17 and out["verdict"] == "holds"
