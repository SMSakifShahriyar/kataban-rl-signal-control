import csv
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import mean


ROOT = Path(r"E:\WorkSamples_SakifShahriyar\sumo_starter")
DEMAND_DIR = ROOT / "demand"
OUTPUT_DIR = ROOT / "outputs" / "calibration"
BASE_ROUTES = DEMAND_DIR / "routes_peak.rou.xml"
SUMO_CFG = ROOT / "kataban_peak.sumocfg"
SUMO_EXE = Path(r"C:\Program Files (x86)\Eclipse\Sumo\bin\sumo.exe")

SCALES = [
    ("900", 0.9),
    ("800", 0.8),
    ("700", 0.7),
    ("600", 0.6),
]
SEEDS = [1, 2, 3]


def ensure_tools() -> None:
    if not SUMO_EXE.exists():
        raise FileNotFoundError(f"SUMO not found: {SUMO_EXE}")
    if not BASE_ROUTES.exists():
        raise FileNotFoundError(f"Missing base routes: {BASE_ROUTES}")
    if not SUMO_CFG.exists():
        raise FileNotFoundError(f"Missing config: {SUMO_CFG}")


def generate_scaled_routes() -> list[Path]:
    tree = ET.parse(BASE_ROUTES)
    root = tree.getroot()
    flow_nodes = root.findall("flow")

    generated = []
    for label, scale in SCALES:
        out_tree = ET.parse(BASE_ROUTES)
        out_root = out_tree.getroot()
        out_flows = out_root.findall("flow")
        for src_flow, dst_flow in zip(flow_nodes, out_flows):
            vph = float(src_flow.attrib["vehsPerHour"])
            dst_flow.attrib["vehsPerHour"] = f"{vph * scale:.2f}"
            dst_flow.attrib["id"] = dst_flow.attrib["id"].replace("peak_", f"peak{label}_", 1)

        out_path = DEMAND_DIR / f"routes_peak_{label}.rou.xml"
        ET.indent(out_tree, space="  ")
        out_tree.write(out_path, encoding="UTF-8", xml_declaration=True)
        generated.append(out_path)
    return generated


def parse_summary_metrics(summary_path: Path) -> dict:
    tree = ET.parse(summary_path)
    root = tree.getroot()
    steps = root.findall("step")
    last = steps[-1] if steps else None
    if last is None:
        return {
            "loaded": 0,
            "departed": 0,
            "arrived": 0,
            "teleports": 0,
        }
    return {
        "loaded": int(float(last.attrib.get("loaded", "0"))),
        "departed": int(float(last.attrib.get("inserted", "0"))),
        "arrived": int(float(last.attrib.get("ended", "0"))),
        "teleports": int(float(last.attrib.get("teleports", "0"))),
    }


def parse_tripinfo_mean_duration(tripinfo_path: Path) -> float:
    tree = ET.parse(tripinfo_path)
    root = tree.getroot()
    trips = root.findall("tripinfo")
    if not trips:
        return 0.0
    return sum(float(t.attrib["duration"]) for t in trips) / len(trips)


def parse_queue_max(queue_path: Path) -> float:
    max_q = 0.0
    for _, elem in ET.iterparse(queue_path, events=("end",)):
        if elem.tag == "lane":
            q = float(elem.attrib.get("queueing_length", "0"))
            if q > max_q:
                max_q = q
        elem.clear()
    return max_q


def parse_teleport_reasons(run_log_text: str) -> tuple[int, int]:
    m = re.search(r"Teleports:\s*(\d+)\s*\(Jam:\s*(\d+),\s*Yield:\s*(\d+)\)", run_log_text)
    if m:
        return int(m.group(2)), int(m.group(3))
    jam = len(re.findall(r"waited too long \(jam\)", run_log_text))
    yld = len(re.findall(r"waited too long \(yield\)", run_log_text))
    return jam, yld


def run_one(level: str, seed: int) -> dict:
    scenario_dir = OUTPUT_DIR / f"peak_{level}" / f"seed_{seed}"
    scenario_dir.mkdir(parents=True, exist_ok=True)

    trip = scenario_dir / "tripinfo.xml"
    summary = scenario_dir / "summary.xml"
    queue = scenario_dir / "queue.xml"
    log = scenario_dir / "sumo.log"
    route_file = DEMAND_DIR / f"routes_peak_{level}.rou.xml"

    cmd = [
        str(SUMO_EXE),
        "-c",
        str(SUMO_CFG),
        "--route-files",
        str(route_file),
        "--seed",
        str(seed),
        "--time-to-teleport",
        "300",
        "--tripinfo-output",
        str(trip),
        "--summary-output",
        str(summary),
        "--queue-output",
        str(queue),
        "--duration-log.statistics",
        "true",
        "--no-step-log",
        "true",
    ]

    proc = subprocess.run(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    run_log = proc.stdout
    log.write_text(run_log, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"SUMO failed for level={level}, seed={seed}")

    summ = parse_summary_metrics(summary)
    jam, yld = parse_teleport_reasons(run_log)
    mean_tt = parse_tripinfo_mean_duration(trip)
    max_queue = parse_queue_max(queue)

    return {
        "level": int(level),
        "seed": seed,
        "loaded": summ["loaded"],
        "departed": summ["departed"],
        "arrived": summ["arrived"],
        "teleports": summ["teleports"],
        "jam_teleports": jam,
        "yield_teleports": yld,
        "mean_travel_time_s": round(mean_tt, 2),
        "max_queue_m": round(max_queue, 2),
    }


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def aggregate(rows: list[dict]) -> list[dict]:
    out = []
    for level in sorted({r["level"] for r in rows}):
        group = [r for r in rows if r["level"] == level]
        out.append(
            {
                "level": level,
                "avg_departed": round(mean(r["departed"] for r in group), 2),
                "avg_arrived": round(mean(r["arrived"] for r in group), 2),
                "avg_teleports": round(mean(r["teleports"] for r in group), 2),
                "avg_travel_time_s": round(mean(r["mean_travel_time_s"] for r in group), 2),
                "avg_max_queue_m": round(mean(r["max_queue_m"] for r in group), 2),
                "max_teleports_any_seed": max(r["teleports"] for r in group),
            }
        )
    return out


def choose_recommended(rows: list[dict]) -> int | None:

    for level in sorted({r["level"] for r in rows}, reverse=True):
        group = [r for r in rows if r["level"] == level]
        if all(r["teleports"] <= 5 for r in group):
            return level
    return None


def main() -> None:
    ensure_tools()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    generated = generate_scaled_routes()
    print("Generated route files:")
    for p in generated:
        print(f"  {p}")

    per_run = []
    for level, _ in SCALES:
        for seed in SEEDS:
            print(f"Running level={level}, seed={seed} ...")
            per_run.append(run_one(level, seed))

    per_run_csv = OUTPUT_DIR / "task3b_per_run_metrics.csv"
    agg_csv = OUTPUT_DIR / "task3b_aggregate_metrics.csv"
    write_csv(
        per_run_csv,
        per_run,
        [
            "level",
            "seed",
            "loaded",
            "departed",
            "arrived",
            "teleports",
            "jam_teleports",
            "yield_teleports",
            "mean_travel_time_s",
            "max_queue_m",
        ],
    )

    agg = aggregate(per_run)
    write_csv(
        agg_csv,
        agg,
        [
            "level",
            "avg_departed",
            "avg_arrived",
            "avg_teleports",
            "avg_travel_time_s",
            "avg_max_queue_m",
            "max_teleports_any_seed",
        ],
    )

    rec = choose_recommended(per_run)
    print("\nAggregate summary:")
    for r in agg:
        print(
            f"  level={r['level']}: avg_departed={r['avg_departed']}, avg_arrived={r['avg_arrived']}, "
            f"avg_teleports={r['avg_teleports']}, avg_tt={r['avg_travel_time_s']}s, "
            f"avg_max_queue={r['avg_max_queue_m']}m, max_teleports_seed={r['max_teleports_any_seed']}"
        )
    if rec is None:
        print("\nRecommended peak: NONE meets <=5 teleports/run criterion.")
    else:
        print(f"\nRecommended peak level: {rec} veh/h per approach")
    print(f"\nPer-run metrics CSV: {per_run_csv}")
    print(f"Aggregate metrics CSV: {agg_csv}")


if __name__ == "__main__":
    main()
