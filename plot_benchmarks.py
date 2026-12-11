import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('results_dir', nargs='?', type=Path, default=ROOT / 'benchmark_results')
    args = parser.parse_args()
    folder = args.results_dir

    metadata = json.loads((folder / 'metadata.json').read_text())
    if metadata['status'] != 'complete':
        parser.error('The benchmark did not finish successfully')
    with (folder / 'summary.csv').open(newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        parser.error('summary.csv is empty')
    rows.sort(key=lambda row: int(row['m+n']))
    sizes = [int(row['m+n']) for row in rows]

    for metric, label, title in (
        ('memory_kb', 'Memory (KB)', 'Memory vs problem size'),
        ('time_ms', 'Time (ms)', 'Time vs problem size'),
    ):
        fig, ax = plt.subplots(figsize=(8, 5))
        for name, color in (('basic', '#2463a6'), ('efficient', '#ce691a')):
            ax.plot(
                sizes, [float(row[f'{name}_{metric}']) for row in rows],
                label=name.capitalize(), marker='o', markersize=4,
                linewidth=1.8, color=color,
            )
        ax.set_title(title)
        ax.set_xlabel('Problem size (m + n)')
        ax.set_ylabel(label)
        ax.set_xlim(left=0)
        ax.set_ylim(bottom=0)
        ax.ticklabel_format(style='plain', axis='y')
        ax.grid(alpha=0.25)
        ax.legend()
        note = f'Median of {metadata["repeats"]} run(s) per algorithm and input.'
        if metric == 'time_ms':
            note += ' Elapsed time reported by each program.'
        fig.text(0.5, 0.015, note, ha='center', fontsize=8)
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        for extension in ('png', 'pdf'):
            path = folder / f'{metric}.{extension}'
            fig.savefig(path, dpi=300)
            print(path)
        plt.close(fig)


if __name__ == '__main__':
    main()
