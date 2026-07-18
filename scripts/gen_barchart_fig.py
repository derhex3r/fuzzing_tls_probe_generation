"""Per-brand cluster composition bar chart across databases.

Faithful reproduction of the notebook's `show_clusters_bar_chart_multi_db` cell using
the real `analysis_tools.edt_instruments` code (close=stable classification). Each
horizontal bar shows, per brand, how one probe set partitions that brand's versions
into behavioral clusters (bar segments = clusters; the count at the bar end = number
of clusters for that brand).

Databases compared:
  * only tls_prober probes                 (tls_prober_baseline)
  * EDT NezhaLike probes                    (one str_1 seed)
  * EDT UnguidedExponential probes          (one str_3 seed)
  * joined NezhaLike + UnguidedExponential  (union of all 5 str_1 + 3 str_3 seeds)

Output: ../results/figures/fig_clusters_bar_chart.png

Fast path (default): reuses cached per-database cluster listings from
../results/cache/, so re-running to tweak fonts/colors/labels takes
seconds instead of re-clustering all four databases. Pass --recompute to
force a full recompute, or --recompute <db-basename> to recompute just
one database.
"""
import argparse, json, os, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from analysis_tools.edt_instruments import EDThandler, show_clusters_bar_chart_multi_db
from paths import DBDIR

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "figures")
os.makedirs(OUT, exist_ok=True)
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "cache")
os.makedirs(CACHE_DIR, exist_ok=True)
CACHE_PATH = os.path.join(CACHE_DIR, "barchart_servers_names_clust_list.json")

parser = argparse.ArgumentParser()
parser.add_argument("--recompute", nargs="?", const="ALL", default=None,
                     help="Recompute instead of using the cache. With no "
                          "value, recomputes every database; with a "
                          "db-basename value, recomputes only that one.")
args = parser.parse_args()

# show_clusters_bar_chart_multi_db calls EDThandler(db).get_servers_names_
# clust_list() internally, which is the expensive step (get_clusters_list
# under the hood). Cache it here at the script level, without touching
# get_servers_names_clust_list's real implementation in edt_instruments.py.
_bar_cache = {}
if os.path.exists(CACHE_PATH):
    with open(CACHE_PATH) as f:
        _bar_cache = json.load(f)

_orig_get_servers_names_clust_list = EDThandler.get_servers_names_clust_list

def _cached_get_servers_names_clust_list(self, resp_numb=None, count_to=False):
    key = os.path.basename(self.db_file_path)
    force = args.recompute == "ALL" or args.recompute == key
    if not force and key in _bar_cache:
        print(f"[cache] {key}: loaded from {CACHE_PATH}")
        return _bar_cache[key]
    result = _orig_get_servers_names_clust_list(self, resp_numb=resp_numb, count_to=count_to)
    _bar_cache[key] = result
    with open(CACHE_PATH, "w") as f:
        json.dump(_bar_cache, f)
    print(f"[cache] {key}: saved to {CACHE_PATH}")
    return result

EDThandler.get_servers_names_clust_list = _cached_get_servers_names_clust_list

plt.rcParams.update({"font.size": 26, "axes.labelsize": 28, "ytick.labelsize": 26,
    "legend.fontsize": 26, "figure.dpi": 110})

dbs_list = [
    os.path.join(DBDIR, "tls_prober_baseline.sqlite3"),
    os.path.join(DBDIR, "nezhalike_str1_v1.sqlite3"),
    os.path.join(DBDIR, "unguidedexp_str3_run2.sqlite3"),
    os.path.join(DBDIR, "joined_str1_str3.sqlite3"),
]
labels_list = [
    "only tls_prober probes",
    "EDT NezhaLike probes",
    "EDT UnguidedExponential probes",
    "joined EDT NezhaLike and UnguidedExponential probes",
]

show_clusters_bar_chart_multi_db(list(dbs_list), labels_list=list(labels_list))
fig = plt.gcf()
fig.set_size_inches(20, 15)
fig.tight_layout()
path = os.path.join(OUT, "fig_clusters_bar_chart.png")
fig.savefig(path, bbox_inches="tight")
print("saved", path)
path2 = os.path.join(OUT, "fig_clusters_barchart.png")
fig.savefig(path2, bbox_inches="tight")
print("saved", path2)
