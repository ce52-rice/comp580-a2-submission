# COMP 480/580 Assignment 2

This project compares four Spartacus configurations on the same tasks: baseline, task reuse, content reuse, and both forms of reuse. The implementation is in three files. `minhash.py` builds signatures and searches an LSH index. `policy.py` checks candidate answers, stages agent runs and records verifier outcomes. `content.py` compares file reads and can send exact differences relative to an earlier full read.

## Setup in PowerShell

Use Python 3.12 and Git. Start in the directory containing this README and the three Python files. To obtain the external course data and harness as sibling directories, run the following once. The revisions below are the development revisions recorded for this experiment.

```powershell
git clone https://github.com/sahiljoshi515/Assignment2_COMP_580.git ..\Assignment2_COMP_580
git -C ..\Assignment2_COMP_580 checkout a7c5076
git clone https://github.com/sahiljoshi515/Spartacus.git ..\Spartacus
git -C ..\Spartacus checkout 711db62
```

Set the paths in each new terminal. For existing ZIP downloads, substitute the extracted directories containing `assignment2` and `spartacus` respectively. The runner imports Spartacus directly from its checkout.

```powershell
$repoRoot = (Resolve-Path ..\Assignment2_COMP_580).Path
$env:PYTHONPATH = (Resolve-Path ..\Spartacus).Path
python --version
python .\policy.py --help
```

## Offline verification

Run the history-only policy on the eight visible streams. Each accepted answer goes through its dataset's verifier. This command uses no model requests.

```powershell
python .\policy.py --repo "$repoRoot" --mode history --threshold 0.50 --out ..\results\reproduction-audit
```

On the evaluated course data the accepted/passed counts were configs 8/8, tickets 1/1, hosts 10/10, bugs 2/2, revisions 9/9, docs 4/4, logs 9/9, and citations 14/14. This is 57 accepted and 57 passed across 420 incoming tasks. To reproduce the offline threshold sweep, run:

```powershell
foreach ($threshold in '0.25','0.50','0.75','0.90','1.00') {
    python .\policy.py --repo "$repoRoot" --mode history --threshold $threshold --out "..\results\reproduction-threshold-$threshold"
}
```

## Live reproduction

Configure a valid Gemini API key in the environment used by Spartacus. Start with a fresh output directory for an independent run. Use the same directory on subsequent launches to resume. From the submission directory:

```powershell
python .\policy.py --repo "$repoRoot" --mode all --per-dataset 5 --threshold 0.50 --out ..\results\reproduction-live --max-requests 275 --minutes 90
```

The target is the first five tasks in each dataset ordered by sequence and task ID, across all four modes. This yields 40 matched tasks and 160 completed evaluations. The runner fixes the model to `gemini-3.5-flash-lite` and sets the harness limit to 16 turns. The MinHash seed is 580. Live model trajectories and their token counts can vary. The example request and time budgets apply per launch. Select a request budget appropriate for the available quota. Repeat the command with additional budget as needed.

## Output

Completed rows are stored under the output directory as `<mode>/<dataset>/<tid>.json`. Verifier failures count as completed evaluations. Interrupted attempts have separate timestamped error files. For the four-way comparison, match on dataset and task ID and count completed rows once. Record interrupted request costs separately. The completed rows include verifier outcomes, input tokens, model and tool requests, elapsed time, recorded quota waits and reuse overhead where applicable.

The [report source](comp580_a2_final.tex) gives the experimental results and reproduction commands. The [analysis directory](analysis/README.md) contains the scripts and saved measurements.
