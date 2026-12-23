"""The badge, `init` and `selftest` (docs/SPEC.md sections 2 and 4)."""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

from didithold import cli, selftest
from didithold.ledger import Ledger, Try
from didithold.report import build_badge, build_report
from didithold.simulate import make_loop_repo

PY = sys.executable
RUN = ["--command", f"{PY} train.py", "--score-pattern", r"^val_bpb:\s*([0-9.]+)", "--yes", "--seeds-from", "1"]


def badge(repo: Path) -> dict:
    return json.loads((repo / ".didithold" / "badge.json").read_text())


def test_badge_states(tmp_path):
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.0, 0.05, 0.0], sigma=0.004)
    assert cli.main(["audit", "--repo", str(loop.repo)]) == 0
    b = badge(loop.repo)
    assert b == {"schemaVersion": 1, "label": "didithold", "message": "4+ tries counted | not rerun", "color": "blue"}
    assert cli.main(["replicate", "--repo", str(loop.repo), *RUN, "--runs", "4"]) == 0
    b = badge(loop.repo)
    assert b["message"].endswith("% held on 4 reruns | 4+ tries") and b["color"] == "blue"  # the badge names its reruns
    # a frozen file changed: the badge says that and nothing else, in the same colour
    (loop.repo / "prepare.py").write_text("METRIC = 'easier'\n")
    import subprocess

    subprocess.run(["git", "-C", str(loop.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qam", "x"], check=True)
    assert cli.main(["audit", "--repo", str(loop.repo)]) == 1
    assert badge(loop.repo) == {"schemaVersion": 1, "label": "didithold", "message": "test changed during run", "color": "blue"}


def test_badge_when_rerun_cannot_tell_or_gain_is_gone():
    tries = [Try(0, "baseline", 1.00, None), Try(1, "kept", 0.99, "abc1234")]
    led = Ledger(tries, "loss", "lower")
    rep = build_report(led, baseline_runs=[1.00, 1.02, 0.98, 1.01], winner_runs=[1.01, 0.99, 1.00, 1.02])
    assert build_badge(rep)["message"] == "4 reruns could not tell | 1+ tries"
    rep = build_report(led, baseline_runs=[1.00, 1.01, 0.99, 1.00], winner_runs=[1.10, 1.11, 1.09, 1.10])
    assert build_badge(rep)["message"] == "gain did not hold on 4 reruns | 1+ tries"


def test_init_writes_a_protocol_that_parses_and_is_not_overwritten(tmp_path):
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.01], sigma=0.0)
    assert cli.main(["init", "--repo", str(loop.repo), "--budget", "50"]) == 0
    cfg = tomllib.loads((loop.repo / "didithold.toml").read_text())
    assert cfg["loop"] == {"adapter": "karpathy", "log": "results.tsv"}
    assert cfg["metric"] == {"name": "val_bpb", "direction": "lower"}
    assert cfg["frozen"]["paths"] == ["prepare.py"] and cfg["budget"]["tries"] == 50 and cfg["stats"]["runs"] == 10
    # the seed is found in the code of both the baseline and the winner; the score by the metric's name
    assert cfg["run"]["seed"]["how"] == "patch" and cfg["run"]["seed"]["file"] == "train.py"
    assert cfg["run"]["score_name"] == "val_bpb" and cfg["run"]["command"] == "python train.py"
    assert cli.main(["init", "--repo", str(loop.repo)]) == 3
    assert cli.main(["audit", "--repo", str(loop.repo)]) == 0  # the written file is read back without error


def test_selftest_quick_passes_and_shows_the_known_limit(capsys):
    rows = selftest.run(quick=True)
    assert all(ok for *_, ok in rows), rows
    assert any(what.startswith("KNOWN LIMIT") for what, *_ in rows)
    assert cli.main(["selftest", "--quick"]) == 0
    assert "| Check | Expected | Measured | Within range |" in capsys.readouterr().out


def test_report_card_svg_is_valid_and_says_the_verdicts(tmp_path):
    import xml.etree.ElementTree as ET

    from didithold.card import render_svg

    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.0, 0.05, 0.0], sigma=0.004)
    assert cli.main(["replicate", "--repo", str(loop.repo), *RUN, "--runs", "4", "--title", "a <loop> & its claim"]) == 0
    svg = (loop.repo / ".didithold" / "report-card.svg").read_text()
    root = ET.fromstring(svg)  # well-formed, with the title escaped
    texts = [el.text or "" for el in root.iter("{http://www.w3.org/2000/svg}text")]
    assert "a <loop> & its claim" in texts
    assert texts.count("holds") >= 3 and "not checked" in texts  # no final test in this run
    assert any(t.startswith("seed luck:") for t in texts) and any(t.startswith("came back on rerun:") for t in texts)
    # one palette whatever the outcome
    rep = json.loads((loop.repo / ".didithold" / "report.json").read_text())
    rep["check4_winner"]["verdict"] = "does not hold"
    assert set(__import__("re").findall(r"#[0-9a-f]{6}", render_svg(rep))) == set(__import__("re").findall(r"#[0-9a-f]{6}", svg))
