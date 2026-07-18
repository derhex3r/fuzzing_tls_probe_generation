# TLS fingerprinting — reproduction package

This repository reproduces every headline number, table, and figure in
*"Using Fuzzing for Automated Probe Message Generation in Remote Black-Box TLS
Fingerprinting"* directly from the raw probe-response databases.

## The result in one paragraph

323 TLS server implementations across six brands (Botan, GnuTLS, MatrixSSL, MbedTLS,
NSS, OpenSSL) were probed with fuzzer-generated `ClientHello` messages from two
evolutionary strategies (NezhaLike, guided; UnguidedExponential, unguided). Pooling
all 8 independent seeds and deduplicating gives **380,070 distinct candidate probes**.
Clustering implementations by their stable response signature to each probe yields
**155 behavioral clusters** — about 3.5x the 44 clusters of the hand-crafted
`tls_prober` probe set (295 probes) — and a **minimal distinguishing set of 35 probes**
reproduces the full 155-cluster partition. All of this is recomputed directly from the
response databases in this repository, not asserted.

## Requirements

```
pip install -r requirements.txt
```

Needs `python3`, `numpy`, `matplotlib`, `pandas`, `joblib`, `tqdm`, `anytree`
(`sqlite3` is stdlib).

The databases and figures are stored with **Git LFS**. Install it before cloning
(`git lfs install`), or run `git lfs pull` after cloning to fetch the real files —
without git-lfs, `databases/*.sqlite3` will be small text pointers, not real databases.

## Layout

```
databases/            response databases (see DATABASE_MANIFEST.md)
  tls_prober_baseline.sqlite3          the 295 hand-crafted tls_prober probes
  nezhalike_str1_v1..v5.sqlite3        5 independent NezhaLike (guided) seeds, 50,000 probes each
  unguidedexp_str3_run1..3.sqlite3     3 independent UnguidedExponential seeds, 50,000 probes each
  joined_str1_str3.sqlite3             canonical pool: all 8 seeds joined + deduplicated
                                        (380,070 distinct probes) - every headline number
                                        in the paper is computed from this database.
                                        NOT shipped (328 MB, too large for GitHub); rebuild
                                        it from the 8 seeds with `python3 join_databases.py`

scripts/               run everything from inside this directory
  paths.py                       resolves every database path used below
  analysis_tools/                vendored, unmodified clustering code
    edt_instruments.py             EDThandler: the authentic clustering algorithm
                                    (get_clusters_list) and the greedy minimal-set solver
    edt_sqlite.py                  low-level database read helpers
  gen_tables.py                  THE canonical generator: 155 clusters, 35-probe minimal
                                  set, Table 6 (full cluster listing), Tables 8-10
                                  (cluster separation certificate), Table 11 (legend)
  gen_table3_stats.py             Table 3 (unstable-response rate by strategy/brand) and
                                   the TLS-version-negotiation split
  gen_inventory.py                Table 4 (per-brand exact-version resolution) and
                                   supporting per-brand statistics
  gen_variance_fig.py             Figure 2: clusters vs. generated probes, per strategy,
                                   with seed-to-seed variability bands
  gen_fig_clusters_number_from_user_code.py   Figure 3: best-achievable clusters vs.
                                   probes selected, compared against tls_prober
  gen_barchart_fig.py             Figure 4: per-brand cluster composition bar chart
  reproducibility_check.py        cross-run reproducibility of each response category
                                   (the 1.78M-observation reproducibility study)
  join_databases.py               rebuilds the canonical joined_str1_str3.sqlite3 pool
                                   from the 8 seeds. RUN THIS FIRST: the 328 MB pool is
                                   too large for GitHub and is not shipped in the repo
  probe_mutation_analysis/        Table 2 (structural mutation categories) and the
                                   violation-count-vs-discriminative-power correlation
  verification/                   independent spot-checks that re-derive sampled table
                                   rows directly from the database, without reusing
                                   gen_tables.py's own output - see below

results/                expected output (tables, figures, cache) - regenerate by
                         running the scripts above; kept here as a reference to diff
                         your own run against
```

## How to run

All commands are run from inside `scripts/`:

```bash
cd scripts

# 0. Rebuild the canonical pool joined_str1_str3.sqlite3 (380,070 probes). It is NOT
#    shipped - 328 MB is too large for GitHub - so build it from the 8 committed seeds.
#    Deterministic (dedup by stimulus bytes, first occurrence wins); ~1-2 minutes.
python3 join_databases.py
#   -> wrote ../databases/joined_str1_str3.sqlite3: 380070 probes, ... 323 servers

# 1. THE canonical run: 155 clusters, 35-probe minimal set, Tables 6/8-11.
python3 gen_tables.py
#   -> minimal probes: 35  distinct clusters: 155
#   writes ../results/{table6,table8,legend}.tex, gen_tables_chosen_probes_hex.txt

# 2. Table 3: unstable-response rate by strategy and brand.
python3 gen_table3_stats.py
#   writes ../results/table3_inventory.txt

# 3. Table 4: per-brand exact-version resolution.
python3 gen_inventory.py
#   writes ../results/inventory.txt, table_brand_resolution_rows.tex

# 4. Cross-run response reproducibility (the 1.78M-observation study).
python3 reproducibility_check.py
#   -> CLOSE 99.97%, STABLE 99.06%, TIMEOUT 98.95%, REFUSED 11.54%, RESET 0.00%

# 5. Figures (each caches its expensive step in ../results/cache/ so repeated runs
#    for font/color tweaks take seconds; pass --recompute to force a fresh run).
python3 gen_variance_fig.py                    # Figure 2
python3 gen_fig_clusters_number_from_user_code.py   # Figure 3
python3 gen_barchart_fig.py                    # Figure 4
```

`gen_tables.py` is the slowest step (several minutes: it clusters all 380,070 probes
in the joined pool against 323 implementations, then greedily selects the minimal
distinguishing set). Everything else completes in well under a minute, or seconds
with the figure caches warm.

## Rebuilding the joined database (`scripts/join_databases.py`)

`databases/joined_str1_str3.sqlite3` — the canonical 380,070-probe pool that every
headline number is computed from — is **not shipped** (328 MB is too large for GitHub).
Rebuild it from the eight committed seed databases before running `gen_tables.py`:

```bash
cd scripts
python3 join_databases.py
#   nezhalike_str1_v1.sqlite3: 50000 stimuli -> running total 49999 unique
#   ... (5 NezhaLike seeds, then 3 UnguidedExponential seeds) ...
#   unguidedexp_str3_run3.sqlite3: 50000 stimuli -> running total 380070 unique
#   wrote ../databases/joined_str1_str3.sqlite3: 380070 probes, 5478 distinct responses, 323 servers
```

The join keeps the 323 server implementations, concatenates every seed's probes, and
**deduplicates by raw stimulus bytes (first occurrence wins)**. It is fully
deterministic and reproduces the original pool content-for-content, so the
155-cluster / 35-probe result is identical whether you use a shipped or a rebuilt pool.

To join any other set of EDT response databases into one, pass an explicit output path
followed by the inputs:

```bash
python3 join_databases.py OUT.sqlite3 IN1.sqlite3 IN2.sqlite3 ...
```

(`scripts/gen_barchart_version_axis.py` reuses this same `join()` to build the two
per-strategy pools `joined_str1` and `joined_str3` on demand — nothing else
reimplements the join logic.)

## Independent verification (`scripts/verification/`)

Two scripts re-derive sampled results **directly from the raw response database**,
deliberately not by re-reading `gen_tables.py`'s own output, as an independent check
that the shipped tables are correct:

```bash
python3 verification/spotcheck_table6.py   # recomputes 10 sampled Table 6 rows
python3 verification/spotcheck_table8.py   # recomputes 5 sampled Table 8 clusters and
                                            # cross-checks a real member's raw response
                                            # against the table's consensus symbol
```

## Method (as implemented in the scripts)

- **Unstable responses** (excluded from clustering): timeouts, TCP resets, and write
  errors. A graceful TCP close (`FIN` / socket EOF) is treated as **stable** — it
  reproduces on 99.97% of repeated observations, more deterministic than a
  `ServerHello` or `Alert` (99.06%), while a reset reproduces on 0% and a refusal on
  11.5% (see `reproducibility_check.py`).
- **Clustering** — `EDThandler.get_clusters_list`, the authentic algorithm: two
  implementations share a cluster iff they return identical normalized stable
  responses on every probe where both are stable (unstable responses never force a
  split; an implementation with an unresolved probe stays provisionally compatible
  with any cluster). This can return an *overlapping* cluster cover rather than a
  strict partition when compatibility is genuinely ambiguous — this happens for four
  MatrixSSL point releases in the reference set, and is reported explicitly rather
  than resolved arbitrarily.
- **Minimal distinguishing set** — the smallest set of probes making every pair of
  cluster signatures pairwise distinct (a set-cover / test-cover problem), solved by
  an adaptive greedy: at each step, re-evaluate every remaining candidate against the
  current partition and keep whichever gives the largest immediate cluster-count
  increase. Reproducible, unlike a tie-break-dependent fixed-order greedy.
- **Reproducibility** — the same probe (matched by stimulus byte content) is compared
  across the 3 independent UnguidedExponential runs, per server, at both the
  response-category and full-string level.

## Expected results

Canonical run (`gen_tables.py` on `joined_str1_str3.sqlite3`):

| | clusters | minimal probes |
|---|---|---|
| `tls_prober` (295 hand-crafted probes) | 44 | 15 |
| our fuzzing probes (380,070-probe pool) | **155** | **35** |

Per-brand exact-version resolution (`gen_inventory.py`, Table 4): 94.4% for NSS,
35.6% for OpenSSL, 33.3% for MatrixSSL, 25.9% for Botan, 21.7% for GnuTLS, 4.4% for
MbedTLS — 35.9% overall (116 of 155 clusters are exact-version singletons).

See `results/inventory.txt` and `results/table3_inventory.txt` for the full
per-brand breakdown after running the scripts yourself.


Use tree_view.bin to represent hex TLS messsage values in clear form

``` bash
Example:
./tree_view.bin 0x16030b00053a00f87025cedd5000001403bf0000                                        
--{0:MainType}**                                  MainType                                
  |--{0:TLSRecord}                                TLSRecord:handshake                     
  |  |--[0:type]                                  Type:handshake                          | 16                      | handshake (22)
  |  |--[1:version]                               ProtocolVersion:unknown                 | 03 0B                   | unknown (779)
  |  |--[2:length]                                IntegerField                            | 00 05                   | 5
  |   --<UF>{3:hsMsg}                             HandshakeMessage                        
  |     |--[0:type]                               HandshakeType:unknown                   | 3A                      | unknown (58)
  |     |--[1:length]                             IntegerField                            | 00 F8 70                | 63600
  |      >>[2:unknown]                            OpaqueField                             | 25                      | 
  |--{1:TLSRecord}                                TLSRecord:unknown                       
  |  |--[0:type]                                  Type:unknown                            | CE                      | unknown (206)
  |  |--[1:version]                               ProtocolVersion:unknown                 | DD 50                   | unknown (56656)
  |  |--[2:length]                                IntegerField                            | 00 00                   | 0
  |   --[3:unknown]                               OpaqueField                             |                         | 
   --{2:TLSRecord}                                TLSRecord:change_cipher_spec            
     |--[0:type]                                  Type:change_cipher_spec                 | 14                      | change_cipher_spec (20)
     |--[1:version]                               ProtocolVersion:unknown                 | 03 BF                   | unknown (959)
     |--[2:length]                                IntegerField                            | 00 00                   | 0
      --[3:unknown]                               OpaqueField      
```