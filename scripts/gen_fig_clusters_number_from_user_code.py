"""Generates fig_clusters_number_v2.png.

Fast path (default): reuses cached per-database cluster-count results from
results/cache/, so re-running to tweak fonts/colors/labels takes seconds.

To force a full recompute (e.g. after changing databases or the clustering
algorithm itself), pass --recompute:
    python3 scripts/gen_fig_clusters_number_from_user_code.py --recompute
or recompute just one group's databases:
    python3 scripts/gen_fig_clusters_number_from_user_code.py --recompute nezhalike_str1_v
"""
import argparse, json, os, sys
sys.path.insert(0, "scripts")
from analysis_tools.edt_instruments import EDThandler
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

CACHE_DIR = "results/cache"

parser = argparse.ArgumentParser()
parser.add_argument("--recompute", nargs="?", const="ALL", default=None,
                     help="Recompute databases instead of using the cache. "
                          "With no value, recomputes everything; with a "
                          "db-name-substring value, recomputes only that group.")
args = parser.parse_args()

plt.rcParams.update({
    "font.size": 24,
    "axes.labelsize": 30,
    "axes.titlesize": 30,
    "xtick.labelsize": 24,
    "ytick.labelsize": 24,
    "legend.fontsize": 20,
    "lines.linewidth": 4,
    "lines.markersize": 14,
    "figure.dpi": 110,
})

ax = plt.figure(figsize=(20, 13)).gca()
ax.yaxis.set_major_locator(MaxNLocator(integer=True))


def plot_db_group(db_const_part_name, label, marker="o"):
    """Same shape as plot_db_list (match dbs by substring, mean + min/max
    shading across matches), but always uses EDThandler.full_db_optimise_
    true_greedy instead of full_db_optimise, and always applies a running
    maximum so the plotted curve is "best clusters achieved so far" -- see
    the full_db_optimise_true_greedy docstring and the commit history of
    this file for why (fixed-order full_db_optimise wastes many probes on
    redundant near-ties, worst on the pooled databases; the mean-of-seeds
    aggregation can otherwise dip when seeds converge at different
    lengths, which isn't a real result).

    The expensive part (full_db_optimise_true_greedy per matched database)
    is cached to disk; only --recompute forces it to re-run.
    """
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, f"{db_const_part_name.replace('/', '_')}_true_greedy.json")

    force = args.recompute == "ALL" or args.recompute == db_const_part_name
    if not force and os.path.exists(cache_path):
        with open(cache_path) as f:
            exper_list = json.load(f)
        print(f"[cache] {label}: loaded {len(exper_list)} db result(s) from {cache_path}")
    else:
        all_databases = os.listdir("./databases")
        matched = [f"./databases/{f}" for f in all_databases if db_const_part_name in f]
        for f in matched:
            print(f)

        exper_list = []
        for db_path in matched:
            handler = EDThandler(db_path)
            clust_dict = handler.full_db_optimise_true_greedy()
            exper_list.append(list(clust_dict.values()))
            print("max_clust_numb", max(clust_dict.values()))

        with open(cache_path, "w") as f:
            json.dump(exper_list, f)
        print(f"[cache] {label}: saved to {cache_path}")

    # Show only the best- and worst-final-cluster-count seeds (in the same
    # color per group), instead of every seed or a mean + shaded band --
    # gives the real spread without the clutter of every curve when a group
    # has several seeds. Only the first plotted curve in a group gets a
    # legend label. A single-database group (joined, tls_prober) has only
    # one curve to begin with, so best == worst and nothing changes for it.
    curves = [np.maximum.accumulate(c) for c in exper_list]
    if len(curves) > 2:
        by_final = sorted(range(len(curves)), key=lambda i: curves[i][-1])
        keep = [by_final[0], by_final[-1]]  # worst, best
        print(f"  {label}: keeping best (seed {keep[1]}, final={curves[keep[1]][-1]}) "
              f"and worst (seed {keep[0]}, final={curves[keep[0]][-1]}) of {len(curves)} seeds")
        curves = [curves[i] for i in keep]

    color = None
    for i, curve in enumerate(curves):
        line, = plt.plot(range(len(curve)), curve, linestyle="dotted", marker=marker,
                          color=color, label=label if i == 0 else None)
        if color is None:
            color = line.get_color()


plot_db_group("nezhalike_str1_v", "EDT NezhaLike probes", marker="o")
plot_db_group("unguidedexp_str3_run", "EDT UnguidedExponential probes", marker="s")
plot_db_group("joined_str1_str3.sqlite3", "joined EDT NezhaLike and UnguidedExponential probes", marker="^")
plot_db_group("tls_prober_baseline.sqlite3", "Only tls_prober probes", marker="D")

plt.ylabel('Number of clusters')
plt.xlabel('Number of probe messages')

plt.grid(True, color='0.7', linestyle='-', which='both', axis='both')
plt.legend(loc="lower right", bbox_to_anchor=(0.97, 0.06))
plt.tight_layout()
plt.savefig("results/figures/fig_clusters_number_v2.png", bbox_inches="tight")
print("saved figure")
