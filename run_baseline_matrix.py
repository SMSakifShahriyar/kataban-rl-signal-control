import csv
import os
import statistics as stats
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(r"E:\WorkSamples_SakifShahriyar\sumo_starter")
SUMO_EXE = Path(r"C:\Program Files (x86)\Eclipse\Sumo\bin\sumo.exe")
PYTHON_EXE = "python"
SCENARIOS = ["offpeak", "peak", "oversat"]
SEEDS = [1, 2, 3, 4, 5]
CONTROLLERS = ["fixed", "actuated"]


def parse_metrics(tripinfo_path: Path, summary_path: Path):
    trip_root = ET.parse(tripinfo_path).getroot()
    trips = trip_root.findall("tripinfo")
    mean_tt = 0.0
    mean_delay = 0.0
    if trips:
        mean_tt = sum(float(t.attrib.get("duration", "0")) for t in trips) / len(trips)
        if all("timeLoss" in t.attrib for t in trips):
            mean_delay = sum(float(t.attrib["timeLoss"]) for t in trips) / len(trips)

    sum_root = ET.parse(summary_path).getroot()
    last = sum_root.findall("step")[-1]
    loaded = int(float(last.attrib.get("loaded", "0")))
    departed = int(float(last.attrib.get("inserted", "0")))
    arrived = int(float(last.attrib.get("ended", "0")))
    teleports = int(float(last.attrib.get("teleports", "0")))
    return {
        "loaded": loaded,
        "departed": departed,
        "arrived": arrived,
        "teleports": teleports,
        "mean_travel_time_s": round(mean_tt, 2),
        "mean_delay_s": round(mean_delay, 2),
        "throughput": arrived,
    }


def run_fixed(scenario: str, seed: int):
    out_dir = ROOT / "outputs" / "baselines" / "fixed" / scenario / f"seed_{seed}"
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = ROOT / f"kataban_{scenario}_fixed.sumocfg"
    tripinfo = out_dir / "tripinfo.xml"
    summary = out_dir / "summary.xml"
    queue = out_dir / "queue.xml"
    log = out_dir / "sumo.log"
    cmd = [
        str(SUMO_EXE),
        "-c",
        str(cfg),
        "--seed",
        str(seed),
        "--tripinfo-output",
        str(tripinfo),
        "--summary-output",
        str(summary),
        "--queue-output",
        str(queue),
        "--duration-log.statistics",
        "true",
        "--no-step-log",
        "true",
        "--log",
        str(log),
    ]
    env = os.environ.copy()
    env["SUMO_HOME"] = r"C:\Program Files (x86)\Eclipse\Sumo"
    p = subprocess.run(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"Fixed run failed: scenario={scenario}, seed={seed}\n{p.stdout}")
    return tripinfo, summary


def run_actuated(scenario: str, seed: int):
    cmd = [
        PYTHON_EXE,
        str(ROOT / "actuated_controller.py"),
        "--scenario",
        scenario,
        "--seed",
        str(seed),
    ]
    env = os.environ.copy()
    env["SUMO_HOME"] = r"C:\Program Files (x86)\Eclipse\Sumo"
    p = subprocess.run(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"Actuated run failed: scenario={scenario}, seed={seed}\n{p.stdout}")
    out_dir = ROOT / "outputs" / "baselines" / "actuated" / scenario / f"seed_{seed}"
    tripinfo = out_dir / "tripinfo.xml"
    summary = out_dir / "summary.xml"
    return tripinfo, summary


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def aggregate(rows: list[dict]):
    grouped = {}
    for r in rows:
        key = (r["controller"], r["scenario"])
        grouped.setdefault(key, []).append(r)

    out = []
    for (controller, scenario), g in sorted(grouped.items()):
        def m(v): return stats.mean(v)
        def s(v): return stats.stdev(v) if len(v) > 1 else 0.0

        tt = [float(x["mean_travel_time_s"]) for x in g]
        delay = [float(x["mean_delay_s"]) for x in g]
        th = [float(x["throughput"]) for x in g]
        tp = [float(x["teleports"]) for x in g]
        out.append(
            {
                "controller": controller,
                "scenario": scenario,
                "mean_tt_s": round(m(tt), 2),
                "std_tt_s": round(s(tt), 2),
                "mean_delay_s": round(m(delay), 2),
                "std_delay_s": round(s(delay), 2),
                "mean_throughput": round(m(th), 2),
                "std_throughput": round(s(th), 2),
                "mean_teleports": round(m(tp), 2),
                "std_teleports": round(s(tp), 2),
            }
        )
    return out


def main():
    if not SUMO_EXE.exists():
        raise FileNotFoundError(f"SUMO executable not found: {SUMO_EXE}")

    matrix_rows = []
    total = len(SCENARIOS) * len(SEEDS) * len(CONTROLLERS)
    idx = 0
    for scenario in SCENARIOS:
        for seed in SEEDS:
            for controller in CONTROLLERS:
                idx += 1
                print(f"[{idx}/{total}] controller={controller} scenario={scenario} seed={seed}")
                if controller == "fixed":
                    tripinfo, summary = run_fixed(scenario, seed)
                else:
                    tripinfo, summary = run_actuated(scenario, seed)

                metrics = parse_metrics(tripinfo, summary)
                matrix_rows.append(
                    {
                        "controller": controller,
                        "scenario": scenario,
                        "seed": seed,
                        "departed": metrics["departed"],
                        "arrived": metrics["arrived"],
                        "teleports": metrics["teleports"],
                        "mean_travel_time_s": metrics["mean_travel_time_s"],
                        "mean_delay_s": metrics["mean_delay_s"],
                        "throughput": metrics["throughput"],
                    }
                )

    matrix_csv = ROOT / "outputs" / "baselines" / "baseline_matrix.csv"
    agg_csv = ROOT / "outputs" / "baselines" / "baseline_aggregate.csv"

    write_csv(
        matrix_csv,
        matrix_rows,
        [
            "controller",
            "scenario",
            "seed",
            "departed",
            "arrived",
            "teleports",
            "mean_travel_time_s",
            "mean_delay_s",
            "throughput",
        ],
    )
    agg_rows = aggregate(matrix_rows)
    write_csv(
        agg_csv,
        agg_rows,
        [
            "controller",
            "scenario",
            "mean_tt_s",
            "std_tt_s",
            "mean_delay_s",
            "std_delay_s",
            "mean_throughput",
            "std_throughput",
            "mean_teleports",
            "std_teleports",
        ],
    )

    bad_actuated = [r for r in matrix_rows if r["controller"] == "actuated" and int(r["teleports"]) > 0]
    bad_fixed = [r for r in matrix_rows if r["controller"] == "fixed" and int(r["teleports"]) > 0]

    print("\nSanity gate:")
    if bad_actuated:
        print("Actuated teleports > 0 runs:")
        for r in bad_actuated:
            print(f"  scenario={r['scenario']} seed={r['seed']} teleports={r['teleports']}")
    else:
        print("Actuated teleports: all zero")

    if bad_fixed:
        print("Fixed teleports > 0 runs:")
        for r in bad_fixed:
            print(f"  scenario={r['scenario']} seed={r['seed']} teleports={r['teleports']}")
    else:
        print("Fixed teleports: all zero")

    print(f"\nWrote: {matrix_csv}")
    print(f"Wrote: {agg_csv}")


if __name__ == "__main__":
    main()
