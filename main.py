#!/usr/bin/env python3
"""Exact minimum slides for 4x4 sliding 15-puzzles, as fast as possible.

Method: IDA* (iterative-deepening A*) with an admissible heuristic that is
the maximum of two additive disjoint pattern-database (PDB) partitions:

    A: {1,2,5,6,9} {3,4,7,8,12} {10,11,13,14,15}
    G: {1,2,3,6,7} {4,8,11,12,15} {5,9,10,13,14}

Each PDB table holds, for every abstract state (positions of the group's
tiles plus the blank), the exact minimum number of moves of that group's
tiles needed to bring them home, where sliding a non-group tile costs 0
and sliding a group tile costs 1.  Summed over a partition this never
overestimates the true number of slides (every real slide is charged to
exactly one group), so the maximum of the two partition sums is also
admissible and IDA* proves optimality: it only stops when a solution is
found at a bound that no shorter solution can beat.

Tables are stored in tables.txt as (pdb - manhattan) // 2 in permutation
rank order, compressed (lzma) and base64-encoded.  The parity fact
pdb == manhattan (mod 2) makes the halving exact.  At run time each table
is decompressed once and lazily scattered into direct-indexed mmap caches
(storing residual + 1, with 0 = unknown) as abstract states are first met,
so the inner search loop is plain cache lookups.  A transposition table
keeps, per board, a proven lower bound on the remaining depth learned
from failed IDA* iterations and prunes revisits that cannot beat the
current bound.

Input:  /input/<id>.in  (1..14 boards, 4 lines of 4 ints each)
Output: /output/<id>.out (one minimum-move count per board, in order)
With no /input directory it reads boards from stdin and writes to stdout
(the brief's sample check).
"""

import base64
import lzma
import mmap
import os
import sys

GROUPS = (
    (1, 2, 5, 6, 9),
    (3, 4, 7, 8, 12),
    (10, 11, 13, 14, 15),
    (1, 2, 3, 6, 7),
    (4, 8, 11, 12, 15),
    (5, 9, 10, 13, 14),
)

# Neighbours of each cell, and neighbours excluding the cell we came from.
NEI = []
for _c in range(16):
    _r, _col = divmod(_c, 4)
    _ns = []
    if _r > 0:
        _ns.append(_c - 4)
    if _r < 3:
        _ns.append(_c + 4)
    if _col > 0:
        _ns.append(_c - 1)
    if _col < 3:
        _ns.append(_c + 1)
    NEI.append(tuple(_ns))
NEI2 = [[tuple(n for n in NEI[b] if n != p) for p in range(-1, 16)]
        for b in range(16)]

# Per tile: which group of partition A / G it belongs to (pair id 0..8)
# and the nibble shift of its position inside each group's code.
PAIR = [0] * 16
SHA = [0] * 16
SHB = [0] * 16
for _gi, _g in enumerate(GROUPS):
    for _i, _t in enumerate(_g):
        if _gi < 3:
            PAIR[_t] += _gi * 3
            SHA[_t] = 4 * _i
        else:
            PAIR[_t] += _gi - 3
            SHB[_t] = 4 * _i

# Manhattan-distance change when tile t slides from cell a to cell b.
DM = [0] * 4096
for _t in range(1, 16):
    _gr, _gc = divmod(_t - 1, 4)
    for _a in range(16):
        _da = abs(_a // 4 - _gr) + abs(_a % 4 - _gc)
        for _b in range(16):
            DM[(_t << 8) | (_a << 4) | _b] = (
                abs(_b // 4 - _gr) + abs(_b % 4 - _gc)) - _da

INFO = [(PAIR[t], SHA[t], SHB[t]) for t in range(16)]


def load_tables():
    """Decompress the six rank-ordered residual tables from tables.txt."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "tables.txt")
    with open(path, "r", encoding="ascii") as fh:
        lines = fh.read().splitlines()
    tables = []
    i = 0
    while i < len(lines):
        codec, _size = lines[i].split()
        i += 1
        chunks = []
        while i < len(lines) and not (lines[i].startswith("bz2 ")
                                      or lines[i].startswith("lzma ")):
            chunks.append(lines[i])
            i += 1
        raw = base64.b64decode("".join(chunks).encode("ascii"))
        tables.append(lzma.decompress(raw))
    return tables


RANK = load_tables()
# Direct-indexed scatter caches.  Anonymous mmap pages start zero-filled
# with no startup fill cost; 0 = unknown yet, stored value is residual + 1.
# Abstract code is 5 tile nibbles + blank nibble (24 bits).
DIRECT = [mmap.mmap(-1, 1 << 24) for _ in range(6)]

# Popcount / power-of-two / low-mask lookups for permutation ranking.
BC = [bin(i).count("1") for i in range(65536)]
POW2 = [1 << i for i in range(16)]
MASKLT = [(1 << i) - 1 for i in range(16)]

# Rank-prefix table for the low four nibbles of a five-tile code:
# A[lo] = (partial_rank << 16) | used_mask, where partial_rank uses the
# Lehmer weights 360360, 24024, 1716, 132 for the first four positions.
A = [0] * 65536
for _p0 in range(16):
    _m0 = 1 << _p0
    _b0 = _p0 * 360360
    for _p1 in range(16):
        _q1 = _p1 - (_m0 & ((1 << _p1) - 1)).bit_count()
        _m1 = _m0 | (1 << _p1)
        _b1 = _b0 + _q1 * 24024
        for _p2 in range(16):
            _q2 = _p2 - (_m1 & ((1 << _p2) - 1)).bit_count()
            _m2 = _m1 | (1 << _p2)
            _b2 = _b1 + _q2 * 1716
            _idx = _p0 | (_p1 << 4) | (_p2 << 8)
            for _p3 in range(16):
                _q3 = _p3 - (_m2 & ((1 << _p3) - 1)).bit_count()
                A[_idx | (_p3 << 12)] = ((_b2 + _q3 * 132) << 16) \
                    | (_m2 | (1 << _p3))


def make_scatter(rank, direct):
    """Scatter closure for one group: residual + 1 for a group code,
    via its permutation rank, cached into that group's direct cache."""
    def scatter(code, _A=A, _BC=BC, _POW2=POW2, _MASKLT=MASKLT,
                _rank=rank, _direct=direct):
        a = _A[code & 65535]
        mask = a & 65535
        p4 = (code >> 16) & 15
        blank = code >> 20
        q4 = p4 - _BC[mask & _MASKLT[p4]]
        mask |= _POW2[p4]
        q5 = blank - _BC[mask & _MASKLT[blank]]
        r = _rank[(a >> 16) + q4 * 11 + q5] + 1
        _direct[code] = r
        return r
    return scatter


SCATTER = [make_scatter(RANK[_gi], DIRECT[_gi]) for _gi in range(6)]



def solve(board):
    """Exact minimum number of slides for one solvable board."""
    pos = [0] * 16
    for i, t in enumerate(board):
        pos[t] = i
    codes = []
    for g in GROUPS:
        c = 0
        for i, t in enumerate(g):
            c |= pos[t] << (4 * i)
        codes.append(c)
    manh = 0
    for t in range(1, 16):
        manh += abs(pos[t] // 4 - (t - 1) // 4) + abs(pos[t] % 4 - (t - 1) % 4)
    if manh == 0:
        return 0

    d0, d1, d2, d3, d4, d5 = DIRECT
    b0 = pos[0]
    b20 = b0 << 20
    # Cached values are residual + 1 (0 = unknown), hence the -3 sums.
    r0 = d0[codes[0] | b20]
    if r0 == 0:
        r0 = SCATTER[0](codes[0] | b20)
    r1 = d1[codes[1] | b20]
    if r1 == 0:
        r1 = SCATTER[1](codes[1] | b20)
    r2 = d2[codes[2] | b20]
    if r2 == 0:
        r2 = SCATTER[2](codes[2] | b20)
    r3 = d3[codes[3] | b20]
    if r3 == 0:
        r3 = SCATTER[3](codes[3] | b20)
    r4 = d4[codes[4] | b20]
    if r4 == 0:
        r4 = SCATTER[4](codes[4] | b20)
    r5 = d5[codes[5] | b20]
    if r5 == 0:
        r5 = SCATTER[5](codes[5] | b20)
    s1 = r0 + r1 + r2 - 3
    s2 = r3 + r4 + r5 - 3
    h = manh + 2 * (s1 if s1 > s2 else s2)

    # Depth parity is fixed by the permutation parity (blank = 16th item),
    # so IDA* bounds step by 2 from the first bound of the right parity.
    seq = [t if t else 16 for t in board]
    inv = 0
    for i in range(16):
        si = seq[i]
        for j in range(i + 1, 16):
            if si > seq[j]:
                inv += 1
    par = inv & 1
    bound = h if (h & 1) == par else h + 1

    board = list(board)
    tt = {}
    code0 = 0
    for i, t in enumerate(board):
        code0 |= t << (4 * i)

    def dfs(g, bound, blank, prev, c0, c1, c2, c3, c4, c5, manh, code,
            _NEI2=NEI2, _INFO=INFO, _DM=DM,
            _s0=SCATTER[0], _s1=SCATTER[1], _s2=SCATTER[2],
            _s3=SCATTER[3], _s4=SCATTER[4], _s5=SCATTER[5],
            _tt=tt, _ttget=tt.get, _board=board,
            _d0=d0, _d1=d1, _d2=d2, _d3=d3, _d4=d4, _d5=d5):
        ent = _ttget(code)
        if ent is not None and g + ent > bound:
            return g + ent
        nxt = 999
        for nb in _NEI2[blank][prev + 1]:
            t = _board[nb]
            # Manhattan first.  Each partial f below (Manhattan alone,
            # then + partition A, then max with G) is a lower bound on
            # the full f, so pruning and next-bound use are exact-safe;
            # cached residuals are stored +1 (0 = unknown), hence -3.
            nm = manh + _DM[(t << 8) | (nb << 4) | blank]
            if nm == 0:
                if g + 1 <= bound:
                    return -1
                if g + 1 < nxt:
                    nxt = g + 1
                continue
            f = g + 1 + nm
            if f > bound:
                if f < nxt:
                    nxt = f
                continue
            d = blank - nb
            pair, sha, shb = _INFO[t]
            da = d << sha
            db = d << shb
            if pair == 0:
                nc0 = c0 + da; nc1 = c1; nc2 = c2
                nc3 = c3 + db; nc4 = c4; nc5 = c5
            elif pair == 1:
                nc0 = c0 + da; nc1 = c1; nc2 = c2
                nc3 = c3; nc4 = c4 + db; nc5 = c5
            elif pair == 2:
                nc0 = c0 + da; nc1 = c1; nc2 = c2
                nc3 = c3; nc4 = c4; nc5 = c5 + db
            elif pair == 3:
                nc0 = c0; nc1 = c1 + da; nc2 = c2
                nc3 = c3 + db; nc4 = c4; nc5 = c5
            elif pair == 4:
                nc0 = c0; nc1 = c1 + da; nc2 = c2
                nc3 = c3; nc4 = c4 + db; nc5 = c5
            elif pair == 5:
                nc0 = c0; nc1 = c1 + da; nc2 = c2
                nc3 = c3; nc4 = c4; nc5 = c5 + db
            elif pair == 6:
                nc0 = c0; nc1 = c1; nc2 = c2 + da
                nc3 = c3 + db; nc4 = c4; nc5 = c5
            elif pair == 7:
                nc0 = c0; nc1 = c1; nc2 = c2 + da
                nc3 = c3; nc4 = c4 + db; nc5 = c5
            else:
                nc0 = c0; nc1 = c1; nc2 = c2 + da
                nc3 = c3; nc4 = c4; nc5 = c5 + db
            nb20 = nb << 20
            x = nc0 | nb20
            r0 = _d0[x]
            if r0 == 0:
                r0 = _s0(x)
            x = nc1 | nb20
            r1 = _d1[x]
            if r1 == 0:
                r1 = _s1(x)
            x = nc2 | nb20
            r2 = _d2[x]
            if r2 == 0:
                r2 = _s2(x)
            s1 = r0 + r1 + r2 - 3
            f += 2 * s1
            if f > bound:
                if f < nxt:
                    nxt = f
                continue
            x = nc3 | nb20
            r3 = _d3[x]
            if r3 == 0:
                r3 = _s3(x)
            x = nc4 | nb20
            r4 = _d4[x]
            if r4 == 0:
                r4 = _s4(x)
            x = nc5 | nb20
            r5 = _d5[x]
            if r5 == 0:
                r5 = _s5(x)
            s2 = r3 + r4 + r5 - 3
            if s2 > s1:
                f += 2 * (s2 - s1)
                if f > bound:
                    if f < nxt:
                        nxt = f
                    continue
            _board[blank] = t
            _board[nb] = 0
            r = dfs(g + 1, bound, nb, blank, nc0, nc1, nc2, nc3, nc4,
                    nc5, nm,
                    code + (t << (4 * blank)) - (t << (4 * nb)))
            _board[nb] = t
            _board[blank] = 0
            if r == -1:
                return -1
            if r < nxt:
                nxt = r
        if nxt < 999:
            _tt[code] = nxt - g
        return nxt

    while True:
        r = dfs(0, bound, b0, -1, codes[0], codes[1], codes[2], codes[3],
                codes[4], codes[5], manh, code0)
        if r == -1:
            return bound
        bound = r if (r & 1) == par else r + 1


def main():
    if os.path.isdir("/input"):
        names = [n for n in os.listdir("/input") if n.endswith(".in")]
        names.sort()
        name = names[0]
        with open(os.path.join("/input", name), "r",
                  encoding="utf-8") as fh:
            data = fh.read()
        nums = [int(x) for x in data.split()]
        answers = [str(solve(nums[i:i + 16]))
                   for i in range(0, len(nums), 16)]
        os.makedirs("/output", exist_ok=True)
        out = os.path.join("/output", name[:-3] + ".out")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(answers) + "\n")
    else:
        nums = [int(x) for x in sys.stdin.read().split()]
        answers = [str(solve(nums[i:i + 16]))
                   for i in range(0, len(nums), 16)]
        sys.stdout.write("\n".join(answers) + "\n")


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    main()
