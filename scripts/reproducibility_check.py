import sqlite3, glob, os
from collections import defaultdict
from paths import STR3_RUNS
str3=STR3_RUNS
print("str_3 joined DBs (Dir 2, same family as clustering):")
for d in str3: print("  ",os.path.basename(d)[:70])
assert len(str3)==3

def term(s):
    if "Unexpected EOF" in s or "server closed connection" in s: return "CLOSE"
    if "error:timeout" in s: return "TIMEOUT"
    if "ECONNRESET" in s: return "RESET"
    if "ECONNREFUSED" in s: return "REFUSED"
    return "STABLE"

# shared stimuli across all 3
perrun=[]
for db in str3:
    con=sqlite3.connect(db)
    h2id={b.hex():sid for sid,b in con.execute("SELECT stim_id,stimulus FROM stimuli")}
    con.close(); perrun.append((db,h2id))
shared=set.intersection(*[set(h2) for _,h2 in perrun])
print(f"\nshared stimuli across all 3: {len(shared):,}")

run_resp=defaultdict(lambda:[None]*3)      # hex -> per-run per-server FULL string
for ri,(db,h2id) in enumerate(perrun):
    id2hex={sid:h for h,sid in h2id.items()}; sset=set(h2id[h] for h in shared)
    con=sqlite3.connect(db);cur=con.cursor()
    rm={rid:s for rid,s in cur.execute("SELECT resp_id,resp_rmax FROM resp_map")}
    for row in cur.execute("SELECT * FROM responses"):
        if row[0] in sset: run_resp[id2hex[row[0]]][ri]=tuple(rm[v] for v in row[1:])
    con.close()

cat_agree=defaultdict(lambda:[0,0]); strict=[0,0]
full_close=[0,0]
for h,runs in run_resp.items():
    if any(r is None for r in runs): continue
    for srv in range(323):
        vals=[runs[ri][srv] for ri in range(3)]
        cats=[term(v) for v in vals]
        strict[1]+=1; strict[0]+= 1 if len(set(cats))==1 else 0
        for c in set(cats):
            cat_agree[c][1]+=1; cat_agree[c][0]+= 1 if all(x==c for x in cats) else 0
        if any(term(v)=="CLOSE" for v in vals):
            full_close[1]+=1; full_close[0]+= 1 if len(set(vals))==1 else 0
print(f"\nobservations compared (shared probe x server, all 3 runs): {strict[1]:,}")
print(f"strict terminal-category agreement: {100*strict[0]/strict[1]:.2f}%\n")
print(f"{'category':10s}{'reproduce':>12s}{'n':>12s}")
for c in ["STABLE","CLOSE","TIMEOUT","RESET","REFUSED"]:
    a,t=cat_agree[c]
    if t: print(f"{c:10s}{100*a/t:>11.2f}%{t:>12,}")
print(f"\nfull-STRING reproducibility of close-containing responses: {100*full_close[0]/full_close[1]:.2f}%  (n={full_close[1]:,})")
