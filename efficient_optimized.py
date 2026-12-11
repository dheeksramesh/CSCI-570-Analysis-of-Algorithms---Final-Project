#!/usr/bin/env python3

import sys
import time
from itertools import islice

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



# Traceback moves stored in one byte per DP cell.
DIAG, UP, LEFT = 0, 1, 2


def cost_rows(encoded_y):
    """Return, for each nucleotide code, its mismatch penalty against every
    symbol of encoded_y.

    Penalties are at most 118, so each table is a bytes object (one byte per
    position). The inner DP loop then reads a penalty with a single zip step
    instead of two nested tuple lookups.
    """
    return [bytes(ALPHA[code][symbol] for symbol in encoded_y) for code in range(4)]


def last_row(encoded_x, costs, n):
    """Return the final DP row for encoded_x against a y of length n.

    costs[code][j] is the penalty for aligning nucleotide code with y[j].
    Only two rows are alive at a time. Rows are plain lists: array("l") would
    shrink each row, but importing it costs ~0.5 MB up front and slows every
    cell access, which outweighs the saving at this project's input sizes.
    """
    gap = GAP
    previous = list(range(0, (n + 1) * gap, gap))

    for i, code in enumerate(encoded_x, start=1):
        left = i * gap
        diagonal = previous[0]
        current = [left]
        append = current.append

        for cost, up in zip(costs[code], islice(previous, 1, None)):
            # Inline comparisons avoid a min() call and its tuple per cell.
            best = diagonal + cost
            candidate = up + gap
            if candidate < best:
                best = candidate
            candidate = left + gap
            if candidate < best:
                best = candidate
            append(best)
            diagonal = up
            left = best

        previous = current

    return previous


def basic_alignment(x, y, encoded_x, encoded_y, a, b, c, d):
    """Align x[a:b] with y[c:d] using two cost rows plus a one-byte-per-cell
    move table for the traceback, instead of a full table of Python ints.

    Ties are broken diagonal, then up, then left, which matches the
    traceback order in efficient.py, so both files produce identical output.
    """
    m = b - a
    n = d - c
    width = n + 1
    gap = GAP
    costs = cost_rows(encoded_y[c:d])

    moves = bytearray((m + 1) * width)
    moves[1:width] = bytes((LEFT,)) * n

    previous = list(range(0, width * gap, gap))

    for i in range(1, m + 1):
        row_costs = costs[encoded_x[a + i - 1]]
        left = i * gap
        diagonal = previous[0]
        current = [left]
        append = current.append
        row_start = i * width
        moves[row_start] = UP

        for index, (cost, up) in enumerate(
            zip(row_costs, islice(previous, 1, None)), start=row_start + 1
        ):
            best = diagonal + cost
            move = DIAG
            candidate = up + gap
            if candidate < best:
                best = candidate
                move = UP
            candidate = left + gap
            if candidate < best:
                best = candidate
                move = LEFT
            moves[index] = move
            append(best)
            diagonal = up
            left = best

        previous = current

    first = []
    second = []
    i, j = m, n

    while i > 0 or j > 0:
        move = moves[i * width + j]

        if move == DIAG:
            first.append(x[a + i - 1])
            second.append(y[c + j - 1])
            i -= 1
            j -= 1
        elif move == UP:
            first.append(x[a + i - 1])
            second.append("_")
            i -= 1
        else:
            first.append("_")
            second.append(y[c + j - 1])
            j -= 1

    return (
        previous[n],
        "".join(reversed(first)),
        "".join(reversed(second)),
    )


def efficient_alignment(x, y):
    """Return the optimal cost and both aligned input strings."""
    # Keep the shorter input along the DP row dimension.
    swapped = len(y) > len(x)

    if swapped:
        x, y = y, x

    encoded_x = bytes(CODE[letter] for letter in x)
    encoded_y = bytes(CODE[letter] for letter in y)

    first_chunks = []
    second_chunks = []

    def solve(a, b, c, d):
        """Recursively align x[a:b] with y[c:d]."""
        m = b - a
        n = d - c

        if m == 0:
            first_chunks.append("_" * n)
            second_chunks.append(y[c:d])
            return n * GAP

        if n == 0:
            first_chunks.append(x[a:b])
            second_chunks.append("_" * m)
            return m * GAP

        if min(m, n) <= BASE_CASE_THRESHOLD:
            cost, first, second = basic_alignment(
                x, y, encoded_x, encoded_y, a, b, c, d
            )
            first_chunks.append(first)
            second_chunks.append(second)
            return cost

        middle = a + m // 2

        # Build the penalty tables once and reverse them for the backward
        # pass, rather than recomputing them per pass.
        forward_costs = cost_rows(encoded_y[c:d])
        backward_costs = [row[::-1] for row in forward_costs]

        forward = last_row(encoded_x[a:middle], forward_costs, n)
        backward = last_row(encoded_x[middle:b][::-1], backward_costs, n)
        del forward_costs, backward_costs

        # Find the optimal split position in y with a plain loop instead of
        # min() over a lambda.
        split = 0
        best = forward[0] + backward[n]
        for k, (f, g) in enumerate(zip(forward, reversed(backward))):
            total = f + g
            if total < best:
                best = total
                split = k

        boundary = c + split
        del forward, backward

        left_cost = solve(a, middle, c, boundary)
        right_cost = solve(middle, b, boundary, d)

        return left_cost + right_cost

    cost = solve(0, len(x), 0, len(y))

    first = "".join(first_chunks)
    second = "".join(second_chunks)

    if swapped:
        first, second = second, first

    return cost, first, second
def main():
    if len(sys.argv) != 3:
        raise SystemExit(
            "Usage: python3 efficient_optimized.py input.txt output.txt"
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
