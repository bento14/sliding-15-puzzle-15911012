# Sliding 15-Puzzle Blitz: Fastest Solver

![Python](https://img.shields.io/badge/python-3.13-stdlib-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Entry](https://img.shields.io/badge/make.fun-sliding--15--puzzle-orange)

[![make.fun · u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/bento14/sliding-15-puzzle-15911012/rank.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/bento14/sliding-15-puzzle-15911012/reward.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)

Entry for the make.fun bounty
[Sliding 15-Puzzle Blitz: Fastest Solver](https://make.fun/competitions/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012).

`main.py` reads the boards in `/input/<id>.in` (1–14 boards, each 4 lines
of 4 integers, 0 = blank) and writes the exact minimum number of
single-tile slides for each board, one per line, to `/output/<id>.out`.

## Method

IDA* (iterative-deepening A*) guided by the maximum of two additive
disjoint pattern-database partitions:

- A: {1,2,5,6,9} {3,4,7,8,12} {10,11,13,14,15}
- G: {1,2,3,6,7} {4,8,11,12,15} {5,9,10,13,14}

Each table in `tables.txt` stores, for every abstract state (positions of
the group's five tiles plus the blank), the exact minimum number of moves
of that group's tiles needed to bring them home — sliding a non-group
tile costs 0, sliding a group tile costs 1 — encoded as
`(pdb − manhattan) / 2` in permutation-rank order, lzma-compressed and
base64-encoded. Summed over a partition the bound never overestimates
(every real slide is charged to exactly one group), so the maximum of the
two partition sums is admissible and IDA* proves each answer optimal: it
stops only at a bound no shorter solution can beat. A transposition table
keeps proven lower bounds on remaining depth from failed iterations.

On the public practice files (10–13 boards each, answers 31–60) this
solves every board exactly; see `CANDIDATES.md` for the analysis,
concept comparison and local timings.
