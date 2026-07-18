"""Recompute Table 3 (unstable-response rates) + the setup-section TLS-version
split (80.8%/19.1%) + the brand_profile response-category table, over the
canonical 8 seed databases (5 NezhaLike + 3 UnguidedExp) -- NOT the deduplicated
JOINED pool, which loses per-strategy origin. Each seed carries its own 50,000
probes x 323 servers = 16,150,000 observations; 8 seeds = 129,200,000 total
(the paper's stale "161.5 million" figure came from a 10-seed-era computation).
"""
import sqlite3, re, time
from collections import Counter, defaultdict
from tqdm import tqdm
from paths import NEZHALIKE_RUNS, UNGUIDEDEXP_RUNS

NEW = ["0/t", "0/r", "0/d", "writeerror", "error:timeout", "error:ECONNRESET"]
bmap = {"openssl": "OpenSSL", "nss": "NSS", "mbedtls": "MbedTLS",
        "matrixssl": "MatrixSSL", "gnutls": "GnuTLS", "botan": "Botan"}

def classify_unstable(s):
    # "Unstable" per the paper's own definition is timeouts + TCP resets only;
    # connection refusals are tracked but reported as a separate transient class
    # (matches the old headline: 16.7% unstable, 0.38% refused, reported apart).
    if "error:ECONNRESET" in s: return "RESET"
    if "error:timeout" in s or s.startswith(("0/t","0/r","0/d")): return "TIMEOUT"
    return None

def classify_refused(s):
    return "writeerror" in s

def load_seed(db):
    con = sqlite3.connect(db); cur = con.cursor()
    srv = con.execute("SELECT srv_family FROM servers ORDER BY srv_id").fetchall()
    brands = [b for (b,) in srv]
    rmap = {rid: s for rid, s in cur.execute("SELECT resp_id, resp_rmax FROM resp_map")}
    responses = list(cur.execute("SELECT * from responses"))
    con.close()
    return brands, rmap, responses

total_obs = 0
unstable_counts = Counter()
per_strategy_unstable = defaultdict(lambda: [0, 0])   # strategy -> [unstable, total]
per_brand_unstable = defaultdict(lambda: [0, 0])       # brand -> [unstable, total]
per_strategy_brand_unstable = defaultdict(lambda: [0, 0])
sh_version = Counter()   # TLS record version among ServerHello observations
category_by_brand = defaultdict(Counter)  # brand -> {ServerHello, Alert:X, close, timeout, ...} counts
strategy_response_cat = defaultdict(Counter)  # strategy -> ServerHello/Alert/close/timeout counts

def categorize(s):
    if "ServerHello" in s: return "ServerHello"
    m = re.search(r"alert:(\w+):fatal", s)
    if m: return f"Alert:{m.group(1)}"
    if "closed connection" in s or "Unexpected EOF" in s: return "close"
    if "error:timeout" in s or s.startswith(("0/t","0/r","0/d")): return "timeout"
    if "writeerror" in s: return "refused"
    return "other"

t0 = time.time()
for strategy, runs in [("NezhaLike", NEZHALIKE_RUNS), ("UnguidedExponential", UNGUIDEDEXP_RUNS)]:
    for db in runs:
        brands, rmap, responses = load_seed(db)
        for row in tqdm(responses, desc=f"{strategy}:{db.split('/')[-1]}"):
            for col in range(len(brands)):
                rid = row[1 + col]
                if rid is None: continue
                v = rmap[rid]
                total_obs += 1
                b = bmap[brands[col]]
                cat = classify_unstable(v)
                per_strategy_unstable[strategy][1] += 1
                per_brand_unstable[b][1] += 1
                per_strategy_brand_unstable[(strategy, b)][1] += 1
                strategy_response_cat[strategy][categorize(v)] += 1
                category_by_brand[b][categorize(v)] += 1
                if cat:
                    unstable_counts[cat] += 1
                    per_strategy_unstable[strategy][0] += 1
                    per_brand_unstable[b][0] += 1
                    per_strategy_brand_unstable[(strategy, b)][0] += 1
                elif classify_refused(v):
                    unstable_counts["REFUSED"] += 1
                if "ServerHello" in v:
                    m = re.match(r"\*?\((\d+)\)", v)
                    if m:
                        sh_version[m.group(1)] += 1

print(f"scan done in {time.time()-t0:.0f}s")

out = []
def log(s):
    print(s); out.append(s)

log(f"total observations = {total_obs}  ({total_obs/1e6:.1f} million)")
n_unstable = sum(unstable_counts.values())
log(f"overall unstable = {n_unstable} ({100*n_unstable/total_obs:.1f}%)")
for cat, c in unstable_counts.most_common():
    log(f"  {cat}: {c} ({100*c/total_obs:.3f}%)")

log("\nper-strategy unstable rate:")
for strat, (u, t) in per_strategy_unstable.items():
    log(f"  {strat}: {100*u/t:.1f}%")

log("\nper-brand unstable rate:")
for b, (u, t) in sorted(per_brand_unstable.items()):
    log(f"  {b}: {100*u/t:.1f}%")

log("\nper-(strategy,brand) unstable rate (for tab:unstable cells):")
for strat in ["NezhaLike", "UnguidedExponential"]:
    for b in ["OpenSSL","NSS","MbedTLS","MatrixSSL","GnuTLS","Botan"]:
        u, t = per_strategy_brand_unstable[(strat, b)]
        log(f"  {strat} / {b}: {100*u/t:.1f}%")

log("\nper-strategy response category shares (ServerHello / Alert / close / timeout):")
for strat, cats in strategy_response_cat.items():
    tot = sum(cats.values())
    sh = cats.get("ServerHello", 0)
    alert_tot = sum(v for k, v in cats.items() if k.startswith("Alert:"))
    close = cats.get("close", 0)
    to = cats.get("timeout", 0)
    log(f"  {strat}: ServerHello={100*sh/tot:.1f}% Alert={100*alert_tot/tot:.1f}% close={100*close/tot:.1f}% timeout={100*to/tot:.1f}%")

log("\nTLS record-version split among ServerHello observations:")
sh_tot = sum(sh_version.values())
vername = {"301": "TLS1.0", "302": "TLS1.1", "303": "TLS1.2", "300": "SSL3.0"}
for v, c in sh_version.most_common():
    log(f"  {vername.get(v, v)}: {100*c/sh_tot:.1f}%")

log("\nper-brand response category distribution (for brand_profile table):")
for b in ["OpenSSL","NSS","MbedTLS","MatrixSSL","GnuTLS","Botan"]:
    cats = category_by_brand[b]
    tot = sum(cats.values())
    log(f"  {b} (n={tot}):")
    for cat, c in cats.most_common(None):
        log(f"    {cat}: {100*c/tot:.1f}%")

with open("../results/table3_inventory.txt", "w") as f:
    f.write("\n".join(out) + "\n")
print("\nwrote ../results/table3_inventory.txt")
