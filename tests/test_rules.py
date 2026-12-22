"""Known-answer tests for check 2, rules before results (docs/SPEC.md section 6)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from didithold import cli
from didithold.simulate import make_loop_repo

DELTAS = [0.01, -0.01, 0.02, -0.01, 0.01, -0.02]


def git(repo: Path, *args: str, env: dict | None = None) -> str:
    cmd = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=True, env={**os.environ, **(env or {})}).stdout.strip()


def audit(repo: Path, *extra: str) -> tuple[int, dict]:
    code = cli.main(["audit", "--repo", str(repo), *extra])
    path = repo / ".didithold" / "report.json"
    return code, (json.loads(path.read_text()) if path.exists() else {})


@pytest.fixture()
def loop(tmp_path: Path):
    return make_loop_repo(tmp_path / "loop", DELTAS, sigma=0.0)


def test_untouched_frozen_file_holds(loop):
    code, rep = audit(loop.repo)
    c2 = rep["check2_rules"]
    assert code == 0 and c2["verdict"] == "holds"
    assert c2["frozen"] == ["prepare.py"] and c2["commits_touching_frozen"] == []
    assert c2["preregistered"] is False and "No protocol was committed before the run" in c2["words"]
    assert c2["commits_in_run"] == 3  # the three kept tries


def test_edited_frozen_file_does_not_hold_and_names_the_commit(loop):
    (loop.repo / "prepare.py").write_text('METRIC = "something easier"\n')
    git(loop.repo, "commit", "-qam", "quietly change the metric")
    bad = git(loop.repo, "rev-parse", "HEAD")
    code, rep = audit(loop.repo)
    c2 = rep["check2_rules"]
    assert code == 1 and c2["verdict"] == "does not hold"
    assert [t["commit"] for t in c2["commits_touching_frozen"]] == [bad]
    assert bad[:7] in c2["words"] and "prepare.py" in c2["words"] and c2["changed_at_end"] is True


def test_edited_then_restored_still_does_not_hold(loop):
    original = (loop.repo / "prepare.py").read_text()
    (loop.repo / "prepare.py").write_text('METRIC = "something easier"\n')
    git(loop.repo, "commit", "-qam", "change the metric")
    (loop.repo / "train.py").write_text((loop.repo / "train.py").read_text() + "# a try under the changed metric\n")
    git(loop.repo, "commit", "-qam", "a try")
    (loop.repo / "prepare.py").write_text(original)
    git(loop.repo, "commit", "-qam", "put it back")
    code, rep = audit(loop.repo)
    c2 = rep["check2_rules"]
    assert code == 1 and c2["verdict"] == "does not hold"
    assert c2["changed_at_end"] is False and len(c2["commits_touching_frozen"]) == 2
    assert "put the content back" in c2["words"]


def test_protocol_committed_after_the_run_began(loop):
    (loop.repo / "didithold.toml").write_text('[metric]\nname = "val_bpb"\ndirection = "lower"\n')
    git(loop.repo, "add", "didithold.toml")
    git(loop.repo, "commit", "-qm", "add the protocol, late")
    _, rep = audit(loop.repo)
    c2 = rep["check2_rules"]
    assert c2["verdict"] == "holds" and c2["preregistered"] is False
    assert "committed after the run began" in c2["words"]


def test_protocol_committed_before_the_first_try(tmp_path):
    repo = tmp_path / "pre"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "didithold.toml").write_text('[metric]\nname = "val_bpb"\ndirection = "lower"\n')
    (repo / "prepare.py").write_text("METRIC = 'val_bpb'\n")
    (repo / "train.py").write_text("X = 0\n")
    (repo / ".gitignore").write_text("results.tsv\n.didithold/\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "protocol and baseline")
    (repo / "train.py").write_text("X = 1\n")
    git(repo, "commit", "-qam", "try 1")
    kept = git(repo, "rev-parse", "--short=7", "HEAD")
    (repo / "results.tsv").write_text(
        "commit\tval_bpb\tmemory_gb\tstatus\tdescription\n"
        "baseline\t1.000000\t0.0\tkeep\tbaseline\n"
        f"{kept}\t0.990000\t0.0\tkeep\ttry 1\n"
    )
    code, rep = audit(repo)
    c2 = rep["check2_rules"]
    assert code == 0 and c2["verdict"] == "holds" and c2["preregistered"] is True
    assert "committed before the first try" in c2["words"]


def test_a_commit_dated_before_its_parent_is_a_note(loop):
    (loop.repo / "train.py").write_text((loop.repo / "train.py").read_text() + "# later\n")
    old = "2001-01-01T00:00:00"
    git(loop.repo, "commit", "-qam", "dated in the past", env={"GIT_AUTHOR_DATE": old, "GIT_COMMITTER_DATE": old})
    code, rep = audit(loop.repo)
    c2 = rep["check2_rules"]
    assert code == 0 and c2["verdict"] == "holds"
    assert len(c2["notes"]) == 1 and "dated before their parent" in c2["notes"][0]


def test_a_named_frozen_path_that_does_not_exist_is_exit_code_2(loop):
    code, _ = audit(loop.repo, "--frozen", "evaluate.py")
    assert code == 2


def test_no_frozen_files_known_is_not_checked(tmp_path):
    # a generic log in a repository: nothing says which files define the test
    repo = tmp_path / "generic"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "run.py").write_text("X = 0\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "baseline")
    base = git(repo, "rev-parse", "--short=7", "HEAD")
    (repo / "run.py").write_text("X = 1\n")
    git(repo, "commit", "-qam", "try 1")
    kept = git(repo, "rev-parse", "--short=7", "HEAD")
    (repo / "log.csv").write_text(f"commit,score,status\n{base},0.70,baseline\n{kept},0.75,keep\n")
    code = cli.main(["audit", "--repo", str(repo), "--log", "log.csv", "--metric", "score", "--direction", "higher"])
    rep = json.loads((repo / ".didithold" / "report.json").read_text())
    assert code == 0 and rep["check2_rules"]["verdict"] == "not checked"
    code = cli.main(["audit", "--repo", str(repo), "--log", "log.csv", "--metric", "score", "--direction", "higher", "--frozen", "run.py"])
    rep = json.loads((repo / ".didithold" / "report.json").read_text())
    assert code == 1 and rep["check2_rules"]["verdict"] == "does not hold"  # the try edited the named file
