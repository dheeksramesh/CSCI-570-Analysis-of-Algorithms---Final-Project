"""Usage (from the project folder, next to basic.py):
    python3 check.py                # tests basic.py
    python3 check.py efficient.py   # tests efficient.py
Checks every SampleTestCases/inputN.txt against outputN.txt."""
import glob, os, re, subprocess, sys, tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from basic import read, ALPHA, DELTA   # reuse string generation + costs

prog = sys.argv[1] if len(sys.argv) > 1 else "basic.py"
folder = "SampleTestCases"
inputs = sorted(glob.glob(os.path.join(folder, "input*.txt")),
                key=lambda p: int(re.findall(r"\d+", os.path.basename(p))[-1]))
if not inputs:
    sys.exit(f"No input files found in {folder}/ (run this from the project folder)")

passed = 0
for inp in inputs:
    num = re.findall(r"\d+", os.path.basename(inp))[-1]
    exp_file = os.path.join(folder, f"output{num}.txt")
    problems = []
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as t:
        out = t.name
    try:
        r = subprocess.run(["python3", prog, inp, out], capture_output=True,
                           text=True, timeout=300)
        if r.returncode != 0:
            problems.append("crashed: " + r.stderr.strip().splitlines()[-1])
        elif r.stdout.strip():
            problems.append("program printed to screen (not allowed)")
        if not problems:
            lines = open(out).read().split("\n")
            if lines and lines[-1] == "":
                lines.pop()
            if len(lines) != 5:
                problems.append(f"output has {len(lines)} lines, need 5")
            else:
                cost, a, b = int(lines[0]), lines[1], lines[2]
                float(lines[3]); float(lines[4])
                x, y = read(inp)
                exp = int(open(exp_file).read().split("\n")[0])
                if cost != exp:
                    problems.append(f"cost {cost} != expected {exp}")
                if len(a) != len(b):
                    problems.append("aligned strings differ in length")
                elif a.replace("_", "") != x or b.replace("_", "") != y:
                    problems.append("alignment doesn't reproduce the input strings")
                else:
                    real = sum(DELTA if "_" in (u, v) else ALPHA[u][v] for u, v in zip(a, b))
                    if real != cost:
                        problems.append(f"alignment actually costs {real}, not {cost}")
    except Exception as e:
        problems.append(f"error: {e}")
    finally:
        if os.path.exists(out):
            os.remove(out)
    if problems:
        print(f"FAIL  {os.path.basename(inp)}: " + "; ".join(problems))
    else:
        passed += 1
        print(f"PASS  {os.path.basename(inp)}")
print(f"\n{passed}/{len(inputs)} passed")