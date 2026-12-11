#!/usr/bin/env python3
"""Measure how BASE_CASE_THRESHOLD affects efficient.py, and chart it.

Usage:
    python3 results/threshold_experiment.py PROGRAM DATAPOINTS_DIR
        Measure, write threshold_results.csv, and draw both charts.
    python3 results/threshold_experiment.py --plot-only
        Redraw both charts from the existing threshold_results.csv.

Measurement: for each threshold, a temporary copy of PROGRAM is written with
BASE_CASE_THRESHOLD replaced, then run on
  - datapoints in5, in8, in11 and in15 (median of 5 runs), and
  - worst-case inputs for the base case: a random 16- or 64-character string
    against 20,000 characters (median of 3 runs). When the short length is
    <= T, the whole problem becomes one full-table base case.
Time and memory come from lines 4 and 5 of PROGRAM's output. The script
checks that the alignment cost is the same for every threshold.

Charts use only the standard library: each is drawn as SVG and rendered to
PNG with headless Google Chrome. Without Chrome, the SVG is kept instead.
"""

import csv
import math
import random
import re
import statistics
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS_CSV = HERE / "threshold_results.csv"
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

THRESHOLDS = (2, 8, 16, 32, 64)
CHOSEN = 16
DATAPOINTS = ("in5", "in8", "in11", "in15")
DATAPOINT_RUNS = 5
WORST_CASE_SHORT = (16, 64)
WORST_CASE_LONG = 20000
WORST_CASE_RUNS = 3


# --------------------------------------------------------------------------
# Measurement
# --------------------------------------------------------------------------

def generated_lengths(path):
    """Return the lengths of both generated strings in a datapoint file."""
    lines = [line.strip() for line in open(path) if line.strip()]
    strings, current = [], None
    for line in lines:
        if line.isdecimal():
            index = int(line) + 1
            current = current[:index] + current + current[index:]
        else:
            if current is not None:
                strings.append(current)
            current = line
    strings.append(current)
    return [len(s) for s in strings]


def run_medians(program, input_path, runs, out, costs):
    times, memories = [], []
    for _ in range(runs):
        subprocess.run(
            [sys.executable, str(program), str(input_path), str(out)], check=True
        )
        lines = out.read_text().split("\n")
        costs.add(lines[0])
        times.append(float(lines[3]))
        memories.append(float(lines[4]))
    return round(statistics.median(times), 1), round(statistics.median(memories))


def measure(program, datapoints):
    source = Path(program).read_text()
    pattern = r"^BASE_CASE_THRESHOLD = \d+$"
    if not re.search(pattern, source, flags=re.M):
        raise SystemExit(f"{program} has no BASE_CASE_THRESHOLD line")

    rows = []
    with tempfile.TemporaryDirectory() as workdir:
        workdir = Path(workdir)
        out = workdir / "out.txt"
        variants = {}
        for t in THRESHOLDS:
            variants[t] = workdir / f"threshold_{t}.py"
            variants[t].write_text(
                re.sub(pattern, f"BASE_CASE_THRESHOLD = {t}", source, flags=re.M)
            )

        inputs = []
        for name in DATAPOINTS:
            path = Path(datapoints) / f"{name}.txt"
            inputs.append(("datapoint", name, path,
                           sum(generated_lengths(path)), DATAPOINT_RUNS))

        rng = random.Random(570)
        for short in WORST_CASE_SHORT:
            path = workdir / f"worst_{short}.txt"
            path.write_text(
                "".join(rng.choice("ACGT") for _ in range(short)) + "\n"
                + "".join(rng.choice("ACGT") for _ in range(WORST_CASE_LONG))
                + "\n"
            )
            inputs.append(("worst_case", f"{short}x{WORST_CASE_LONG}", path,
                           short + WORST_CASE_LONG, WORST_CASE_RUNS))

        for kind, name, path, size, runs in inputs:
            costs = set()
            for t in THRESHOLDS:
                ms, kb = run_medians(variants[t], path, runs, out, costs)
                rows.append({
                    "kind": kind, "input": name, "m_plus_n": size,
                    "threshold": t, "median_time_ms": ms, "median_memory_kb": kb,
                })
            if len(costs) != 1:
                raise SystemExit(f"{name}: cost changed with threshold: {costs}")

    with open(RESULTS_CSV, "w", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {RESULTS_CSV}")


# --------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------

# Categorical slots 1-4, light mode, assigned in fixed order.
COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600")
SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
AXIS = "#bdbdbd"

WIDTH, HEIGHT = 400, 300
LEFT, RIGHT, TOP, BOTTOM = 52, 62, 78, 40


def line_chart(title, subtitle, footer, series, y_min, y_max, y_step,
               y_format, tip_format):
    """Return one SVG line chart as a string.

    series: list of (end_label, legend_label, {threshold: (value, extra)}).
    """
    thresholds = sorted(series[0][2])
    plot_w = WIDTH - LEFT - RIGHT
    plot_h = HEIGHT - TOP - BOTTOM
    lo, hi = math.log2(thresholds[0]), math.log2(thresholds[-1])

    def x(t):
        return LEFT + (math.log2(t) - lo) / (hi - lo) * plot_w

    def y(v):
        return TOP + (y_max - v) / (y_max - y_min) * plot_h

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'width="{WIDTH}" height="{HEIGHT}" font-family="Helvetica, Arial, sans-serif">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{SURFACE}"/>',
        f'<text x="12" y="20" font-size="13" font-weight="700" fill="{TEXT}">'
        f"{escape(title)}</text>",
        f'<text x="12" y="36" font-size="10" fill="{TEXT_2}">{escape(subtitle)}</text>',
    ]

    # Legend row.
    lx = 12
    for (_, label, _), color in zip(series, COLORS):
        out.append(
            f'<line x1="{lx}" y1="53" x2="{lx + 14}" y2="53" stroke="{color}" '
            f'stroke-width="2" stroke-linecap="round"/>'
            f'<circle cx="{lx + 7}" cy="53" r="3" fill="{color}"/>'
            f'<text x="{lx + 18}" y="56.5" font-size="9.5" fill="{TEXT}">'
            f"{escape(label)}</text>"
        )
        lx += 18 + len(label) * 5.0 + 10

    # Grid and y-axis labels.
    v = y_min
    while v <= y_max + 1e-9:
        out.append(
            f'<line x1="{LEFT}" x2="{LEFT + plot_w}" y1="{y(v):.1f}" y2="{y(v):.1f}" '
            f'stroke="{GRID}" stroke-width="1"/>'
            f'<text x="{LEFT - 6}" y="{y(v) + 3.5:.1f}" font-size="9.5" '
            f'text-anchor="end" fill="{TEXT_2}">{y_format(v)}</text>'
        )
        v += y_step
    out.append(
        f'<line x1="{LEFT}" x2="{LEFT + plot_w}" y1="{TOP + plot_h}" y2="{TOP + plot_h}" '
        f'stroke="{AXIS}" stroke-width="1"/>'
    )

    # Marker for the chosen threshold.
    out.append(
        f'<line x1="{x(CHOSEN):.1f}" x2="{x(CHOSEN):.1f}" y1="{TOP}" y2="{TOP + plot_h}" '
        f'stroke="{TEXT_2}" stroke-width="1" stroke-dasharray="3 3"/>'
        f'<text x="{x(CHOSEN) + 4:.1f}" y="{TOP + 10}" font-size="9.5" '
        f'fill="{TEXT_2}">chosen T = {CHOSEN}</text>'
    )

    # X-axis ticks and footer.
    for t in thresholds:
        out.append(
            f'<text x="{x(t):.1f}" y="{TOP + plot_h + 14}" font-size="9.5" '
            f'text-anchor="middle" fill="{TEXT_2}">{t}</text>'
        )
    out.append(
        f'<text x="{LEFT + plot_w / 2:.1f}" y="{HEIGHT - 10}" font-size="9.5" '
        f'text-anchor="middle" fill="{TEXT_2}">{escape(footer)}</text>'
    )

    # Lines, markers with hover tooltips (when viewed as SVG), end labels.
    ends = []
    for (end_label, label, points), color in zip(series, COLORS):
        path_d = " ".join(
            f"{'M' if i == 0 else 'L'}{x(t):.1f},{y(points[t][0]):.1f}"
            for i, t in enumerate(thresholds)
        )
        out.append(
            f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="2" '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
        )
        for t in thresholds:
            value, extra = points[t]
            tip = escape(tip_format(label, t, value, extra))
            out.append(
                f'<circle cx="{x(t):.1f}" cy="{y(value):.1f}" r="4" '
                f'fill="{color}" stroke="{SURFACE}" stroke-width="2">'
                f"<title>{tip}</title></circle>"
            )
        ends.append([y(points[thresholds[-1]][0]), end_label])

    # Nudge end labels apart so they never overlap.
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 11)
    for label_y, end_label in ends:
        out.append(
            f'<text x="{LEFT + plot_w + 9}" y="{label_y + 3.5:.1f}" font-size="9.5" '
            f'fill="{TEXT}">{escape(end_label)}</text>'
        )

    out.append("</svg>")
    return "\n".join(out) + "\n"


def save_chart(svg, name):
    """Render svg to HERE/name.png with headless Chrome, else keep the SVG."""
    png = HERE / f"{name}.png"
    if CHROME.exists():
        with tempfile.TemporaryDirectory() as workdir:
            svg_path = Path(workdir) / f"{name}.svg"
            svg_path.write_text(svg)
            subprocess.run(
                [str(CHROME), "--headless", "--disable-gpu", f"--screenshot={png}",
                 f"--window-size={WIDTH},{HEIGHT}", "--force-device-scale-factor=3",
                 "--hide-scrollbars", str(svg_path)],
                check=True, capture_output=True,
            )
        print(f"wrote {png}")
    else:
        svg_path = HERE / f"{name}.svg"
        svg_path.write_text(svg)
        print(f"Chrome not found; wrote {svg_path} instead of a PNG")


def load_rows():
    with open(RESULTS_CSV) as source:
        return list(csv.DictReader(source))


def runtime_chart(rows):
    grouped = {}
    for row in rows:
        if row["kind"] != "datapoint":
            continue
        entry = grouped.setdefault(
            row["input"], {"size": int(row["m_plus_n"]), "points": {}}
        )
        entry["points"][int(row["threshold"])] = (
            float(row["median_time_ms"]), float(row["median_memory_kb"])
        )

    series, values, memories = [], [], []
    for name, entry in sorted(grouped.items(), key=lambda item: item[1]["size"]):
        base = entry["points"][CHOSEN][0]
        points = {}
        for t, (ms, kb) in entry["points"].items():
            points[t] = (ms / base * 100, (ms, kb))
            values.append(ms / base * 100)
            memories.append(kb)
        series.append((name, f"{name} (m+n {entry['size']})", points))

    svg = line_chart(
        "Runtime vs. base-case threshold T",
        f"Median of {DATAPOINT_RUNS} runs per point, "
        f"each file indexed to its T = {CHOSEN} time (100%)",
        f"Base-case threshold T (log scale) · peak memory "
        f"{min(memories):,.0f}–{max(memories):,.0f} KB at every T",
        series,
        5 * math.floor((min(values) - 1) / 5),
        5 * math.ceil((max(values) + 1) / 5),
        5,
        lambda v: f"{v:.0f}%",
        lambda label, t, v, extra: (
            f"{label}, T = {t}: {extra[0]:.1f} ms ({v:.1f}% of T = {CHOSEN}), "
            f"{extra[1]:,.0f} KB"
        ),
    )
    save_chart(svg, "threshold_runtime")


def worst_case_chart(rows):
    grouped = {}
    for row in rows:
        if row["kind"] != "worst_case":
            continue
        grouped.setdefault(row["input"], {})[int(row["threshold"])] = (
            float(row["median_memory_kb"]), float(row["median_time_ms"])
        )

    series = []
    for name, points in sorted(
        grouped.items(), key=lambda item: int(item[0].split("x")[0])
    ):
        pretty = name.replace("x", " × ")
        series.append((pretty, f"{pretty} input", points))
    top = max(v for _, _, p in series for v, _ in p.values())

    svg = line_chart(
        "Peak memory vs. base-case threshold T",
        f"Short random string vs. {WORST_CASE_LONG:,} characters, "
        f"median of {WORST_CASE_RUNS} runs",
        "Base-case threshold T (log scale)",
        series, 0, 20000 * math.ceil(top / 20000), 20000,
        lambda v: f"{v / 1000:.0f}k KB" if v else "0",
        lambda label, t, v, extra: f"{label}, T = {t}: {v:,.0f} KB, {extra:.1f} ms",
    )
    save_chart(svg, "threshold_worst_case_memory")


def main():
    args = sys.argv[1:]
    if args == ["--plot-only"]:
        pass
    elif len(args) == 2:
        measure(*args)
    else:
        raise SystemExit(__doc__)

    rows = load_rows()
    runtime_chart(rows)
    worst_case_chart(rows)


if __name__ == "__main__":
    main()
