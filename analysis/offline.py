"""Usage: python offline.py COURSE_CHECKOUT OUTPUT_DIR (set PYTHONPATH to submission and Spartacus)."""
import csv
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path
import policy

def shingles(text):
    words = re.findall(r"\w+", text.casefold())
    return set(zip(words, words[1:], words[2:]))

def write(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def run(course, out):
    out.mkdir(parents=True, exist_ok=True)
    sweep, pairs = [], []
    rng = random.Random(580)
    for dataset in policy.DATASETS:
        root = course / "assignment2" / "datasets" / dataset
        env = root / "env"
        history = [json.loads(line) for line in (env/"history.jsonl").read_text(encoding="utf8").splitlines()]
        cache = policy.TaskCache(dataset, env)
        htext = {h["hid"]: shingles(policy.text_of(h)) for h in history}
        for path in sorted((env/"incoming").glob("*.json")):
            task = json.loads(path.read_text(encoding="utf8"))
            text = policy.text_of(task)
            sig = policy.signature(text)
            matches = cache.index.matches(sig, 0.25)
            x = shingles(text)
            # One random history pair per incoming task plus the strongest retrieved candidate if available.
            samples = [("random", rng.choice(history)["hid"])]
            if matches:
                samples.append(("top_candidate", matches[0][1]))
            for group, hid in samples:
                y = htext[hid]
                hsig = cache.index.signatures.get(hid)
                if not sig or not hsig:
                    continue
                estimate = sum(a == b for a,b in zip(sig,hsig))/len(sig)
                exact = len(x & y)/len(x | y)
                pairs.append(dict(dataset=dataset,tid=task["tid"],hid=hid,group=group,estimate=estimate,exact=exact,abs_error=abs(estimate-exact)))
            verdicts = {}
            for t in (.25,.5,.75,.9,1.0):
                for rule in ("submitted","top1"):
                    hit = cache.lookup(task,t) if rule=="submitted" else None
                    key = hit[1] if hit else None
                    if rule=="top1" and matches and matches[0][0]>=t:
                        key = matches[0][1]
                    if key and key not in verdicts:
                        with tempfile.TemporaryDirectory() as tmp:
                            answer = Path(tmp)/"answer.json"
                            policy.save(answer,cache.records[key][1])
                            v = subprocess.run([sys.executable,str(root/"verify.py"),"--tid",task["tid"],"--answer",str(answer)],capture_output=True,text=True)
                            if v.returncode not in (0,1) or (v.returncode==1 and "FAIL" not in v.stdout):
                                raise RuntimeError(v.stderr or v.stdout)
                            verdicts[key] = v.returncode==0
                    sweep.append(dict(dataset=dataset,tid=task["tid"],threshold=t,rule=rule,hid=key or "",passed=int(bool(key and verdicts[key]))))
    write(out/"sweep.csv",sweep)
    write(out/"estimator.csv",pairs)

if __name__ == "__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]))
