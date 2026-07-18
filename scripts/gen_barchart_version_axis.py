"""Per-brand cluster composition bar chart on a SHARED version-ordered x-axis.

Unlike gen_barchart_fig.py (which lays each row out by its own cluster order, so
rows are not vertically comparable), this variant fixes one version ordering per
brand -- versions sorted by version number -- and uses it for all four rows. A
white boundary is drawn between two adjacent versions iff they are *separated*
(share no cluster) in that database's clustering.

Because the x-axis is shared, the refinement property is now visible: every
boundary in the NezhaLike (green) or UnguidedExponential (red) row also appears
in the joined (cyan) row. The script asserts this numerically before plotting.

Tradeoff: a non-contiguous cluster (same cluster, non-adjacent versions) shows as
more than one block on a version axis -- that is inherent to a version axis and is
the price of the cross-row alignment. Versions that are behaviorally compatible
with more than one cluster (the overlapping-cover case, e.g. four MatrixSSL point
releases in the joined set) are drawn in a darker shade.

Reuses ../results/cache/barchart_servers_names_clust_list.json (written by
gen_barchart_fig.py); run that first, or pass --recompute here to rebuild it.

Output: ../results/figures/fig_clusters_bar_chart_version_axis.png
"""
import argparse, io, json, os, re, contextlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

# match the font scale of the paper's other figures (gen_variance_fig.py etc.)
plt.rcParams.update({"font.size": 24, "ytick.labelsize": 26, "legend.fontsize": 20,
                     "figure.dpi": 110})

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "results", "cache", "barchart_servers_names_clust_list.json")
OUT = os.path.join(HERE, "..", "results", "figures", "fig_clusters_bar_chart_version_axis.png")

# db basename -> (legend label, RGB colour)   (top-to-bottom within each brand group)
ROWS = [
    ("tls_prober_baseline.sqlite3",   "only tls_prober probes",                          (255, 0, 255)),
    ("joined_str1.sqlite3",           "EDT NezhaLike probes (all 5 seeds)",              (20, 230, 20)),
    ("joined_str3.sqlite3",           "EDT UnguidedExponential probes (all 3 seeds)",    (255, 0, 0)),
    ("joined_str1_str3.sqlite3",      "joined EDT NezhaLike and UnguidedExponential probes", (80, 226, 240)),
]
BRAND_ORDER = ["openssl", "nss", "mbedtls", "matrixssl", "gnutls", "botan"]


def brand_of(name):
    return name.split("_b_")[1].split("_c_")[0]


def version_of(name):
    return name.rsplit(":", 1)[-1] if ":" in name else name.split("_t_")[-1]


def vkey(v):
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in re.findall(r"\d+|\D+", v))


def ensure_clusters(recompute=False):
    """Return the cluster listing for every row, building whatever is missing.

    The two per-strategy pools (joined_str1 = all 5 NezhaLike seeds, joined_str3 =
    all 3 UnguidedExp seeds) are derived artifacts: if absent they are rebuilt from
    the seed databases with join_databases.join(), so a fresh clone needs only the
    committed seed/joined/tls_prober databases. Each row's clustering is computed
    with the authentic overlap-preserving routine and cached to disk.
    """
    import io, contextlib
    from paths import DBDIR, NEZHALIKE_RUNS, UNGUIDEDEXP_RUNS
    from analysis_tools.edt_instruments import EDThandler
    from join_databases import join

    pool_sources = {
        "joined_str1.sqlite3": list(NEZHALIKE_RUNS),
        "joined_str3.sqlite3": list(UNGUIDEDEXP_RUNS),
    }
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    changed = False
    for bn, _, _ in ROWS:
        db_path = os.path.join(DBDIR, bn)
        if not os.path.exists(db_path) and bn in pool_sources:
            print(f"[build] {bn} not found - pooling {len(pool_sources[bn])} seed databases ...", flush=True)
            join(pool_sources[bn], db_path)
        if not os.path.exists(db_path):
            raise SystemExit(f"required database missing and not buildable: {db_path}")
        if recompute or bn not in cache:
            print(f"[cluster] {bn} ...", flush=True)
            with contextlib.redirect_stdout(io.StringIO()):
                cache[bn] = EDThandler(db_path).get_servers_names_clust_list()
            changed = True
    if changed:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        json.dump(cache, open(CACHE, "w"))
    return cache


def brand_membership(clusters, brand):
    """version -> set(cluster indices of `brand` that contain it); plus ordered versions."""
    membership, versions = {}, set()
    for ci, clust in enumerate(clusters):
        for name in clust:
            if brand_of(name) != brand:
                continue
            v = version_of(name)
            versions.add(v)
            membership.setdefault(v, set()).add(ci)
    return membership, sorted(versions, key=vkey)


def boundaries(membership, ordered):
    """set of boundary indices k (between ordered[k-1] and ordered[k]) where the two
    versions are separated (their cluster memberships are disjoint)."""
    b = set()
    for k in range(1, len(ordered)):
        if membership[ordered[k - 1]].isdisjoint(membership[ordered[k]]):
            b.add(k)
    return b


def n_clusters(clusters, brand):
    return sum(1 for c in clusters if any(brand_of(n) == brand for n in c))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recompute", action="store_true",
                    help="re-cluster every row from its database instead of using the cache")
    args = ap.parse_args()

    cache = ensure_clusters(recompute=args.recompute)
    row_clusters = {bn: cache[bn] for bn, _, _ in ROWS}

    fig, ax = plt.subplots(figsize=(20, 13))
    n_rows = len(ROWS)
    group_gap = 0.4
    ok = True

    for bi, brand in enumerate(BRAND_ORDER):
        # shared version ordering for this brand (from the joined db, the complete set)
        _, ordered = brand_membership(row_clusters["joined_str1_str3.sqlite3"], brand)
        N = len(ordered)
        row_bounds = {}
        for ri, (bn, _, rgb) in enumerate(ROWS):
            membership, _ = brand_membership(row_clusters[bn], brand)
            # a version absent from this db's clustering (shouldn't happen) -> own singleton
            for v in ordered:
                membership.setdefault(v, {("_missing_", v)})
            bounds = boundaries(membership, ordered)
            row_bounds[bn] = bounds
            # y = base + ri, then invert_yaxis() puts ri=0 (tls_prober, magenta) on
            # top and ri=3 (joined, cyan) at the bottom - matching the legend order.
            y = bi * (n_rows + group_gap) + ri
            colour = tuple(c / 255 for c in rgb)
            dark = tuple(c * 0.45 for c in colour)
            # draw contiguous blocks split at boundaries and at ambiguity changes
            start = 0
            def amb(idx):
                return len(membership[ordered[idx]]) > 1
            for k in range(1, N + 1):
                cut = (k == N) or (k in bounds) or (amb(k) != amb(k - 1))
                if cut:
                    width = (k - start) / N
                    ax.barh(y, width, left=start / N,
                            color=(dark if amb(start) else colour),
                            edgecolor="white", linewidth=2)
                    start = k
            ax.text(1.008, y, f"{n_clusters(row_clusters[bn], brand)}", va="center", fontsize=22)

        # refinement assertion: the two strategy rows' boundaries must be a subset of
        # the joined row's boundaries. Because the joined pool is exactly the union of
        # the two strategy pools, joined boundaries should now EQUAL their union.
        jb = row_bounds["joined_str1_str3.sqlite3"]
        gb = row_bounds["joined_str1.sqlite3"]
        rb = row_bounds["joined_str3.sqlite3"]
        for label, sb in (("NezhaLike-pool", gb), ("UnguidedExp-pool", rb)):
            missing = sb - jb
            if missing:
                ok = False
                print(f"  [WARN] {brand}: {len(missing)} {label} boundaries NOT in joined "
                      f"(refinement broken at version indices {sorted(missing)})")
        extra = jb - (gb | rb)
        if extra:
            ok = False
            print(f"  [WARN] {brand}: {len(extra)} joined boundaries in NEITHER strategy pool "
                  f"(should be 0 now: {sorted(extra)})")

    ax.set_yticks([bi * (n_rows + group_gap) + (n_rows - 1) / 2 for bi in range(len(BRAND_ORDER))])
    ax.set_yticklabels([
        f"{b} ({len(brand_membership(row_clusters['joined_str1_str3.sqlite3'], b)[1])})"
        for b in BRAND_ORDER])
    ax.invert_yaxis()  # openssl on top
    ax.get_xaxis().set_visible(False)
    ax.set_xlim([-0.01, 1.06])
    legend = [mpatches.Patch(color=tuple(c / 255 for c in rgb), label=lbl) for _, lbl, rgb in ROWS]
    ax.legend(handles=legend, loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=1)
    plt.tight_layout()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    plt.savefig(OUT, dpi=150, bbox_inches="tight")
    print(f"wrote {OUT}")
    print("refinement check (seed boundaries subset of joined): " + ("PASS" if ok else "FAIL"))


if __name__ == "__main__":
    main()
