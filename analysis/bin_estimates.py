"""Compare the submitted signature and band index against exact visible text overlaps."""
import bisect
import csv
import json
import math
from pathlib import Path
import sys
import policy
from offline import shingles

def represent(record):
    text = policy.text_of(record)
    return shingles(text), policy.signature(text)

def main(course, output):
    edges = [0, .05, .20, .50, .80, 1]
    bins = [[0,0.,0.,0] for _ in edges[:-1]]
    for dataset in policy.DATASETS:
        env = course/"assignment2"/"datasets"/dataset/"env"
        history = [represent(json.loads(line)) for line in (env/"history.jsonl").read_text(encoding="utf8").splitlines()]
        for path in sorted((env/"incoming").glob("*.json")):
            words, sig = represent(json.loads(path.read_text(encoding="utf8")))
            for other, ref in history:
                if not sig or not ref:
                    continue
                j = len(words & other)/len(words | other)
                m = len(sig)
                est = sum(a==b for a,b in zip(sig,ref))/m
                candidate = any(sig[k:k+4]==ref[k:k+4] for k in range(0,m,4))
                # Exact expected absolute deviation of Binomial(m,j)/m under independent hashes.
                k = math.floor(m*j)
                expected = (2*j*(1-j)*math.comb(m-1,k)*j**k*(1-j)**(m-1-k)) if 0<j<1 else 0.
                b = bins[min(bisect.bisect_right(edges,j)-1,len(bins)-1)]
                b[0]+=1
                b[1]+=abs(est-j)
                b[2]+=expected
                b[3]+=candidate
    with output.open("w",newline="") as f:
        w = csv.writer(f)
        w.writerow(["lower","upper","pairs","observed_mae","ideal_mae","candidate_fraction"])
        for lo,hi,(n,err,expected,candidates) in zip(edges,edges[1:],bins):
            w.writerow([lo,hi,n,err/n,expected/n,candidates/n])

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
