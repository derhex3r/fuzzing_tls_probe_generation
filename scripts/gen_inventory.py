"""Compute every derived number needed for the paper rework in one pass, so
nothing gets hand-typed. Writes results/inventory.txt (grep-friendly) and
results/table_brand_resolution.tex (the currently-missing per-brand table).

Covers: overall K, singleton count/%, mean cluster size, largest clusters,
version-weighted same-brand-cluster size ("one-in-eight" style stat), the
single-most-discriminative-probe cluster count, per-brand resolution table,
tls_prober-only K (for the multiplier + per-brand tlsprint comparison), the
overlap/ambiguous-cluster set, and the pool-dependent Table 3 / setup-section
stats (observation count, TLS-version split, per-strategy/brand instability).
"""
import io, os, sqlite3, contextlib, numpy as np
from collections import Counter, defaultdict
from paths import JOINED, TLS_PROBER, NEZHALIKE_RUNS, UNGUIDEDEXP_RUNS
from analysis_tools.edt_instruments import EDThandler

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
NEW = ["0/t", "0/r", "0/d", "writeerror", "error:timeout", "error:ECONNRESET"]
bmap = {"openssl": "OpenSSL", "nss": "NSS", "mbedtls": "MbedTLS",
        "matrixssl": "MatrixSSL", "gnutls": "GnuTLS", "botan": "Botan"}
bord = ["OpenSSL", "NSS", "MbedTLS", "MatrixSSL", "GnuTLS", "Botan"]

out = []
def log(s):
    print(s)
    out.append(s)

def authentic_clusters(db):
    with contextlib.redirect_stdout(io.StringIO()):
        h = EDThandler(db)
        return [sorted(c) for c in h.get_clusters_list()]

# ---- main partition (joined pool) ----
con = sqlite3.connect(JOINED)
srv = con.execute("SELECT srv_family, srv_version FROM servers").fetchall()
brands = [b for b, v in srv]; vers = [v for b, v in srv]
con.close()

clusters = authentic_clusters(JOINED)
K = len(clusters)
log(f"K = {K}")

sizes = [len(c) for c in clusters]
singletons = sum(1 for s in sizes if s == 1)
log(f"singletons = {singletons}  ({100*singletons/323:.1f}% of 323)")
log(f"mean cluster size = {323/K:.2f}")
top2 = sorted(sizes, reverse=True)[:2]
log(f"two largest clusters = {top2}")

# version-weighted same-brand-cluster-size stat ("one-in-N")
weighted = sum(s*s for s in sizes) / 323
log(f"version-weighted mean cluster size (one-in-{weighted:.1f}) = {weighted:.2f}")

# overlap / ambiguous servers
memb = Counter(i for c in clusters for i in c)
overlap = sorted(k for k, v in memb.items() if v > 1)
log(f"overlap servers (belong to >1 cluster): {overlap}")
for i in overlap:
    log(f"  server {i}: {brands[i]} {vers[i]}")
overlap_clusters = [c for c in clusters if any(i in overlap for i in c)]
for c in overlap_clusters:
    log(f"  cluster (size {len(c)}): {[(brands[i], vers[i]) for i in c]}")

# ---- per-brand table ----
brand_clusters = defaultdict(list)
for c in clusters:
    brand_clusters[bmap[brands[c[0]]]].append(c)

log("\n--- per-brand resolution table ---")
log(f"{'Brand':10s} {'N':>4s} {'Cl.':>4s} {'Sing.':>6s} {'Exact%':>7s} {'Max':>4s} {'Mean':>5s}")
rows_tex = []
nver_by_brand = Counter(bmap[b] for b in brands)
for b in bord:
    cl = brand_clusters[b]
    n = nver_by_brand[b]
    ncl = len(cl)
    sing = sum(1 for c in cl if len(c) == 1)
    exact_pct = 100*sing/n
    mx = max(len(c) for c in cl)
    mean = n/ncl
    log(f"{b:10s} {n:>4d} {ncl:>4d} {sing:>6d} {exact_pct:>6.1f}% {mx:>4d} {mean:>5.2f}")
    rows_tex.append(f"    {b:10s}& {n:>3d} & {ncl:>3d} & {sing:>3d} & {exact_pct:>4.1f}\\% & {mx:>3d} & {mean:.2f} \\\\")
log(f"{'All':10s} {323:>4d} {K:>4d} {singletons:>6d} {100*singletons/323:>6.1f}% {max(sizes):>4d} {323/K:>5.2f}")
rows_tex.append(f"    \\textbf{{All}} & \\textbf{{323}} & \\textbf{{{K}}} & \\textbf{{{singletons}}} & \\textbf{{{100*singletons/323:.1f}\\%}} & \\textbf{{{max(sizes)}}} & \\textbf{{{323/K:.2f}}} \\\\"
)
with open(os.path.join(RES, "table_brand_resolution_rows.tex"), "w") as f:
    f.write("\n".join(rows_tex) + "\n")
log("wrote table_brand_resolution_rows.tex")

# ---- single most-discriminative probe ----
con = sqlite3.connect(JOINED); cur = con.cursor()
responses = list(cur.execute("SELECT * from responses"))
rmap = [x[1] for x in cur.execute("SELECT * from resp_map")]
con.close()
tob = np.array([any(p in rt for p in NEW) for rt in rmap])
seen = set(); rows = []
for r in responses:
    if r[1:] not in seen:
        seen.add(r[1:]); rows.append(list(r[1:]))
arr = np.array(rows); um = tob[arr]
cons = np.full((K, arr.shape[0]), -2, dtype=np.int64)
for ci, c in enumerate(clusters):
    sub = arr[:, c]; su = um[:, c]
    for rr in range(arr.shape[0]):
        vals = set(int(sub[rr, k]) for k in range(len(c)) if not su[rr, k])
        cons[ci, rr] = next(iter(vals)) if len(vals) == 1 else -2
best_single = max(len({cons[ci, r] for ci in range(K)}) for r in range(arr.shape[0]))
log(f"\nsingle most-discriminative probe splits into {best_single} distinct signatures")

# ---- tls_prober-only K (for the multiplier + comparison) ----
cl_tp = authentic_clusters(TLS_PROBER)
Kt = len(cl_tp)
log(f"\ntls_prober-only K = {Kt}  ->  multiplier = {K/Kt:.2f}x")

con = sqlite3.connect(TLS_PROBER); cur = con.cursor()
tp_responses = list(cur.execute("SELECT * from responses"))
tp_rmap = [x[1] for x in cur.execute("SELECT * from resp_map")]
con.close()
tp_tob = np.array([any(p in rt for p in NEW) for rt in tp_rmap])
tp_seen = set(); tp_rows = []
for r in tp_responses:
    if r[1:] not in tp_seen:
        tp_seen.add(r[1:]); tp_rows.append(list(r[1:]))
tp_arr = np.array(tp_rows); tp_um = tp_tob[tp_arr]
tp_cons = np.full((Kt, tp_arr.shape[0]), -2, dtype=np.int64)
for ci, c in enumerate(cl_tp):
    sub = tp_arr[:, c]; su = tp_um[:, c]
    for rr in range(tp_arr.shape[0]):
        vals = set(int(sub[rr, k]) for k in range(len(c)) if not su[rr, k])
        tp_cons[ci, rr] = next(iter(vals)) if len(vals) == 1 else -2
def tp_ndistinct(sel):
    if not sel: return 1
    sub = tp_cons[:, sel]; return len({tuple(sub[i]) for i in range(Kt)})
tp_cand = [r for r in range(tp_arr.shape[0]) if len(set(tp_cons[:, r].tolist()) - {-2}) > 1]
contributing = 0
chosen = []; cur_n = 1
cand2 = list(tp_cand)
while cur_n < Kt and cand2:
    best = None; bv = cur_n
    for r in cand2:
        v = tp_ndistinct(chosen + [r])
        if v > bv: bv = v; best = r
    if best is None: break
    chosen.append(best); cand2.remove(best); cur_n = bv
log(f"tls_prober probes that contribute a distinct cluster: {len(chosen)}")
log("(NB: 'our 32 OpenSSL / our 17 MbedTLS' in the tlsprint comparison are OUR")
log(" joined-pool per-brand Cl. counts above, not a tls_prober-only computation --")
log(" tlsprint's own 8/4 are external citations from Janssen2021, not recomputed here.)")

with open(os.path.join(RES, "inventory.txt"), "w") as f:
    f.write("\n".join(out) + "\n")
print("\nwrote", os.path.join(RES, "inventory.txt"))
