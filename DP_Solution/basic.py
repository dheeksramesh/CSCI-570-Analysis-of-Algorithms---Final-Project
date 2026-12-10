import sys
import time
import resource

DELTA = 30
ALPHA = {
    'A': {'A': 0,   'C': 110, 'G': 48,  'T': 94},
    'C': {'A': 110, 'C': 0,   'G': 118, 'T': 48},
    'G': {'A': 48,  'C': 118, 'G': 0,   'T': 110},
    'T': {'A': 94,  'C': 48,  'G': 110, 'T': 0},
}


def build_from_base(base, indices):
    s = base
    for i in indices:
        s = s[:i + 1] + s + s[i + 1:]
    return s


def read(path):
    with open(path) as f:
        lines = [line.strip() for line in f if line.strip()]
    strings = []
    base, indices = lines[0], []
    for line in lines[1:]:
        if line.isdigit():
            indices.append(int(line))
        else:                     
            strings.append(build_from_base(base, indices))
            base, indices = line, []
    strings.append(build_from_base(base, indices))
    return strings[0], strings[1]


def align(x, y):
    m = len(x)
    n = len(y)
    dp = [[0] * (n + 1) for i in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i * DELTA
    for j in range(n + 1):
        dp[0][j] = j * DELTA

    for i in range(1, m + 1):
        costs = ALPHA[x[i - 1]]
        prev, cur = dp[i - 1], dp[i]
        for j in range(1, n + 1):
            best = prev[j - 1] + costs[y[j - 1]]   
            up = prev[j] + DELTA                   
            if up < best:
                best = up
            left = cur[j - 1] + DELTA              
            if left < best:
                best = left
            cur[j] = best

    ax, ay = [], []
    i, j = m, n
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + ALPHA[x[i - 1]][y[j - 1]]:
            ax.append(x[i - 1])
            ay.append(y[j - 1])
            i -= 1
            j -= 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + DELTA:
            ax.append(x[i - 1])
            ay.append('_')
            i -= 1
        else:
            ax.append('_')
            ay.append(y[j - 1])
            j -= 1

    return dp[m][n], ''.join(reversed(ax)), ''.join(reversed(ay))


def peak_memory_kb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 1024 if sys.platform == 'darwin' else peak


def main():
    x, y = read(sys.argv[1])
    start = time.time()
    cost, ax, ay = align(x, y)
    elapsed_ms = (time.time() - start) * 1000
    memory_kb = float(peak_memory_kb())
    with open(sys.argv[2], 'w') as f:
        f.write(f"{cost}\n{ax}\n{ay}\n{elapsed_ms}\n{memory_kb}\n")


if __name__ == '__main__':
    main()