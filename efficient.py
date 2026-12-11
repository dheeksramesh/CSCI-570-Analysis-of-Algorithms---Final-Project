#!/usr/bin/env python3

import sys
import time

try:
    import resource
except ImportError:  # resource is not available on Windows
    resource = None


GAP = 30
BASE_CASE_THRESHOLD = 16

# Character order: A, C, G, T
ALPHA = (
    (0, 110, 48, 94),
    (110, 0, 118, 48),
    (48, 118, 0, 110),
    (94, 48, 110, 0),
)

CODE = {letter: index for index, letter in enumerate("ACGT")}


def peak_memory_kb():
    """Return this process's peak resident memory in kilobytes."""
    if resource is not None:
        peak = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        # Linux reports KB; macOS reports bytes.
        return peak / 1024.0 if sys.platform == "darwin" else peak

    if sys.platform == "win32":
        import ctypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.WinDLL("Kernel32.dll")
        psapi = ctypes.WinDLL("Psapi.dll")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        get_memory_info = psapi.GetProcessMemoryInfo
        get_memory_info.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ProcessMemoryCounters),
            ctypes.c_ulong,
        ]
        get_memory_info.restype = ctypes.c_int

        if not get_memory_info(
            kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        ):
            raise ctypes.WinError()
        return counters.PeakWorkingSetSize / 1024.0

    raise RuntimeError("peak memory measurement is unsupported on this platform")


def read_input(path):
    """Read the input file and generate both complete strings."""
    with open(path, encoding="utf-8") as source:
        lines = [line.strip() for line in source if line.strip()]

    if len(lines) < 2:
        raise ValueError(
            "expected two sequences, each followed by zero or more indices"
        )

    x = lines[0]
    _validate_sequence(x, "first sequence")
    position = 1

    while position < len(lines) and lines[position].isdecimal():
        x = _duplicate_at_index(x, lines[position], "first sequence")
        position += 1

    if position >= len(lines):
        raise ValueError("missing second sequence")

    y = lines[position]
    _validate_sequence(y, "second sequence")
    position += 1

    while position < len(lines):
        y = _duplicate_at_index(y, lines[position], "second sequence")
        position += 1

    return x, y


def _validate_sequence(sequence, name):
    """Reject empty sequences and symbols outside the alignment alphabet."""
    if not sequence:
        raise ValueError(f"{name} must not be empty")

    invalid = next((letter for letter in sequence if letter not in CODE), None)
    if invalid is not None:
        raise ValueError(
            f"{name} contains invalid character {invalid!r}; "
            "expected only A, C, G, or T"
        )


def _duplicate_at_index(sequence, raw_index, name):
    """Duplicate a sequence by inserting its current contents after index."""
    if not raw_index.isdecimal():
        raise ValueError(
            f"expected a non-negative integer index for {name}, got {raw_index!r}"
        )

    index = int(raw_index)
    if index >= len(sequence):
        raise ValueError(
            f"index {index} for {name} is out of range for length {len(sequence)}"
        )

    insertion_point = index + 1
    return sequence[:insertion_point] + sequence + sequence[insertion_point:]


def last_row(x, x_indices, y, y_indices):
    """Compute the final DP row using two rows of memory.

    x and y contain integer-encoded characters.
    Descending index ranges perform the backward DP pass
    without copying or reversing the original strings.
    """
    previous = [j * GAP for j in range(len(y_indices) + 1)]

    for i, xi in enumerate(x_indices, start=1):
        penalties = ALPHA[x[xi]]
        current = [i * GAP] + [0] * len(y_indices)

        for j, yj in enumerate(y_indices, start=1):
            current[j] = min(
                previous[j - 1] + penalties[y[yj]],
                previous[j] + GAP,
                current[j - 1] + GAP,
            )

        previous = current

    return previous


def basic_alignment(x, y, encoded_x, encoded_y, a, b, c, d):
    """Align x[a:b] with y[c:d] using full DP and traceback."""
    m = b - a
    n = d - c

    dp = [[0] * (n + 1) for _ in range(m + 1)]

    for i in range(m + 1):
        dp[i][0] = i * GAP

    for j in range(n + 1):
        dp[0][j] = j * GAP

    for i in range(1, m + 1):
        xi = a + i - 1
        penalties = ALPHA[encoded_x[xi]]

        for j in range(1, n + 1):
            dp[i][j] = min(
                dp[i - 1][j - 1] + penalties[encoded_y[c + j - 1]],
                dp[i - 1][j] + GAP,
                dp[i][j - 1] + GAP,
            )

    first = []
    second = []

    i, j = m, n

    while i > 0 or j > 0:
        if (
            i > 0
            and j > 0
            and dp[i][j]
            == dp[i - 1][j - 1]
            + ALPHA[encoded_x[a + i - 1]][encoded_y[c + j - 1]]
        ):
            first.append(x[a + i - 1])
            second.append(y[c + j - 1])
            i -= 1
            j -= 1

        elif i > 0 and dp[i][j] == dp[i - 1][j] + GAP:
            first.append(x[a + i - 1])
            second.append("_")
            i -= 1

        else:
            first.append("_")
            second.append(y[c + j - 1])
            j -= 1

    return (
        dp[m][n],
        "".join(reversed(first)),
        "".join(reversed(second)),
    )


def efficient_alignment(x, y):
    """Return the optimal cost and both aligned input strings."""
    # Keep the shorter input along the DP row dimension.
    swapped = len(y) > len(x)

    if swapped:
        x, y = y, x

    # Bytes store each encoded nucleotide in one byte instead of a Python list
    # pointer, and are reused by both the linear-space and base-case DP.
    encoded_x = bytes(CODE[letter] for letter in x)
    encoded_y = bytes(CODE[letter] for letter in y)

    first_chunks = []
    second_chunks = []

    def solve(a, b, c, d):
        """Recursively align x[a:b] with y[c:d]."""
        m = b - a
        n = d - c

        # Empty first string: align the second string with gaps.
        if m == 0:
            first_chunks.append("_" * n)
            second_chunks.append(y[c:d])
            return n * GAP

        # Empty second string: align the first string with gaps.
        if n == 0:
            first_chunks.append(x[a:b])
            second_chunks.append("_" * m)
            return m * GAP

        # Use ordinary DP with traceback for small subproblems.
        if min(m, n) <= BASE_CASE_THRESHOLD:
            cost, first, second = basic_alignment(
                x, y, encoded_x, encoded_y, a, b, c, d
            )
            first_chunks.append(first)
            second_chunks.append(second)
            return cost

        # Divide the first string at its midpoint.
        middle = a + m // 2

        # Forward costs for the left half of x.
        forward = last_row(
            encoded_x,
            range(a, middle),
            encoded_y,
            range(c, d),
        )

        # Backward costs for the right half of x.
        backward = last_row(
            encoded_x,
            range(b - 1, middle - 1, -1),
            encoded_y,
            range(d - 1, c - 1, -1),
        )

        # Find the optimal split position in y.
        split = min(
            range(n + 1),
            key=lambda k: forward[k] + backward[n - k],
        )

        boundary = c + split

        # Release the DP rows before recursion.
        del forward, backward

        # Solve the left subproblem before the right subproblem
        # so the alignment fragments remain in the correct order.
        left_cost = solve(a, middle, c, boundary)
        right_cost = solve(middle, b, boundary, d)

        return left_cost + right_cost

    cost = solve(0, len(x), 0, len(y))

    first = "".join(first_chunks)
    second = "".join(second_chunks)

    # Restore the original input order.
    if swapped:
        first, second = second, first

    return cost, first, second


def main():
    if len(sys.argv) != 3:
        raise SystemExit(
            "Usage: python3 efficient.py input.txt output.txt"
        )

    input_path = sys.argv[1]
    output_path = sys.argv[2]

    try:
        x, y = read_input(input_path)
    except ValueError as error:
        raise SystemExit(f"Invalid input: {error}") from None

    start_time = time.perf_counter()
    cost, first, second = efficient_alignment(x, y)
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    with open(output_path, "w", encoding="utf-8") as destination:
        destination.write(f"{cost}\n")
        destination.write(first)
        destination.write("\n")
        destination.write(second)
        destination.write("\n")
        destination.write(f"{elapsed_ms:.6f}\n")

        # Capture peak RSS after writing both full alignments, without building
        # a second large string containing the entire output.
        memory_kb = peak_memory_kb()
        destination.write(f"{memory_kb:.6f}\n")


if __name__ == "__main__":
    main()
