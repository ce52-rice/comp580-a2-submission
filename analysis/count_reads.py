"""Count each unique tool-response string as standalone text with the experiment model."""
import csv
import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

folder = Path(__file__).resolve().parent/"data"
model = "gemini-3.5-flash-lite"
url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:countTokens"

def main():
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        raise SystemExit("Set GEMINI_API_KEY in this shell and run again.")
    cachefile = folder/(model+"-counts.json")
    cache = json.loads(cachefile.read_text()) if cachefile.exists() else {}
    def count(text):
        digest = hashlib.sha256(text.encode()).hexdigest()
        if digest not in cache:
            body = {"contents":[{"parts":[{"text":text}]}]}
            req = urllib.request.Request(url,json.dumps(body).encode(),{"Content-Type":"application/json","x-goog-api-key":key})
            with urllib.request.urlopen(req,timeout=45) as resp:
                cache[digest] = int(json.load(resp)["totalTokens"])
            tmp = cachefile.with_suffix(".tmp")
            tmp.write_text(json.dumps(cache))
            tmp.replace(cachefile)
            time.sleep(5)
        return cache[digest]
    rows=[]
    for e in json.loads((folder/"read-pairs.json").read_text(encoding="utf8")):
        rows.append(dict(dataset=e["dataset"],tid=e["tid"],path=e["path"],model=model,
                         original_tokens=count(e["original"]),replacement_tokens=count(e["replacement"])))
    with (folder/"read-token-counts.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("Completed",len(rows),"comparisons:",folder/"read-token-counts.csv")
if __name__=="__main__":
    main()
