# Lc0 classic search experiments

Each collision/pNN-* branch changes one experiment against ee70687. P02
contains its own weighted version of P01. P09 contains its own copy of
P08 with frontier bounds. Do not stack the branches. The lab branch
contains tools only. The build script pins all 11 source revisions.

## Ubuntu 24.04 and NVIDIA L4

From the original clone with the fork as origin, using a fresh path for
the tools worktree, run the following commands.

```bash
cd ~/lc0
git fetch origin 'refs/heads/collision/*:refs/remotes/origin/collision/*'
git worktree add --detach ../lc0-lab origin/collision/lab
LAB=../lc0-lab/scripts/collision_lab
python3 "$LAB/build.py" --check --mode both
python3 "$LAB/test_wave.py"
python3 "$LAB/build.py" --mode both
python3 "$LAB/smoke.py"
```

On a later login, set LAB again. Reuse the existing tools worktree.
The first build needs Meson, Ninja, CUDA, and the same dependencies and
network access as the original release build. To try a subset append
IDs, e.g. `--mode both 0 1 3`. The builder compiles one temporary
baseline clone incrementally, replacing only the three classic-search
files from pinned Git objects. No edits to the caller's checkout are
included. Even if the user has modified search.cc it stays untouched.
Executables in collision-bins/ use the patch ID, build mode and source
SHA as their identity. The built-in version can display the common base.
Rebuilding the same ID and mode replaces that output binary.

The smoke check uses nets/t1-256.pb.gz by default. It exercises every
available pinned binary with two threads and batch 96. It checks for
a UCI move, a restricted choice, and a forced reply. It is not a strength
test. A second stress run can use --threads 8 --batch 1024 --timeout 180.
The timeout is for each process across its three positions. Logs go
under collision-bins/smoke-*/. Keep clean runs separate from probes.

## Experiments

| ID | Mechanism |
| --- | --- |
| 00 | Unchanged base |
| 01 | Failed reservations count locally in the exploration denominator |
| 02 | UCI CollisionVisitWeight from 0 to 32, default 4. 0 and 1 serve as stock and P01 controls |
| 03 | Exclude busy leaves after root filters, admit one start per fresh edge, retain a fallback for forced paths |
| 04 | Blend local utility toward -1 on failed starts with weight visits/(visits+4) |
| 05 | Shorten the remaining budget after two collision-only waves with NN work ready |
| 06 | Extend the OOO cap once for a partial batch, by at most half the original cap |
| 07 | Scale the local exploration prior by (1+completed)/(1+started) |
| 08 | Discrete water filling for waves of 32 or more, with frozen PUCT and greedy residual allocation |
| 09 | Same solver with estimated frontier capacity. Use stock selection when the estimated capacity is insufficient |
| 10 | Compute available policy mass on demand down three levels, visiting up to 32 descendant edges per candidate |

The two solvers share a self-test against greedy marginal selection on
synthetic inputs. That test does not exercise tree updates or thread safety.
P08 and P09 cap extrapolated collision multiplicity for planned waves.
P09 capacity and P10 availability are estimates. Terminals, twofold draws
and highly skewed policies need dedicated game testing.

## Probe data

One stderr COLSTAT line per search-worker iteration, with 17 integers in order.

1. Root visits when gathering started
2. Target minibatch
3. Backend inputs before prefetch
4. Backend inputs including prefetch
5. Charged collision events
6. Charged collision visits including upsizing
7. Initial visit budget (before P05 tightening)
8. Exit code (1 budget, 2 cache only, 3 idling, 0 other)
9. Selection waves
10. Gathering wall ns
11. Blocking backend wall ns including queue waits
12. Out-of-order completions
13. Raw collision records before reversal
14. Raw multivisits before reversal and upsizing
15. Reverted collision records
16. Reverted multivisits
17. Effective OOO limit, including P06 extension

Raw records are grouped collisions, not failed calls to TryStartScoreUpdate.
Do not infer charged visits by subtraction since Lc0 can upsize them.
Use column 17 instead of the fixed factor 2.4. Compare matched root-visit
windows. Times across concurrent workers overlap. Clean binaries alone
should be used to judge speed and play paired games.
