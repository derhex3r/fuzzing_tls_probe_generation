"""THE canonical generator: recomputes every headline number and table in the paper
from the raw response database, using the authentic clustering algorithm
(EDThandler.get_clusters_list, vendored unmodified in analysis_tools/edt_instruments.py).

Run from inside scripts/:  python3 gen_tables.py
Takes several minutes (clusters all 380,070 probes in the joined pool against 323
implementations, then greedily selects the minimal distinguishing probe set).

Writes to ../results/:
  table6.tex                    full 155-cluster listing (paper Table 6)
  table8.tex                    cluster separation certificate, 3 portrait parts
                                 (paper Tables 8-10)
  legend.tex                    full-text response legend for table8.tex's symbols
                                 (paper Table 11)
  gen_tables_chosen_probes_hex.txt   the 35 minimal-set probes, as hex stimulus bytes

Prints: minimal probe count, distinct cluster count (155), symbol count, and any
implementations with ambiguous (overlapping) cluster membership.
"""
import io, os, sqlite3, contextlib, numpy as np, itertools, re
from collections import defaultdict, Counter
from functools import cmp_to_key
from paths import JOINED as JDB
from analysis_tools.edt_instruments import EDThandler
RES=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
os.makedirs(RES, exist_ok=True)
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
# Clusters: authentic algorithm (EDThandler.get_clusters_list), NOT a union-find port.
# Compatibility between two implementations is not transitive in general (A compatible
# with B, B compatible with C, but A and C directly disagree on a mutually-stable probe);
# a naive union-find over pairwise compatibility can silently over-merge such triples.
# get_clusters_list avoids this and can return an overlapping cover (a server can belong
# to more than one cluster when its compatibility with different neighbors is genuinely
# ambiguous) rather than forcing a strict partition.
with contextlib.redirect_stdout(io.StringIO()):
    _h = EDThandler(JDB)
    clusters = [sorted(c) for c in _h.get_clusters_list()]
_memb = Counter(i for c in clusters for i in c)
_overlap = sorted(k for k,v in _memb.items() if v > 1)
if _overlap:
    print(f"NOTE: {len(_overlap)} server(s) belong to more than one cluster "
          f"(ambiguous/non-transitive compatibility): server ids {_overlap}")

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
def ckey(c):
    b=brands[c[0]]; vs=sorted((vers[i] for i in c), key=cmp_to_key(vcmp))
    return (brand_order.index(b), cmp_to_key(vcmp)(vs[0],"0"))
clusters=sorted(clusters, key=lambda c:(brand_order.index(brands[c[0]]),))
# within brand, sort by first version
def sortkey(c):
    vs=sorted((vers[i] for i in c),key=cmp_to_key(vcmp))
    return (brand_order.index(brands[c[0]]), cmp_to_key(vcmp).__self__ if False else 0)
clusters=sorted(clusters,key=lambda c:(brand_order.index(brands[c[0]]), sorted((vers[i] for i in c),key=cmp_to_key(vcmp))[0]))

def vrange(c):
    vs=sorted((vers[i] for i in c),key=cmp_to_key(vcmp))
    return vs[0] if len(vs)==1 else f"{vs[0]} - {vs[-1]}"

K=len(clusters)
# ---- Table 6 (clustering_results): ID|Brand|N|Range in 4 double-columns ----
recs=[(i+1,brands[c[0]],len(c),vrange(c)) for i,c in enumerate(clusters)]
half=(len(recs)+1)//2
L6=[r"\begin{longtable}{|c|l|c|l|c|l|c|l|}",
    r"  \caption{Clustering results under the close-as-stable classification ("+str(K)+" clusters).}",
    r"  \label{tab:clustering_results} \\ \hline",
    r"  \textbf{ID} & \textbf{Brand} & \textbf{N} & \textbf{Version Range} & \textbf{ID} & \textbf{Brand} & \textbf{N} & \textbf{Version Range} \\ \hline"]
for k in range(half):
    l=recs[k]; r=recs[k+half] if k+half<len(recs) else ("","","","")
    def esc(x): return str(x).replace("_","\\_")
    L6.append(f"  {l[0]} & {esc(l[1])} & {l[2]} & {esc(l[3])} & {r[0]} & {esc(r[1])} & {r[2]} & {esc(r[3])} \\\\ \\hline")
L6.append(r"\end{longtable}")
open(os.path.join(RES,"table6.tex"),"w").write("\n".join(L6))

# ---- minimal distinguishing set (distinct-signature greedy) over cluster consensus ----
cons=np.full((K,arr.shape[0]),-2,dtype=np.int64)
for ci,c in enumerate(clusters):
    for rr in range(arr.shape[0]):
        vals=set(int(arr[rr,s]) for s in c if not um[rr,s])
        cons[ci,rr]= next(iter(vals)) if len(vals)==1 else -2
def ndistinct(sel):
    if not sel: return 1
    sub=cons[:,sel]; return len({tuple(sub[i]) for i in range(K)})
cand=[r for r in range(arr.shape[0]) if len(set(cons[:,r].tolist())-{-2})>1]
chosen=[];cur=1
while cur<K and cand:
    best=None;bv=cur
    for r in cand:
        v=ndistinct(chosen+[r])
        if v>bv: bv=v;best=r
    if best is None: break
    chosen.append(best);cand.remove(best);cur=bv
for r in chosen[::-1]:
    t=[x for x in chosen if x!=r]
    if ndistinct(t)==ndistinct(chosen): chosen=t
print("minimal probes:",len(chosen),"distinct clusters:",ndistinct(chosen))
_stim_hex = {sid: b.hex() for sid, b in sqlite3.connect(JDB).execute("SELECT stim_id, stimulus FROM stimuli")}
_chosen_hex = sorted(_stim_hex[rowstim[r]] for r in chosen)
with open(os.path.join(RES, "gen_tables_chosen_probes_hex.txt"), "w") as _f:
    _f.write("\n".join(_chosen_hex) + "\n")
print("wrote gen_tables_chosen_probes_hex.txt with", len(_chosen_hex), "hex probes")

# ---- Table 8 (certificate) : K rows x len(chosen) probe cols ----
# Split into portrait sub-tables (PROBES_PER_PAGE columns each) instead of one
# tiny-font landscape table -- 35 columns in one landscape longtable was
# unreadable. Each sub-table spans the full page width in portrait via
# \onecolumn/\twocolumn (cas-dc is double-column; longtable itself has no
# native two-column-spanning variant).
import string
palette=list(string.ascii_uppercase)+[c+d for c in string.ascii_uppercase for d in string.digits]
sym={}
def code(v):
    if v==-2: return "\xb7"
    if v not in sym: sym[v]=palette[len(sym)]
    return sym[v]
Kp=len(chosen)
rowsig=[[code(cons[ci,r]) for r in chosen] for ci in range(K)]
assert len({tuple(x) for x in rowsig})==K, "rows not distinct!"

PROBES_PER_PAGE = 12
probe_groups = [list(range(i, min(i+PROBES_PER_PAGE, Kp))) for i in range(0, Kp, PROBES_PER_PAGE)]

L8 = [r"\onecolumn", r"\footnotesize"]
for gi, grp in enumerate(probe_groups):
    colspec = "|r|l|r|" + "c"*len(grp) + "|"
    label = "tab:cluster_signatures" if gi == 0 else f"tab:cluster_signatures_{gi+1}"
    cap = (r"Cluster separation certificate: response signature of each of "+str(K)+
           r" clusters over probes $p_{"+str(grp[0]+1)+r"}$--$p_{"+str(grp[-1]+1)+r"}$ "
           r"(part "+str(gi+1)+"/"+str(len(probe_groups))+r" of "+str(Kp)+
           r" distinguishing probes; see Table~\ref{tab:cluster_signatures} for part 1)"
           if gi > 0 else
           r"Cluster separation certificate: response signature of each of "+str(K)+
           r" clusters over the "+str(Kp)+r" distinguishing probes, split across "+
           str(len(probe_groups))+r" tables of up to "+str(PROBES_PER_PAGE)+
           r" probes each for readability (this is part 1/"+str(len(probe_groups))+")")
    cap += r". All rows are pairwise distinct across the full "+str(Kp)+r"-probe set. Symbols: Table~\ref{tab:cert_legend}; ``$\cdot$'' = only unstable responses."
    L8 += [r"\begin{longtable}{"+colspec+"}",
           r"\caption{"+cap+r"}\\",
           r"\label{"+label+r"}\\"]
    hdr = "\\textbf{Cl} & \\textbf{Brand / versions} & \\textbf{N} & "+" & ".join(f"$p_{{{i+1}}}$" for i in grp)+r" \\ \hline"
    L8 += [hdr, r"\endfirsthead", hdr, r"\endhead"]
    for i,c in enumerate(clusters):
        vr=vrange(c).replace("_","\\_")
        L8.append(f"{i+1} & {brands[c[0]]} {vr} & {len(c)} & "+" & ".join(rowsig[i][j] for j in grp)+r" \\ \hline")
    L8 += [r"\end{longtable}", ""]
L8 += [r"\normalsize", r"\twocolumn"]

# legend: FULL, unabbreviated response text (previous version collapsed many
# distinct responses into identical-looking abbreviated labels, e.g. several
# different symbols all rendering as "SH(303)+3msg+Al:ProtocolVersion").
# Long strings wrap within the cell (p{} column) rather than being truncated.
def latex_escape(s):
    repl = {"\\": r"\textbackslash{}", "_": r"\_", "&": r"\&", "#": r"\#",
            "%": r"\%", "$": r"\$", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
            "^": r"\textasciicircum{}"}
    escaped = "".join(repl.get(ch, ch) for ch in s)
    # These are long unbroken \texttt strings with no spaces, so TeX has no
    # legal break point and just overflows the p{} column instead of
    # wrapping. Insert a zero-width breakable space after each "|", the
    # natural per-message boundary in these response signatures.
    return escaped.replace("|", r"|\hspace{0pt}")

Lg = [r"\begin{landscape}", r"\footnotesize",
      r"\begin{longtable}{|l|p{22cm}|}",
      r"\caption{Full, unabbreviated response text for each symbol used in Table~\ref{tab:cluster_signatures}.}\\",
      r"\label{tab:cert_legend}\\",
      r"\textbf{Symbol} & \textbf{Response} \\ \hline",
      r"\endfirsthead",
      r"\textbf{Symbol} & \textbf{Response} \\ \hline",
      r"\endhead"]
items = sorted(sym.items(), key=lambda kv: (len(kv[1]), kv[1]))
for v, c in items:
    Lg.append(f"\\texttt{{{c}}} & \\texttt{{{latex_escape(rmap[v])}}} \\\\ \\hline")
Lg += [r"\end{longtable}", r"\normalsize", r"\end{landscape}"]

open(os.path.join(RES,"table8.tex"),"w").write("\n".join(L8))
open(os.path.join(RES,"legend.tex"),"w").write("\n".join(Lg))
print("wrote table6.tex, table8.tex ("+str(len(probe_groups))+" parts), legend.tex ; clusters=",K,"probes=",Kp,"symbols=",len(sym))
