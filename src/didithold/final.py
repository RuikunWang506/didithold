"""Check 5: the final test, used once. docs/SPEC.md section 9.

The seal is a small file, ``.didithold/final.json``, that says what the final set is and records
every use of it. A second use is refused unless the user insists, and is then shown in the
report. The file is plain and local: committing it is what makes a deleted use visible.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import gitio

SEAL_NAME = "final.json"


class SealError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_seal(out: Path) -> dict | None:
    path = out / SEAL_NAME
    return json.loads(path.read_text()) if path.exists() else None


def write_seal(
    out: Path, *, description: str, data_file: Path | None = None, tokens: list[str] | None = None, sealed_after_run: bool
) -> dict:
    if load_seal(out) is not None:
        raise SealError(f"a seal already exists at {out / SEAL_NAME}; it is not overwritten")
    seal = {
        "description": description,
        "data_file": str(data_file) if data_file else None,
        "sha256": _hash_file(data_file) if data_file else None,
        "tokens": tokens or [],
        "sealed_at": _now(),
        "sealed_after_run": sealed_after_run,
        "uses": [],
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / SEAL_NAME).write_text(json.dumps(seal, indent=2) + "\n")
    return seal


def record_use(out: Path, seal: dict, *, batch: str, baseline: str, winner: str, runs: int) -> dict:
    """Write the use down before any run starts, so an interrupted look still counts."""
    seal["uses"].append({"at": _now(), "batch": batch, "baseline": baseline, "winner": winner, "runs_per_variant": runs})
    (out / SEAL_NAME).write_text(json.dumps(seal, indent=2) + "\n")
    return seal


def mark_unscored(out: Path, seal: dict) -> None:
    """The last use produced no final-set score at all (the command failed), so nothing was looked at."""
    seal["uses"][-1]["scored"] = False
    (out / SEAL_NAME).write_text(json.dumps(seal, indent=2) + "\n")


def counted_uses(seal: dict) -> list[dict]:
    """Uses that count as a look. One that was interrupted counts; one known to have shown no score does not."""
    return [u for u in seal.get("uses", []) if u.get("scored", True)]


def data_changed(seal: dict) -> bool | None:
    """Has the sealed file changed since the seal? None if no file was sealed or it is gone."""
    if not seal.get("data_file") or not seal.get("sha256"):
        return None
    path = Path(seal["data_file"])
    if not path.exists():
        return None
    return _hash_file(path) != seal["sha256"]


def isolation_mentions(repo: Path, base: str, tip: str, tokens: list[str], frozen: list[str]) -> list[dict]:
    """Commits of the run whose changes mention a name of the final set, outside the frozen files.

    Weak evidence in both directions: code can read data without naming it, and a mention is
    not a read.
    """
    found: list[dict] = []
    exclude = [f":(exclude){p}" for p in frozen]
    for token in tokens:
        out = gitio.git(repo, "log", "--format=%H%x09%s", "-S", token, f"{base}..{tip}", "--", ".", *exclude, check=False).stdout
        for line in out.splitlines():
            commit, _, subject = line.partition("\t")
            found.append({"token": token, "commit": commit, "subject": subject})
    return found
