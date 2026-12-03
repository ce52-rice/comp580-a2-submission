from pathlib import Path
import csv
import matplotlib.pyplot as plt

here=Path(__file__).resolve().parent
with (here/"data/sweep.csv").open() as f:
    rows=list(csv.DictReader(f))
xs=sorted({float(r["threshold"]) for r in rows})
fig,ax=plt.subplots(figsize=(6.5,2.6),layout="constrained")
for rule,metric,label,style in [
    ("top1","right","Top similarity match, correct","o-"),
    ("top1","wrong","Top similarity match, wrong","s--"),
    ("submitted","right","Submitted policy, correct","^-")]:
    ys=[]
    for t in xs:
        part=[r for r in rows if r["rule"]==rule and float(r["threshold"])==t and r["hid"]]
        correct=sum(int(r["passed"]) for r in part)
        ys.append(correct if metric=="right" else len(part)-correct)
    ax.plot(xs,ys,style,label=label)
ax.set(xlabel="Minimum task similarity",ylabel="Tasks (out of 420)",xticks=xs,ylim=(-5,135))
ax.legend(fontsize=8)
fig.savefig(here.parent/"thresholds.png",dpi=200)
