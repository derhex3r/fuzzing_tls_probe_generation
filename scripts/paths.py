"""Database paths for the TLS fingerprinting reproduction package (relative to this repo).

Complete experimental set: 5 NezhaLike (str_1) seeds + 3 UnguidedExp (str_3) seeds +
the tls_prober baseline = 9 databases, each with the same 323 TLS server implementations.
The 5 NezhaLike and 3 UnguidedExp seeds are independent fuzzing runs (50,000 probes each)
used for the per-strategy variability bands and the reproducibility study.

JOINED is the canonical candidate pool: all 8 seeds pooled and deduplicated by probe
byte-content (380,070 distinct probes out of 400,000 raw generated) - this is what every
headline number in the paper (155 clusters, 35-probe minimal set) is computed from.
"""
import os
DBDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "databases")
def _p(f): return os.path.join(DBDIR, f)

TLS_PROBER     = _p("tls_prober_baseline.sqlite3")            # 295 tls_prober probes
NEZHALIKE_RUNS = [_p(f"nezhalike_str1_v{v}.sqlite3") for v in (1,2,3,4,5)]  # str_1, 5 seeds, pure (50000)
UNGUIDEDEXP_RUNS = [_p("unguidedexp_str3_run1.sqlite3"),      # str_3, 3 seeds, pure (50000)
                    _p("unguidedexp_str3_run2.sqlite3"),
                    _p("unguidedexp_str3_run3.sqlite3")]
JOINED    = _p("joined_str1_str3.sqlite3")                    # canonical pool: all 5 NezhaLike + 3 UnguidedExp seeds joined, tls_prober-free (380,070 distinct probes); this is what the paper's headline numbers are computed from
STR3_RUNS = UNGUIDEDEXP_RUNS                                  # reproducibility across the 3 str_3 seeds
