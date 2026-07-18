"""Independent spot-check of 5 sampled clusters in the paper's Table 8 (cluster
separation certificate): recomputes each cluster's response signature and legend
symbol directly from the raw response database, then verifies a real member
implementation's raw response matches the table's consensus symbol/text - rather
than re-reading gen_tables.py's own output. Run from anywhere:

    python3 scripts/verification/spotcheck_table8.py
"""
import io, os, sys, sqlite3, contextlib, numpy as np, re, string
from functools import cmp_to_key

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from paths import JOINED as JDB
from analysis_tools.edt_instruments import EDThandler

NEW=["0/t","0/r","0/d","writeerror","error:timeout","error:ECONNRESET"]
con=sqlite3.connect(JDB);cur=con.cursor()
responses=list(cur.execute("SELECT * from responses"))
rmap=[x[1] for x in cur.execute("SELECT * from resp_map")]
srv=list(cur.execute("SELECT srv_family,srv_version FROM servers"))
con.close()
brands=[b for b,v in srv]; vers=[v for b,v in srv]
tob=np.array([any(p in rt for p in NEW) for rt in rmap])
seen=set();rows=[];rowstim=[]
for r in responses:
    if r[1:] not in seen: seen.add(r[1:]);rows.append(list(r[1:]));rowstim.append(r[0])
arr=np.array(rows); um=tob[arr]; masked=np.where(um,-1,arr)

with contextlib.redirect_stdout(io.StringIO()):
    _h = EDThandler(JDB)
    clusters = [sorted(c) for c in _h.get_clusters_list()]

def vkey(v):
    return [int(x) if x.isdigit() else x for x in re.split(r'[.\-]', v)]
def vcmp(a,b):
    ka,kb=vkey(a),vkey(b)
    for x,y in zip(ka,kb):
        if type(x)!=type(y): x,y=str(x),str(y)
        if x<y: return -1
        if x>y: return 1
    return len(ka)-len(kb)
brand_order=["openssl","nss","mbedtls","matrixssl","gnutls","botan"]
clusters=sorted(clusters,key=lambda c:(brand_order.index(brands[c[0]]), sorted((vers[i] for i in c),key=cmp_to_key(vcmp))[0]))
K=len(clusters)

cons=np.full((K,arr.shape[0]),-2,dtype=np.int64)
for ci,c in enumerate(clusters):
    for rr in range(arr.shape[0]):
        vals=set(int(arr[rr,s]) for s in c if not um[rr,s])
        cons[ci,rr]= next(iter(vals)) if len(vals)==1 else -2

def ndistinct(sel):
    if not sel: return 1
    sub=cons[:,sel]; return len({tuple(sub[i]) for i in range(K)})
cand=[r for r in range(arr.shape[0]) if len(set(cons[:,r].tolist())-{-2})>1]
chosen=[];cur_=1
while cur_<K and cand:
    best=None;bv=cur_
    for r in cand:
        v=ndistinct(chosen+[r])
        if v>bv: bv=v;best=r
    if best is None: break
    chosen.append(best);cand.remove(best);cur_=bv
for r in chosen[::-1]:
    t=[x for x in chosen if x!=r]
    if ndistinct(t)==ndistinct(chosen): chosen=t

palette=list(string.ascii_uppercase)+[c+d for c in string.ascii_uppercase for d in string.digits]
sym={}
def code(v):
    if v==-2: return "\xb7"
    if v not in sym: sym[v]=palette[len(sym)]
    return sym[v]
rowsig=[[code(cons[ci,r]) for r in chosen] for ci in range(K)]

# ---- Spot-check 5 clusters ----
sample_rows = [1, 43, 106, 121, 140]  # 1-indexed table row IDs
probe_cols_to_check = [0, 1, 2]  # p_1, p_2, p_3 among 'chosen'

for rid in sample_rows:
    ci = rid - 1
    c = clusters[ci]
    print(f"\n=== Table 8 row {rid}: brand={brands[c[0]]} N={len(c)} ===")
    member = c[0]  # pick first member srv_id
    print(f"  Sample member: srv_id={member} version={vers[member]}")
    for pc in probe_cols_to_check:
        r = chosen[pc]
        raw = int(arr[r, member])
        is_unstable = bool(um[r, member])
        consensus_val = int(cons[ci, r])
        sym_char = rowsig[ci][pc]
        text_from_member = "UNSTABLE(masked)" if is_unstable else rmap[raw]
        text_from_symbol = rmap[consensus_val] if consensus_val != -2 else "(dot, mixed/unstable)"
        match = (not is_unstable) and (raw == consensus_val)
        print(f"  p_{pc+1}: table symbol='{sym_char}'  consensus_text='{text_from_symbol[:90]}'")
        print(f"        member raw resp_id={raw} unstable={is_unstable} member_text='{text_from_member[:90]}'")
        print(f"        MATCH(member agrees with cluster consensus)={match}")
