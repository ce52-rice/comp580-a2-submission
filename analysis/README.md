# Reproduce the A2 analysis

The three implementation files were evaluated at c9f0707. These supplementary scripts import that implementation. Run the exact PowerShell commands in the report's Reproducibility section from the submission repository after setting the course and Spartacus paths. An extracted copy of this supplement also works if the repository and Spartacus checkout are both on PYTHONPATH.

- data/live-rows.zip contains the measurement fields, task identifiers, reuse indicators and recorded content examples from the 160 completed evaluations plus four interrupted attempts. The reduced archive omits submitted answers and verifier text. The original full checkpoint can be used interchangeably for the scripts below.
- summarize_live.py reproduces the four matched totals from the checkpoint. Interrupted attempts are excluded from those totals.
- offline.py reproduces the guarded and top-match history audits and the random-pair estimator diagnostic using visible inputs and the course verifier. Its output data/sweep.csv has one row per rule, threshold and incoming task.
- bin_estimates.py exhaustively compares within-dataset incoming/history pairs. It uses public text to compute exact three-word shingle Jaccard, observed error, the ideal independent-hash binomial reference, and the share matching at least one whole band.
- read_pairs.py and roundtrip.py reconstruct the saved reads. The 23 successful round trips yield 15 distinct recorded examples. count_reads.py compares the standalone original and replacement strings with Gemini's countTokens endpoint using an environment key. The CSV already contains the measured counts. It does not contain credentials.
- plot_thresholds.py uses matplotlib and writes thresholds.png beside the analysis directory. Compiling comp580_a2_final.tex requires that figure in the same directory.
