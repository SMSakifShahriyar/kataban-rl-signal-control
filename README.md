# RL Traffic Signal Control on a Real Dhaka Intersection

This project builds a SUMO testbed from OpenStreetMap for the Kataban / New Elephant Road intersection (Dhaka) and benchmarks **RL (PPO)** against strong non-RL baselines (**fixed-time** and **actuated**).  
The final evaluation matrix covers **45 runs** (3 controllers x 3 scenarios x 5 seeds) with reproducible scripts, per-run artifacts, and aggregate CSV outputs.

## Quickstart (PowerShell)

```powershell
# from e:\WorkSamples_SakifShahriyar\sumo_starter
$env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"
$env:Path = "$env:SUMO_HOME\bin;$env:Path"
$env:PYTHONPATH = "$env:SUMO_HOME\tools"
```

```powershell
# 1) Baselines only (fixed + actuated)
python run_baseline_matrix.py
```

```powershell
# 2) Full RL vs baselines matrix (offpeak/peak/oversat_910, seeds 1..5)
.\run_eval_all.ps1
```

```powershell
# 3) Peak-only RL comparison (optional quick check)
python rl_eval.py --config configs\rl_peak_tune1.yaml --model-path models\ppo_peak_final.zip
```

## Key Outputs
- Per-run results: `results/rl_vs_baselines_all_runs.csv`
- Aggregates: `results/rl_vs_baselines_all_aggregate.csv`
- Final methods: `FINAL_METHODS.md`
- Final results summary: `RESULTS.md`

## Plots
![Travel Time by Controller](figures/tt_by_controller.png)
![Throughput by Controller](figures/throughput_by_controller.png)
![Peak TT Boxplot](figures/peak_tt_seed_boxplot.png)
![Oversat TT Boxplot](figures/oversat_tt_seed_boxplot.png)

## Summary Table

controller | scenario | TT_mean+-std | throughput_mean+-std | teleports_mean+-std
--- | --- | --- | --- | ---
actuated | offpeak | 167.77 +- 0.31 | 1913.20 +- 3.03 | 0.00 +- 0.00
actuated | oversat_910 | 270.95 +- 7.44 | 3192.60 +- 21.77 | 0.00 +- 0.00
actuated | peak | 301.12 +- 6.02 | 3365.80 +- 14.94 | 0.00 +- 0.00
fixed | offpeak | 164.19 +- 0.61 | 1921.40 +- 2.19 | 0.00 +- 0.00
fixed | oversat_910 | 322.04 +- 2.06 | 3040.60 +- 17.23 | 0.00 +- 0.00
fixed | peak | 355.62 +- 4.37 | 3173.20 +- 15.14 | 0.00 +- 0.00
rl | offpeak | 163.84 +- 0.49 | 1923.00 +- 2.92 | 0.00 +- 0.00
rl | oversat_910 | 231.41 +- 3.29 | 3232.60 +- 3.51 | 0.00 +- 0.00
rl | peak | 239.53 +- 6.43 | 3484.20 +- 8.70 | 0.00 +- 0.00

## Folder Structure
```text
sumo_starter/
  demand/
    routes_offpeak.rou.xml
    routes_peak.rou.xml
    routes_oversat_910.rou.xml
  models/
    ppo_peak_final.zip
  results/
    rl_vs_baselines_all_runs.csv
    rl_vs_baselines_all_aggregate.csv
  figures/
    tt_by_controller.png
    throughput_by_controller.png
    peak_tt_seed_boxplot.png
    oversat_tt_seed_boxplot.png
  FINAL_METHODS.md
  RESULTS.md
  run_eval_all.py
  run_eval_all.ps1
```

## Reproducibility Notes
- Seeds are fixed at **1..5** for all scenario-controller combinations.
- SUMO run duration is 3600 s with `time-to-teleport=300`.
- Final full matrix result: **teleports = 0 across all 45 runs**.
- RL checkpoint used in final matrix: `models/ppo_peak_final.zip`.
