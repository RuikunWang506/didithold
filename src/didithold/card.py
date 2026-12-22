"""The report card as a picture (SVG), for a README. docs/SPEC.md section 3.

One neutral palette for every outcome: the words carry the result, not the colours.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from .report import _fmt, _pct

WIDTH = 820
INK, MUTED, LINE, PAPER, PANEL = "#1f2933", "#52606d", "#cbd2d9", "#ffffff", "#f5f7fa"
SHADES = ["#9aa5b1", "#627d98", "#243b53"]  # light to dark, for the parts of the claimed gain
FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""


def _text(x: float, y: float, s: str, size: int = 14, fill: str = INK, weight: str = "400", anchor: str = "start") -> str:
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}" {FONT}>{escape(s)}</text>'


def _short_facts(rep: dict) -> list[tuple[str, str, str]]:
    """One short line per check: (name, verdict, fact)."""
    led, c2, c3, c4, c5 = (rep[k] for k in ("check1_ledger", "check2_rules", "check3_noise", "check4_winner", "check5_final"))
    f1 = f"{led['scored_tries']} scored tries, {led['kept']} kept, {led['crashed']} crashed; a lower bound"
    if c2["verdict"] == "holds":
        f2 = f"{', '.join(c2.get('frozen', []))} unchanged over {c2.get('commits_in_run', 0)} commits"
    elif c2["verdict"] == "does not hold":
        f2 = f"{len(c2.get('commits_touching_frozen', []))} commit(s) changed the files that define the test"
    else:
        f2 = "no files named as defining the test"
    if "noise" in c3:
        f3 = (
            f"one run moves by about {_fmt(c3['noise']['sd'])}; {c3['kept_steps_inside_noise']} of {c3['kept_steps']} kept steps, "
            f"{_pct(c3.get('share_of_gain_in_small_steps', 0.0))} of the claim, were too small for one comparison to see"
        )
    else:
        f3 = "the baseline was not rerun"
    if "replicated" in c4:
        r = c4["replicated"]
        f4 = f"{_pct(c4['share_held'])} of the claim came back on {r['n_winner']} reruns (interval {_pct(c4['share_low'])} to {_pct(c4['share_high'])})"
    elif "break_even_noise" in c4:
        f4 = f"not rerun; luck alone explains the claim if run noise is {_fmt(c4['break_even_noise'])} or more"
    else:
        f4 = "no gain claimed"
    if "final_gain" in c5:
        if c5.get("sets_differ") and "relative" in c5:
            f5 = f"gain is {_pct(c5['relative']['final'])} of the baseline on unseen data, {_pct(c5['relative']['rerun_validation'])} on the validation set"
        else:
            f5 = f"{_pct(c5['share_survives'])} of the claim is there on unseen data"
        f5 += f"; used {c5['uses']} time{'s' if c5['uses'] != 1 else ''}"
    else:
        f5 = "no final test was run"
    names = ["Every try counted", "Rules before results", "Can the test tell", "Winner, run again", "Final test, used once"]
    return list(zip(names, [led["verdict"], c2["verdict"], c3["verdict"], c4["verdict"], c5["verdict"]], [f1, f2, f3, f4, f5]))


def render_svg(rep: dict) -> str:
    c, c4, c5 = rep["claim"], rep["check4_winner"], rep["check5_final"]
    gain = c["claimed_gain"]
    parts: list[tuple[str, float]] = []
    if "replicated" in c4 and gain > 0:
        if "final_gain" in c5:
            middle = "difference between the two sets" if c5.get("sets_differ") else "fitted to the validation set"
            parts = [("seed luck", c4["seed_luck"]), (middle, c5["fitted_to_validation"]["size"]), ("there on unseen data", c5["final_gain"]["gain"])]
        else:
            parts = [("seed luck", c4["seed_luck"]), ("came back on rerun", c4["replicated"]["gain"])]
    rows = _short_facts(rep)
    bar_h = 52 + 22 * len(parts) if parts else 0
    row_h = 58
    height = 150 + bar_h + row_h * len(rows) + 34
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" '
        f'aria-label="didithold report card">',
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="10" fill="{PAPER}" stroke="{LINE}"/>',
        _text(28, 40, "didithold report card", 13, MUTED, "600"),
        _text(28, 70, rep.get("title") or "an agent loop", 20, INK, "600"),
        _text(
            28,
            100,
            f"Claimed: {c['metric']} {_fmt(c['baseline_score'])} to {_fmt(c['winner_score'])}, a gain of {_fmt(gain)}, "
            f"after at least {c['tries']} scored tries.",
            14,
        ),
    ]
    y = 128
    if parts:
        out.append(_text(28, y, "Where the claimed gain went", 13, MUTED, "600"))
        x, bar_w, total = 28.0, WIDTH - 56, sum(max(v, 0.0) for _, v in parts) or 1.0
        for i, (label, value) in enumerate(parts):
            w = bar_w * max(value, 0.0) / total
            shade = SHADES[i if len(parts) == 3 else i + 1]
            out.append(f'<rect x="{x:.1f}" y="{y + 12}" width="{max(w, 0.0):.1f}" height="22" fill="{shade}"/>')
            x += w
        for i, (label, value) in enumerate(parts):  # one legend line per part
            shade = SHADES[i if len(parts) == 3 else i + 1]
            ly = y + 46 + 22 * i
            out.append(f'<rect x="28" y="{ly}" width="11" height="11" fill="{shade}"/>')
            out.append(_text(46, ly + 10, f"{label}: {_fmt(value)} ({_pct(value / gain)} of the claim)", 13))
        y += bar_h
    out.append(f'<line x1="28" y1="{y + 6}" x2="{WIDTH - 28}" y2="{y + 6}" stroke="{LINE}"/>')
    y += 12
    for i, (name, verdict, fact) in enumerate(rows, start=1):
        top = y + row_h * (i - 1)
        out.append(f'<rect x="28" y="{top + 4}" width="{WIDTH - 56}" height="{row_h - 6}" rx="6" fill="{PANEL if i % 2 else PAPER}"/>')
        out.append(_text(40, top + 25, f"{i}. {name}", 14, INK, "600"))
        out.append(f'<rect x="{WIDTH - 160}" y="{top + 9}" width="120" height="22" rx="11" fill="{PAPER}" stroke="{MUTED}"/>')
        out.append(_text(WIDTH - 100, top + 25, verdict, 13, INK, "600", "middle"))
        shown = fact if len(fact) <= 118 else fact[:115].rstrip() + "..."
        out.append(_text(40, top + 45, shown, 12, MUTED))
    out.append(_text(28, height - 16, "The words carry the result; every outcome uses the same colours. Limits are in the full report.", 11, MUTED))
    out.append("</svg>")
    return "\n".join(out) + "\n"
