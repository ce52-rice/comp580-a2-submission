"""Usage: python read_pairs.py COURSE CHECKPOINT_ZIP OUTPUT_JSON"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path
import policy
from spartacus.tools import core_tools
from roundtrip import reconstruct

def collect(course, checkpoint):
    pairs = {}
    checked = 0
    with zipfile.ZipFile(checkpoint) as z:
        for name in sorted(z.namelist()):
            if not name.startswith("experiment-v1/") or not name.endswith(".json") or ".error." in name:
                continue
            row = json.loads(z.read(name))
            e = row.get("content_example")
            if not e:
                continue
            env = course/"assignment2"/"datasets"/row["dataset"]/"env"
            task = json.loads((env/"incoming"/(row["tid"]+".json")).read_text(encoding="utf8"))
            with tempfile.TemporaryDirectory() as d:
                policy.stage(env,task,Path(d))
                reader = next(t for t in core_tools(d) if t.name=="read_file")
                base = reader.run(path=e["base"])
                raw = reader.run(path=e["path"])
                if reconstruct(base,e["delta"]) != raw or len(raw)!=e["original_chars"]:
                    raise ValueError(name)
            key=(row["dataset"],row["tid"],e["base"],e["path"],raw,e["delta"])
            pairs[key]=dict(dataset=row["dataset"],tid=row["tid"],path=e["path"],original=raw,replacement=e["delta"])
            checked+=1
    print(f"{checked} examples reconstructed exactly; {len(pairs)} distinct examples.")
    return list(pairs.values())

if __name__=="__main__":
    Path(sys.argv[3]).write_text(json.dumps(collect(Path(sys.argv[1]),sys.argv[2]),indent=2),encoding="utf8")
