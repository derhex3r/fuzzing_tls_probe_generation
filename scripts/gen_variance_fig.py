"""Clusters vs number of probe messages, with per-strategy variability bands.

Faithful reproduction of the notebook's `plot_db_list` cell using the real
`analysis_tools.edt_instruments` code (close=stable classification): for each strategy
the clusters-vs-probes curve is computed on every seed database and the min/max spread
is shaded as a band around the mean.

  * NezhaLike (str_1)          -> band over the 5 seeds
  * UnguidedExponential (str_3)-> band over the 3 seeds
  * only tls_prober probes     -> single curve
  * joined NezhaLike+UnguidedExp (union of all 8 seeds) -> single curve

Output: ../results/figures/fig_clusters_curve_variance.png

Fast path (default): reuses cached per-database clusters-vs-probes curves
from ../results/cache/, so re-running to tweak fonts/colors/labels takes
seconds instead of recomputing compute_resp_clust_dict for all 8+2
databases. Pass --recompute to force a full recompute, or
--recompute <db-basename> to recompute just one database.
"""
import argparse, json, os, io, contextlib, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import joblib
from tqdm import tqdm

parser = argparse.ArgumentParser()
parser.add_argument("--recompute", nargs="?", const="ALL", default=None,
                     help="Recompute instead of using the cache. With no "
                          "value, recomputes every database; with a "
                          "db-basename value, recomputes only that one.")
args = parser.parse_args()

# Monkey-patch joblib.Parallel to show progress via tqdm
_orig_parallel = joblib.Parallel
current_db_name = ""

class tqdm_Parallel(_orig_parallel):
    def __init__(self, *args, **kwargs):
        self._pbar = None
        super().__init__(*args, **kwargs)

    def __call__(self, iterable):
        iterable_list = list(iterable)
        desc = f"  ├ {current_db_name}" if current_db_name else "  ├ Running tasks"
        self._pbar = tqdm(total=len(iterable_list), desc=desc, leave=False)
        try:
            return super().__call__(iterable_list)
        finally:
            if self._pbar:
                self._pbar.close()

    def print_progress(self):
        if self._pbar:
            self._pbar.n = self.n_completed_tasks
            self._pbar.refresh()
        else:
            super().print_progress()

joblib.Parallel = tqdm_Parallel

from analysis_tools.edt_instruments import EDThandler
from paths import NEZHALIKE_RUNS, UNGUIDEDEXP_RUNS, TLS_PROBER, DBDIR

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "figures")
os.makedirs(OUT, exist_ok=True)
UNION = os.path.join(DBDIR, "joined_str1_str3.sqlite3")
ITER = 30   # geomspaced x-points per database (notebook default)

plt.rcParams.update({"font.size": 24, "axes.labelsize": 30, "axes.titlesize": 30,
    "xtick.labelsize": 24, "ytick.labelsize": 24, "legend.fontsize": 20,
    "lines.linewidth": 4, "lines.markersize": 14, "figure.dpi": 110})

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

def curve(db):
    """clusters-vs-probes dict for one database (real code, stdout muted),
    cached to disk keyed by database basename + ITER."""
    global current_db_name
    current_db_name = os.path.basename(db)
    cache_path = os.path.join(CACHE_DIR, f"variance_{current_db_name}_iter{ITER}.json")

    force = args.recompute == "ALL" or args.recompute == current_db_name
    if not force and os.path.exists(cache_path):
        print(f"[cache] {current_db_name}: loaded from {cache_path}")
        with open(cache_path) as f:
            return {int(k): v for k, v in json.load(f).items()}

    with contextlib.redirect_stdout(io.StringIO()):
        d = EDThandler(db).compute_resp_clust_dict(iter_numb=ITER)
    d = {int(k): v for k, v in d.items()}
    with open(cache_path, "w") as f:
        json.dump(d, f)
    print(f"[cache] {current_db_name}: saved to {cache_path}")
    return d

def band(dbs, label):
    """mean line + min/max band across seed databases sharing the same x-grid."""
    dicts = []
    for db in tqdm(dbs, desc=label):
        dicts.append(curve(db))
    xs = list(dicts[0].keys())
    vals = np.array([[d[x] for x in xs] for d in dicts])
    return np.array(xs), np.rint(vals.mean(0)), vals.min(0), vals.max(0)

fig = plt.figure(figsize=(20, 13))
ax = fig.gca()
ax.yaxis.set_major_locator(MaxNLocator(integer=True))

for dbs, label, color, marker in [
        (NEZHALIKE_RUNS,   "EDT NezhaLike probes",          "#1f77b4", "o"),
        (UNGUIDEDEXP_RUNS, "EDT UnguidedExponential probes", "#ff7f0e", "s"),
        # ([UNION],          "joined NezhaLike + UnguidedExp", "#2ca02c", "^"),
        # ([TLS_PROBER],     "only tls_prober probes",         "#d62728", "D"),
        ]:
    x, mean, lo, hi = band(dbs, label)
    ax.semilogx(x, mean, linestyle="dotted", marker=marker, color=color, label=f"{label} ({int(mean[-1])})")
    if len(dbs) > 1:
        ax.fill_between(x, lo, hi, color=color, alpha=0.2)

ax.set_xlabel("Number of probe messages")
ax.set_ylabel("Number of clusters")
ax.grid(True, color="0.7", linestyle="-", which="both", axis="both")
ax.legend(loc="upper left")
fig.tight_layout()
path = os.path.join(OUT, "fig_clusters_curve_variance.png")
fig.savefig(path)
print("saved", path)

