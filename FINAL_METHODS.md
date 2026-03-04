# FINAL_METHODS

## A. Study Setup
- **Location:** Kataban / New Elephant Road intersection, Dhaka.
- **Simulation stack:** SUMO + TraCI (Windows/PowerShell workflow).
- **Traffic side:** left-hand traffic.

## B. Network Pipeline
1. **Starter import from OSM extract** (`kataban_area.osm`):
   ```bash
   netconvert --osm-files kataban_area.osm --lefthand --tls.guess-signals --tls.join --tls.join-dist 30 --junctions.join-same 5 --edges.join -o kataban_joined.net.xml
   ```
2. **Micro-edge cleanup re-import** (reduce short connector artifacts):
   ```bash
   netconvert --osm-files kataban_area.osm --lefthand --tls.guess-signals --tls.join --tls.join-dist 30 --junctions.join --junctions.join-dist 20 --edges.join --geometry.remove --geometry.remove.min-length 5 -o kataban_joined_nomicros.net.xml
   ```
3. **Final network used in all final runs:** `kataban_joined_nomicros.net.xml`.

## C. Demand Design
- **Vehicle classes:** `car` (0.90), `heavy` (0.10).
- **Turning ratios:** symmetric by approach, **Left/Straight/Right = 0.15/0.70/0.15**.
- **U-turns:** excluded (probability 0).
- **Scenarios (3600 s):**
  - offpeak: `demand/routes_offpeak.rou.xml`
  - peak: `demand/routes_peak.rou.xml`
  - oversat stable: `demand/routes_oversat_910.rou.xml`
- **Why oversat=910:** selected from demand scaling as the highest stable oversaturated level meeting the low/zero-teleport criterion; confirmed with final matrix to remain teleport-free.

## D. Controllers

### Fixed-time
- File: `tls_fixed.add.xml`
- Final cycle: **100 s**
  - EW green 45 s
  - yellow 3 s
  - all-red 3 s
  - NS green 43 s
  - yellow 3 s
  - all-red 3 s

### Actuated (TraCI rule-based)
- File: `actuated_controller.py`
- Logic: queue-pressure with hysteresis and starvation protection.
- Key settings:
  - minGreen = 35 s
  - maxGreen = 60 s
  - decision interval = 5 s
  - pressure threshold = 20
  - hysteresis hold checks = 2
  - starvation guard = red time > 90 s
  - clearance = yellow 3 s + all-red 2 s

### RL (PPO, single-agent)
- Training/eval config: `configs/rl_peak_tune1.yaml`
- Environment: single TLS with 2 green actions (EW/NS), TraCI, SUMO-RL patched for all-red clearance.
- **State (SUMO-RL default):**
  - one-hot current green phase
  - min-green feasibility flag
  - per-lane density
  - per-lane queue
- **Reward:**  
  \[
  r_t = -Q_t - 10 \cdot \mathbb{I}[\text{switch}_t]
  \]
  where \(Q_t\) is total queued (stopped) vehicles over incoming lanes.
- **Timing constraints in RL env:**
  - minGreen = 30 s
  - maxGreen = 60 s
  - yellow = 3 s
  - all-red = 2 s
  - switching blocked before minGreen (except forced maxGreen switch)
- **Training budget:** 150k timesteps.
- **Final checkpoint:** `models/ppo_peak_final.zip`.

## E. Evaluation Protocol
- Matrix: **3 controllers x 3 scenarios x 5 seeds = 45 runs**.
  - controllers: RL / fixed / actuated
  - scenarios: offpeak / peak / oversat_910
  - seeds: 1..5
- Artifacts per run: `tripinfo.xml`, `summary.xml`, `queue.xml`, `sumo.log`.
- Metrics:
  - mean travel time
  - mean delay (`timeLoss`)
  - throughput (`arrived`)
  - teleports (total, jam, yield)
- Final sanity result: **teleports = 0 across all 45 runs**.

