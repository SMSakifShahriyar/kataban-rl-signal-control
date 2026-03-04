# RESULTS

## Summary Table (controller x scenario)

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

## Key Findings
- **RL wins on peak:** RL TT = **239.53 +- 6.43 s** vs fixed **355.62 +- 4.37 s** and actuated **301.12 +- 6.02 s**; RL also has highest throughput (**3484.20 +- 8.70**).
- **RL wins on oversat_910:** RL TT = **231.41 +- 3.29 s** vs fixed **322.04 +- 2.06 s** and actuated **270.95 +- 7.44 s**, with best throughput (**3232.60 +- 3.51**).
- **Offpeak is close between RL and fixed:** RL TT = **163.84 +- 0.49 s** vs fixed **164.19 +- 0.61 s** (actuated slower at **167.77 +- 0.31 s**); all controllers remained teleport-free.

## Plot Generation
- Script: `make_figures.py`
- Command:
  ```powershell
  python make_figures.py
  ```
- Outputs:
  - `figures/tt_by_controller.png`
  - `figures/throughput_by_controller.png`
  - `figures/peak_tt_seed_boxplot.png`
  - `figures/oversat_tt_seed_boxplot.png`
