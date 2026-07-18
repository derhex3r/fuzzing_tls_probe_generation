"""Join several response databases into one, deduplicating by stimulus bytes.

The five NezhaLike (str_1) seeds and three UnguidedExp (str_3) seeds each carry the
same 323 server implementations but a different set of fuzzed probes (plus a small
shared overlap, e.g. the tls_prober probes). Joining them gives the combined
two-strategy probe set used for the "joined NezhaLike and UnguidedExponential"
series in the cluster figures.

The join:
  * keeps the 323 servers (verified identical order across sources by srv_tag),
  * concatenates stimuli, deduplicating on the raw stimulus BLOB (first occurrence
    wins, so a probe present in several seeds is counted once),
  * resolves every per-database resp_map id to its string and rebuilds a single
    unified resp_map for the output.

Usage:
  python3 join_databases.py OUT.sqlite3 IN1.sqlite3 IN2.sqlite3 ...
Run with no arguments to build the default union of all 5 str_1 + 3 str_3 seeds
into ../databases/joined_str1_str3.sqlite3 .
"""
import os, sys, sqlite3
from paths import NEZHALIKE_RUNS, UNGUIDEDEXP_RUNS, DBDIR

NSRV = 323
RCOLS = [f"r{i}" for i in range(NSRV)]

def load(db):
    con = sqlite3.connect(db); cur = con.cursor()
    servers = list(cur.execute("SELECT srv_id, target, builder_img, base_img, "
                               "srv_family, srv_version, srv_release_date, supported_tls, srv_tag "
                               "FROM servers ORDER BY srv_id"))
    rmap = {rid: s for rid, s in cur.execute("SELECT resp_id, resp_rmax FROM resp_map")}
    stim = {r[0]: r for r in cur.execute(
        "SELECT stim_id, parent_stim_id, level, n_dropped_duplicates, stimulus FROM stimuli")}
    resp = {r[0]: r[1:] for r in cur.execute("SELECT * FROM responses")}
    con.close()
    return servers, rmap, stim, resp

def join(sources, out_path):
    ref_servers = None
    seen_blobs = {}                 # stimulus bytes -> new stim_id
    out_stim = []                   # (new_stim_id, parent, level, ndropped, blob)
    out_resp = []                   # (new_stim_id, [resp_string x NSRV])
    for db in sources:
        servers, rmap, stim, resp = load(db)
        tags = [s[8] for s in servers]
        if ref_servers is None:
            ref_servers = servers; ref_tags = tags
        elif tags != ref_tags:
            raise SystemExit(f"server set/order differs in {db}")
        for sid, srow in stim.items():
            blob = srow[4]
            if blob in seen_blobs:
                continue
            new_id = len(out_stim)
            seen_blobs[blob] = new_id
            out_stim.append((new_id, srow[1], srow[2], srow[3], blob))
            rids = resp[sid]                                    # NSRV resp ids
            out_resp.append((new_id, [rmap[rid] for rid in rids]))
        print(f"  {os.path.basename(db)}: {len(stim)} stimuli -> running total {len(out_stim)} unique")

    # unified resp_map: string -> new id
    str2id = {}
    for _, strs in out_resp:
        for s in strs:
            if s not in str2id:
                str2id[s] = len(str2id)

    if os.path.exists(out_path):
        os.remove(out_path)
    con = sqlite3.connect(out_path); cur = con.cursor()
    cur.execute("CREATE TABLE resp_map (resp_id INTEGER PRIMARY KEY, resp_rmax TEXT)")
    cur.execute("CREATE TABLE responses (stim_id INTEGER PRIMARY KEY, " +
                ", ".join(f"{c} INT" for c in RCOLS) + ")")
    cur.execute("CREATE TABLE stimuli (stim_id INT NOT NULL, parent_stim_id INT, level INT, "
                "n_dropped_duplicates INT, stimulus BLOB NOT NULL)")
    cur.execute("CREATE TABLE servers (srv_id INT NOT NULL, target TEXT, builder_img TEXT, "
                "base_img TEXT, srv_family TEXT, srv_version TEXT, srv_release_date TEXT, "
                "supported_tls TEXT, srv_tag TEXT NOT NULL)")
    cur.executemany("INSERT INTO resp_map VALUES (?,?)",
                    [(i, s) for s, i in str2id.items()])
    cur.executemany("INSERT INTO servers VALUES (?,?,?,?,?,?,?,?,?)", ref_servers)
    cur.executemany("INSERT INTO stimuli VALUES (?,?,?,?,?)", out_stim)
    ph = ",".join("?" * (NSRV + 1))
    cur.executemany(f"INSERT INTO responses VALUES ({ph})",
                    [(sid, *[str2id[s] for s in strs]) for sid, strs in out_resp])
    con.commit(); con.close()
    print(f"wrote {out_path}: {len(out_stim)} probes, {len(str2id)} distinct responses, {NSRV} servers")

if __name__ == "__main__":
    if len(sys.argv) >= 3:
        join(sys.argv[2:], sys.argv[1])
    else:
        out = os.path.join(DBDIR, "joined_str1_str3.sqlite3")
        print("Building union of 5 str_1 + 3 str_3 seeds ->", out)
        join(list(NEZHALIKE_RUNS) + list(UNGUIDEDEXP_RUNS), out)
