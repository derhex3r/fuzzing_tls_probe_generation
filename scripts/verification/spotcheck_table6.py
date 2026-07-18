"""Independent spot-check of 10 sampled rows in the paper's Table 6 (full cluster
listing), recomputing brand/N/version-range directly from the authentic clustering
algorithm rather than re-reading gen_tables.py's own output. Run from anywhere:

    python3 scripts/verification/spotcheck_table6.py
"""
import io, os, sys, sqlite3, contextlib, numpy as np
from functools import cmp_to_key
import re

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from paths import JOINED as JDB
from analysis_tools.edt_instruments import EDThandler

con=sqlite3.connect(JDB);cur=con.cursor()
srv=list(cur.execute("SELECT srv_family,srv_version FROM servers"))
con.close()
brands=[b for b,v in srv]; vers=[v for b,v in srv]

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

# print rows for the sample IDs (1-indexed as in Table 6)
sample_ids=[1,20,43,78,106,121,126,127,140,155]
for rid in sample_ids:
    c = clusters[rid-1]
    vs = sorted((vers[i] for i in c), key=cmp_to_key(vcmp))
    fam = set(brands[i] for i in c)
    print(f"Row {rid}: brand(s)={fam} N={len(c)} versions={vs}")
