"""Usage: python summarize_live.py CHECKPOINT_ZIP OUTPUT_CSV"""
import csv
import json
import sys
import zipfile
from pathlib import Path
from collections import defaultdict

def summarize(checkpoint, out):
    groups=defaultdict(list)
    with zipfile.ZipFile(checkpoint) as z:
        for n in z.namelist():
            if not n.startswith("experiment-v1/") or not n.endswith(".json") or n.endswith(".error.json"):
                continue
            row=json.loads(z.read(n))
            groups[row["mode"]].append(row)
    keys = [{(r["dataset"],r["tid"]) for r in rows} for rows in groups.values()]
    if len(groups)!=4 or any(k!=keys[0] or len(k)!=40 for k in keys):
        raise ValueError("Expected four matched modes on 40 tasks")
    fields="model_requests tool_requests input_tokens seconds quota_wait_seconds history_index_seconds lookup_seconds content_seconds content_hits".split()
    with out.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["mode","tasks","passed"]+fields)
        w.writeheader()
        for mode, rows in sorted(groups.items()):
            w.writerow(dict(mode=mode,tasks=len(rows),passed=sum(r["verified_pass"] for r in rows),
                            **{k:sum(r.get(k,0) for r in rows) for k in fields}))
if __name__=="__main__":
    summarize(sys.argv[1],Path(sys.argv[2]))
