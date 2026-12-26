# Candidates and 3x analysis + 3x file review

Slug: u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012
Fee: kit-verified FREE (`makefun fee show` -> HTTP 404 no_entry_fee;
competition.yaml: "Free entry ($0 fee)", $2.01 pool, paid 3).
Skill: eval-frameworks + python-pro (both read fully, methodology only).
Why: exact minimum slides on hidden solvable boards, then speed;
eval-frameworks for the measurable correctness/optimality gate,
python-pro for the fastest Python implementation that passes it.

## Analysis 1 — criteria / judge scoring
- Input file: 1-14 boards, 4 lines of 4 ints each, no separators/count.
  Output: one exact minimum per board, same order, plain decimal.
- Entries read /input/<id>.in and write /output/<id>.out (not stdin);
  Python 3.13, stdlib only, repo <= 1 MiB, 1.92 s wall per test file.
- Every answer must be proven minimal by the program's own exact search;
  unproven/guessed numbers are disqualified. Fastest among entries that
  pass every hidden test wins; boards need at most 60 moves.
- Rules state Manhattan / linear-conflict / walking-distance IDA* and
  runtime-built 4-4-4-3 additive tables all miss the 1.92 s limit;
  precomputed tables kept in the repo are the way inside it.

## Analysis 2 — concepts compared (measured on p1-p5 practice, 57 boards)
Mean heuristic gap (true depth - h) and search cost, local machine:
- Manhattan + linear conflict: gap 10.7. Rejected (rules: too slow).
- No-blank PDB partitions 5-5-5 / 6-6-3 / 7-4-4: gap 10.3-10.7. Rejected.
- Overlapping cost-split PDBs (4x5 tiles): gap 9.5. Rejected.
- Additive PDB with blank, one partition A {1,2,5,6,9}{3,4,7,8,12}
  {10,11,13,14,15}: gap 8.6 (best of 10 groupings tried; rows/cols/
  fringe groupings 8.8-10.0). IDA* p5-longest 1.75M calls / 1.28 s.
- Max of two partitions A and G {1,2,3,6,7}{4,8,11,12,15}
  {5,9,10,13,14}: gap 7.9, calls drop ~3.3x (p1 677k -> 206k).
  Chosen. A transposition table of proven remaining-depth lower bounds
  cuts calls a further ~1.6x (p5 657k -> 409k in the direct-table
  prototype). Move ordering by child h and A* were measured slower.
- Storage: rank-ordered (pdb-manhattan)/2 residual tables, lzma with a
  tuned filter (dict 8 MiB, lc/lp/pb 0) + base64: 635,384 compressed
  bytes for six tables, tables.txt 855,741 bytes. bz2/base85 and
  delta encodings were measured worse on size or startup time.

## Analysis 3 — build weaknesses
- Startup: table decompression + rank-prefix table + scatter caches
  ~0.18 s locally; lazy scatter pays rank computation on first visit to
  each abstract state (~0.7M distinct states on p5).
- Worst public file p5-longest: 1.60 s locally (limit 1.92 s on the
  grader, whose CPU speed vs this machine is unknown). Other practice
  files 0.57-0.97 s, examples 0.18-0.33 s.
- Heuristic gap is still ~8 moves; a 6-tile group would close it but
  its 57.6M-entry table does not fit the 1 MiB repo limit.

## File review 1 — compliance vs criteria/rules
- main.py at repo root, Python stdlib only, reads the sole /input/*.in,
  writes /output/<id>.out, one plain integer per board in order.
  Stdin/stdout fallback only when /input does not exist (brief sample).
- Exact search only: admissible PDB bound, IDA* bound stepping by the
  fixed depth parity, transposition entries are proven lower bounds.
  No guessing, no beam, no bound inflation.
- Repo contents are text only (main.py, tables.txt base64, README,
  LICENSE, this file); total under 1 MiB.

## File review 2 — entry contents
- All 7 public files verified exact in fresh processes:
  ex1-brief 9; ex2-near 0,1,3,6,8,11,13,16,18,21,23,26;
  p1-p5 match reference outputs line for line (incl. the 60-move board).
- Hand-written entrypoint with a genuine second editing pass
  (tile-14 group fix, rank-weight fix, dict-cache experiment reverted
  after measurement, local-variable binding in the inner loop).

## File review 3 — package
- README: badges, bounty link, method, partitions. LICENSE: MIT.
- tables.txt: six lzma/base64 residual tables with codec/size headers,
  decompressed and size-checked at load by construction.
