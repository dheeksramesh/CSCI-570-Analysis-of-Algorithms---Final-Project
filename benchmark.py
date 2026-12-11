import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import subprocess
import sys

from DP_Solution.basic import read, ALPHA, DELTA
from efficient import BASE_CASE_THRESHOLD


ROOT = Path(__file__).resolve().parent
PROGRAMS = {
    'basic': ROOT / 'DP_Solution' / 'basic.py',
    'efficient': ROOT / 'efficient.py',
}
REPORT_FIELDS = [
    'M+N', 'Time in MS (Basic)', 'Time in MS (Efficient)',
    'Memory in KB (Basic)', 'Memory in KB (Efficient)',
]


def read_output(path, x, y):
    lines = path.read_text().splitlines()
    if len(lines) != 5:
        raise ValueError(f'{path}: expected 5 output lines')

    cost, ax, ay = int(lines[0]), lines[1], lines[2]
    elapsed_ms, memory_kb = float(lines[3]), float(lines[4])
    if not math.isfinite(elapsed_ms) or elapsed_ms < 0:
        raise ValueError(f'{path}: invalid time')
    if not math.isfinite(memory_kb) or memory_kb <= 0:
        raise ValueError(f'{path}: invalid memory')
    if len(ax) != len(ay) or not set(ax + ay) <= set('ACGT_'):
        raise ValueError(f'{path}: invalid alignment')
    if ax.replace('_', '') != x or ay.replace('_', '') != y:
        raise ValueError(f'{path}: alignment does not match the input')

    total = 0
    for a, b in zip(ax, ay):
        if a == b == '_':
            raise ValueError(f'{path}: gap aligned with gap')
        total += DELTA if '_' in (a, b) else ALPHA[a][b]
    if total != cost:
        raise ValueError(f'{path}: alignment costs {total}, output says {cost}')

    return {'cost': cost, 'time_ms': elapsed_ms, 'memory_kb': memory_kb}


def run(prog, inp, out, x, y, timeout):
    out.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [sys.executable, str(prog), str(inp), str(out)],
        cwd=ROOT, capture_output=True, text=True, timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(f'{prog.name} failed on {inp.name}: {result.stderr.strip()}')
    if result.stdout or result.stderr:
        raise ValueError(f'{prog.name} printed to the screen for {inp.name}')
    return read_output(out, x, y)


def write_csv(path, fields, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def check_samples(folder, output_dir, timeout):
    inputs = sorted(folder.glob('input*.txt'))
    if not inputs:
        raise ValueError(f'No sample inputs found in {folder}')

    rows = []
    for inp in inputs:
        expected_path = inp.with_name(inp.name.replace('input', 'output', 1))
        expected = int(expected_path.read_text().splitlines()[0])
        x, y = read(inp)
        for name, prog in PROGRAMS.items():
            out = output_dir / 'sample_outputs' / name / inp.name
            result = run(prog, inp, out, x, y, timeout)
            if result['cost'] != expected:
                raise ValueError(f'{name}, {inp.name}: cost {result["cost"]} != {expected}')
            rows.append({
                'input': inp.name, 'algorithm': name,
                'expected_cost': expected, 'cost': result['cost'], 'status': 'PASS',
            })
        print(f'PASS {inp.name}', flush=True)

    write_csv(
        output_dir / 'samples.csv',
        ['input', 'algorithm', 'expected_cost', 'cost', 'status'], rows,
    )


def benchmark(inputs, output_dir, repeats, timeout):
    rows = []
    fields = ['input', 'm', 'n', 'm+n', 'algorithm', 'run',
              'cost', 'time_ms', 'memory_kb', 'output_file']
    with (output_dir / 'runs.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()

        for inp, x, y in inputs:
            m, n = len(x), len(y)
            values = {name: [] for name in PROGRAMS}
            expected = None

            for i in range(1, repeats + 1):
                names = list(PROGRAMS)
                if i % 2 == 0:
                    names.reverse()
                for name in names:
                    out = output_dir / 'outputs' / name / inp.stem / f'run{i}.txt'
                    result = run(PROGRAMS[name], inp, out, x, y, timeout)
                    if expected is None:
                        expected = result['cost']
                    if result['cost'] != expected:
                        raise ValueError(f'{inp.name}: costs differ across algorithms or runs')
                    values[name].append(result)
                    writer.writerow({
                        'input': inp.name, 'm': m, 'n': n, 'm+n': m + n,
                        'algorithm': name, 'run': i, **result,
                        'output_file': str(out.relative_to(output_dir)),
                    })
                    f.flush()

            row = {'input': inp.name, 'm': m, 'n': n, 'm+n': m + n, 'cost': expected}
            for name in PROGRAMS:
                for metric in ('time_ms', 'memory_kb'):
                    row[f'{name}_{metric}'] = statistics.median(
                        result[metric] for result in values[name]
                    )
            rows.append(row)
            print(f'DONE {inp.name}: m+n={m + n}, cost={expected}', flush=True)

    return rows


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input-dir', type=Path, default=ROOT / 'DP_Solution' / 'Datapoints')
    parser.add_argument('--samples-dir', type=Path, default=ROOT / 'DP_Solution' / 'SampleTestCases')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'benchmark_results')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--timeout', type=float, default=300)
    parser.add_argument('--skip-samples', action='store_true')
    args = parser.parse_args()
    if args.repeats < 1 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('--repeats and --timeout must be positive')

    inputs = [(inp.resolve(), *read(inp)) for inp in args.input_dir.glob('*.txt')]
    inputs.sort(key=lambda item: (len(item[1]) + len(item[2]), item[0].name))
    if not inputs:
        parser.error(f'No input files found in {args.input_dir}')

    output_dir = args.output_dir.resolve()
    if output_dir.exists():
        parser.error(f'{output_dir} already exists; choose a new --output-dir')
    output_dir.mkdir(parents=True)

    metadata = {
        'status': 'running',
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'python': sys.version,
        'platform': platform.platform(),
        'processor': platform.processor(),
        'repeats': args.repeats,
        'aggregation': 'Median time and median peak memory, computed separately',
        'timing': 'Elapsed time from output line 4; both programs use time.time()',
        'memory': 'Peak process RSS in KB from output line 5, including interpreter memory',
        'processes': 'A new process for every algorithm, input and repetition; run sequentially',
        'efficient_base_case_threshold': BASE_CASE_THRESHOLD,
        'efficient_base_case_rule': f'min(m, n) <= {BASE_CASE_THRESHOLD}',
        'samples_checked': not args.skip_samples,
        'input_dir': str(args.input_dir.resolve()),
        'input_sha256': {inp.name: sha256(inp) for inp, x, y in inputs},
        'program_sha256': {name: sha256(prog) for name, prog in PROGRAMS.items()},
    }
    metadata_path = output_dir / 'metadata.json'
    metadata_path.write_text(json.dumps(metadata, indent=2) + '\n')

    try:
        if not args.skip_samples:
            check_samples(args.samples_dir.resolve(), output_dir, args.timeout)
        rows = benchmark(inputs, output_dir, args.repeats, args.timeout)
        fields = ['input', 'm', 'n', 'm+n', 'cost', 'basic_time_ms',
                  'efficient_time_ms', 'basic_memory_kb', 'efficient_memory_kb']
        write_csv(output_dir / 'summary.csv', fields, rows)
        report_rows = [dict(zip(REPORT_FIELDS, (
            row['m+n'], round(row['basic_time_ms'], 6), round(row['efficient_time_ms'], 6),
            round(row['basic_memory_kb'], 3), round(row['efficient_memory_kb'], 3),
        ))) for row in rows]
        write_csv(output_dir / 'report_table.csv', REPORT_FIELDS, report_rows)
    except Exception as error:
        metadata.update(status='failed', error=str(error))
        raise
    else:
        metadata['status'] = 'complete'
    finally:
        metadata_path.write_text(json.dumps(metadata, indent=2) + '\n')

    print(f'Results saved to {output_dir}')


if __name__ == '__main__':
    main()
