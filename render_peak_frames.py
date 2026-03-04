import argparse
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from stable_baselines3 import PPO


ROOT = Path(__file__).resolve().parent
DEFAULT_SUMO_HOME = Path(r"C:\Program Files (x86)\Eclipse\Sumo")
NETWORK = ROOT / "kataban_joined_nomicros.net.xml"
PEAK_ROUTE = ROOT / "demand" / "routes_peak.rou.xml"
FIXED_TLS = ROOT / "tls_fixed.add.xml"
DEFAULT_MODEL = ROOT / "outputs" / "rl" / "tune1_run" / "models" / "ppo_peak_final.zip"


def ensure_sumo():
    sumo_home = Path(os.environ.get("SUMO_HOME", str(DEFAULT_SUMO_HOME)))
    if not sumo_home.exists():
        raise FileNotFoundError(f"SUMO_HOME not found: {sumo_home}")
    os.environ["SUMO_HOME"] = str(sumo_home)
    tools = sumo_home / "tools"
    if str(tools) not in sys.path:
        sys.path.append(str(tools))


def supports_osg_view():
    sumo_gui = Path(os.environ["SUMO_HOME"]) / "bin" / "sumo-gui.exe"
    proc = subprocess.run(
        [str(sumo_gui), "--help"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    return "--osg-view" in proc.stdout


def patch_all_red_traffic_signal(all_red_time: int):
    from sumo_rl.environment import env as sumo_env_mod
    from sumo_rl.environment.traffic_signal import TrafficSignal

    class AllRedTrafficSignal(TrafficSignal):
        ALL_RED_TIME = all_red_time

        def _build_phases(self):
            super()._build_phases()
            self.pending_green_phase = self.green_phase
            self.in_all_red = False
            all_red_state = "r" * len(self.all_phases[0].state)
            self.all_red_phase_idx = len(self.all_phases)
            self.all_phases.append(self.sumo.trafficlight.Phase(self.ALL_RED_TIME, all_red_state))

            programs = self.sumo.trafficlight.getAllProgramLogics(self.id)
            logic = programs[0]
            logic.type = 0
            logic.phases = self.all_phases
            self.sumo.trafficlight.setProgramLogic(self.id, logic)
            self.sumo.trafficlight.setRedYellowGreenState(self.id, self.all_phases[self.green_phase].state)

        def set_next_phase(self, new_phase: int):
            new_phase = int(new_phase)
            force_switch = self.time_since_last_phase_change >= self.max_green
            if force_switch and new_phase == self.green_phase:
                new_phase = (self.green_phase + 1) % self.num_green_phases

            min_block = self.yellow_time + self.ALL_RED_TIME + self.min_green
            if (self.green_phase == new_phase and not force_switch) or (
                self.time_since_last_phase_change < min_block and not force_switch
            ):
                self.sumo.trafficlight.setRedYellowGreenState(self.id, self.all_phases[self.green_phase].state)
                self.next_action_time = self.env.sim_step + self.delta_time
                return

            yellow_idx = self.yellow_dict[(self.green_phase, new_phase)]
            self.sumo.trafficlight.setRedYellowGreenState(self.id, self.all_phases[yellow_idx].state)
            self.pending_green_phase = new_phase
            self.next_action_time = self.env.sim_step + self.delta_time
            self.is_yellow = True
            self.in_all_red = False
            self.time_since_last_phase_change = 0

        def update(self):
            self.time_since_last_phase_change += 1
            if self.is_yellow and not self.in_all_red and self.time_since_last_phase_change == self.yellow_time:
                self.sumo.trafficlight.setRedYellowGreenState(self.id, self.all_phases[self.all_red_phase_idx].state)
                self.in_all_red = True
            elif (
                self.is_yellow
                and self.in_all_red
                and self.time_since_last_phase_change == self.yellow_time + self.ALL_RED_TIME
            ):
                self.green_phase = self.pending_green_phase
                self.sumo.trafficlight.setRedYellowGreenState(self.id, self.all_phases[self.green_phase].state)
                self.is_yellow = False
                self.in_all_red = False

    sumo_env_mod.TrafficSignal = AllRedTrafficSignal


def build_reward_fn():
    switch_penalty = 10.0
    last_phase = {}

    def reward_fn(ts):
        queue_term = -float(ts.get_total_queued())
        prev = last_phase.get(ts.id, ts.green_phase)
        switched = 1.0 if ts.green_phase != prev else 0.0
        last_phase[ts.id] = ts.green_phase
        return queue_term - switch_penalty * switched

    return reward_fn


def screenshot_name(out_dir: Path, idx: int):
    return out_dir / f"img{idx:06d}.png"


def _collect_tl_view_points(conn, tl_id: str):
    lane_ids = []
    seen = set()
    via_lane_ids = []
    via_seen = set()

    try:
        controlled_links = conn.trafficlight.getControlledLinks(tl_id)
    except Exception:
        controlled_links = []

    for group in controlled_links:
        if not group:
            continue
        for link in group:
            if not link or len(link) < 2:
                continue
            from_lane = link[0]
            to_lane = link[1]
            via_lane = link[2] if len(link) > 2 else ""
            for lane_id in (from_lane, to_lane):
                if lane_id and lane_id not in seen:
                    seen.add(lane_id)
                    lane_ids.append(lane_id)
            if via_lane and via_lane not in via_seen:
                via_seen.add(via_lane)
                via_lane_ids.append(via_lane)

    points = []
    via_points = []
    for lane_id in lane_ids:
        try:
            points.extend(conn.lane.getShape(lane_id))
        except Exception:
            continue
    for lane_id in via_lane_ids:
        try:
            via_points.extend(conn.lane.getShape(lane_id))
        except Exception:
            continue

    if via_points:
        return via_points, "internal"
    return points, "full"


def apply_fixed_view(conn, view_id: str, view_half_size: float):
    try:
        tl_ids = list(conn.trafficlight.getIDList())
        if not tl_ids:
            print("[warn] no traffic lights found for view centering")
            return
        tl_id = tl_ids[0]
        lanes = list(dict.fromkeys(conn.trafficlight.getControlledLanes(tl_id)))
        points, points_mode = _collect_tl_view_points(conn, tl_id)
        if not points:
            for lane_id in lanes:
                try:
                    points.extend(conn.lane.getShape(lane_id))
                except Exception:
                    continue
            points_mode = "fallback"
        if not points:
            print("[warn] could not extract lane shapes for view centering")
            return
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        half_size = float(view_half_size)
        if half_size <= 0:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            span = max(max(xs) - min(xs), max(ys) - min(ys))
            half_size = max(55.0, min(120.0, span * 1.25 + 20.0))
        conn.gui.setBoundary(view_id, cx - half_size, cy - half_size, cx + half_size, cy + half_size)
        conn.gui.setOffset(view_id, cx, cy)
        print(
            f"[view] centered on tl={tl_id} lanes={len(lanes)} center=({cx:.1f},{cy:.1f}) "
            f"half_size={half_size:.1f} mode={points_mode}",
            flush=True,
        )
    except Exception as e:
        print(f"[warn] failed to apply fixed view: {e}", flush=True)


def resolve_gui_settings(path_arg: str):
    p = Path(path_arg)
    if not p.is_absolute():
        p = (Path.cwd() / p).resolve()
    else:
        p = p.resolve()
    return p


def print_gui_settings_diagnostics(gui_settings: Path):
    print(f"cwd: {Path.cwd()}")
    print(f"resolved_gui_settings: {gui_settings}")
    xml_dir = gui_settings.parent
    if xml_dir.exists():
        xmls = sorted([x.name for x in xml_dir.glob("*.xml")])
        print(f"xml files in {xml_dir}:")
        if xmls:
            for n in xmls:
                print(f"  {n}")
        else:
            print("  (none)")
    else:
        print(f"xml directory not found: {xml_dir}")


def prepare_osg_route_file(original_route: Path, seed: int):
    tmp_dir = ROOT / "outputs" / "tmp" / "osg_routes"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out_path = tmp_dir / f"routes_peak_osg_seed_{seed}.rou.xml"

    sumo_home = Path(os.environ.get("SUMO_HOME", str(DEFAULT_SUMO_HOME)))
    car_model = (sumo_home / "data" / "3D" / "car-normal-citrus.obj").as_posix()
    heavy_model = (sumo_home / "data" / "3D" / "car-microcargo-citrus.obj").as_posix()

    tree = ET.parse(original_route)
    root = tree.getroot()
    changed = 0
    for vt in root.findall("vType"):
        vid = vt.attrib.get("id", "")
        if vid == "car":
            vt.set("guiShape", "passenger")
            vt.set("osgFile", car_model)
            changed += 1
        elif vid == "heavy":
            vt.set("guiShape", "truck/trailer")
            vt.set("osgFile", heavy_model)
            changed += 1
    tree.write(out_path, encoding="UTF-8", xml_declaration=True)
    print(f"using osg route file: {out_path} (vType updates={changed})")
    return out_path


def render_fixed(args):
    import traci

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gui_settings = resolve_gui_settings(args.gui_settings)

    sumo_gui = Path(os.environ["SUMO_HOME"]) / "bin" / "sumo-gui.exe"
    if not sumo_gui.exists():
        raise FileNotFoundError(f"sumo-gui not found: {sumo_gui}")

    route_file = PEAK_ROUTE
    if args.use_osg:
        route_file = prepare_osg_route_file(PEAK_ROUTE, args.seed)

    cmd = [
        str(sumo_gui),
        "--net-file",
        str(NETWORK),
        "--route-files",
        str(route_file),
        "--additional-files",
        str(FIXED_TLS),
        "--begin",
        str(args.begin_time),
        "--end",
        str(args.end_time),
        "--seed",
        str(args.seed),
        "--time-to-teleport",
        "300",
        "--step-length",
        f"{args.step_length}",
        "--start",
        "true",
        "--quit-on-end",
        "true",
        "--no-step-log",
        "true",
    ]
    if gui_settings.exists():
        cmd.extend(["--gui-settings-file", str(gui_settings)])
        print(f"using gui settings: {gui_settings}")
    else:
        print("[warn] gui settings not found, using default view")
        print_gui_settings_diagnostics(gui_settings)
    if args.use_osg:
        cmd.extend(["--osg-view", "true"])
    traci.start(cmd)
    apply_fixed_view(traci, args.view_id, args.view_half_size)
    if args.start_at_epoch_ms > 0:
        now_ms = int(time.time() * 1000)
        wait_ms = args.start_at_epoch_ms - now_ms
        if wait_ms > 0:
            print(
                f"[sync] fixed waiting {wait_ms / 1000.0:.2f}s until epoch_ms={args.start_at_epoch_ms}",
                flush=True,
            )
            time.sleep(wait_ms / 1000.0)
    if args.pre_roll_sec > 0:
        print(f"[pre-roll] fixed waiting {args.pre_roll_sec:.1f}s before stepping", flush=True)
        time.sleep(float(args.pre_roll_sec))
    frame_idx = int(args.frame_start_index)
    next_capture_time = float(args.start_time)
    next_progress_time = float(args.begin_time)
    print(
        f"[progress] fixed start sim={args.begin_time} end={args.end_time} capture_from={args.start_time} "
        f"step_length={args.step_length} capture_interval={args.capture_interval}",
        flush=True,
    )
    while traci.simulation.getTime() < args.end_time:
        traci.simulationStep()
        t = float(traci.simulation.getTime())
        if t >= next_progress_time:
            print(f"[progress] fixed sim_t={t:.1f}s frames={frame_idx - 1}", flush=True)
            next_progress_time += float(args.progress_interval)
        if t >= next_capture_time and next_capture_time < float(args.end_time):
            traci.gui.screenshot(args.view_id, str(screenshot_name(out_dir, frame_idx)), args.width, args.height)
            frame_idx += 1
            next_capture_time += float(args.capture_interval)
    traci.close()
    rendered = frame_idx - int(args.frame_start_index)
    print(f"fixed_frames={frame_idx - 1} rendered_frames={rendered} out_dir={out_dir}")


def render_rl(args):
    from sumo_rl import SumoEnvironment

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gui_settings = resolve_gui_settings(args.gui_settings)
    model_path = Path(args.model_path).resolve()
    if not model_path.exists():
        raise FileNotFoundError(f"RL model not found: {model_path}")

    patch_all_red_traffic_signal(args.all_red_time)
    model = PPO.load(str(model_path))
    route_file = PEAK_ROUTE
    if args.use_osg:
        route_file = prepare_osg_route_file(PEAK_ROUTE, args.seed)

    extra_parts = [
        "--no-step-log true",
        f"--step-length {args.step_length}",
    ]
    if gui_settings.exists():
        extra_parts.insert(0, f"--gui-settings-file {gui_settings}")
        print(f"using gui settings: {gui_settings}")
    else:
        print("[warn] gui settings not found, using default view")
        print_gui_settings_diagnostics(gui_settings)
    if args.use_osg:
        extra_parts.insert(0, "--osg-view true")
    extra_cmd = " ".join(extra_parts)
    env = SumoEnvironment(
        net_file=str(NETWORK),
        route_file=str(route_file),
        use_gui=True,
        begin_time=args.begin_time,
        num_seconds=args.end_time,
        time_to_teleport=300,
        delta_time=args.delta_time,
        yellow_time=args.yellow_time,
        min_green=args.min_green,
        max_green=args.max_green,
        single_agent=True,
        reward_fn=build_reward_fn(),
        sumo_seed=args.seed,
        fixed_ts=False,
        sumo_warnings=False,
        additional_sumo_cmd=extra_cmd,
    )

    obs, _ = env.reset()
    apply_fixed_view(env.sumo, args.view_id, args.view_half_size)
    if args.start_at_epoch_ms > 0:
        now_ms = int(time.time() * 1000)
        wait_ms = args.start_at_epoch_ms - now_ms
        if wait_ms > 0:
            print(
                f"[sync] rl waiting {wait_ms / 1000.0:.2f}s until epoch_ms={args.start_at_epoch_ms}",
                flush=True,
            )
            time.sleep(wait_ms / 1000.0)
    if args.pre_roll_sec > 0:
        print(f"[pre-roll] rl waiting {args.pre_roll_sec:.1f}s before stepping", flush=True)
        time.sleep(float(args.pre_roll_sec))
    frame_idx = int(args.frame_start_index)
    next_capture_time = float(args.start_time)
    next_progress_time = float(args.begin_time)
    terminated = False
    truncated = False
    print(
        f"[progress] rl start sim={args.begin_time} end={args.end_time} capture_from={args.start_time} "
        f"step_length={args.step_length} capture_interval={args.capture_interval}",
        flush=True,
    )

    while env.sim_step < args.end_time and not (terminated or truncated):
        action, _ = model.predict(obs, deterministic=True)
        obs, _, terminated, truncated, _ = env.step(action)
        t = float(env.sim_step)
        if t >= next_progress_time:
            print(f"[progress] rl sim_t={t:.1f}s frames={frame_idx - 1}", flush=True)
            next_progress_time += float(args.progress_interval)

        if t >= next_capture_time and next_capture_time < float(args.end_time):
            env.sumo.gui.screenshot(args.view_id, str(screenshot_name(out_dir, frame_idx)), args.width, args.height)
            frame_idx += 1
            next_capture_time += float(args.capture_interval)

    env.close()
    rendered = frame_idx - int(args.frame_start_index)
    print(f"rl_frames={frame_idx - 1} rendered_frames={rendered} out_dir={out_dir}")


def main():
    parser = argparse.ArgumentParser(description="Render peak frames for fixed or RL controller.")
    parser.add_argument("--controller", choices=["fixed", "rl"], required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--start-time", type=int, default=1200)
    parser.add_argument("--end-time", type=int, default=1800)
    parser.add_argument("--begin-time", type=int, default=1200, help="Simulation begin time.")
    parser.add_argument("--capture-stride", type=int, default=1, help="Capture every N simulation seconds.")
    parser.add_argument("--capture-interval", type=float, default=1.0, help="Capture interval in simulation seconds.")
    parser.add_argument("--step-length", type=float, default=1.0, help="SUMO simulation step-length in seconds.")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--view-id", default="View #0")
    parser.add_argument("--frame-start-index", type=int, default=1)
    parser.add_argument("--progress-interval", type=float, default=10.0, help="Progress print interval in sim seconds.")
    parser.add_argument("--pre-roll-sec", type=float, default=0.0, help="Wall-clock wait before simulation stepping starts.")
    parser.add_argument("--start-at-epoch-ms", type=int, default=0, help="Absolute Unix epoch time in ms to start stepping.")
    parser.add_argument(
        "--view-half-size",
        type=float,
        default=55.0,
        help="Half-size (meters) of fixed viewport box. Set <=0 for auto-fit around junction core.",
    )
    parser.add_argument("--gui-settings", default="gui-settings-3d.xml")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--model-path", default=str(DEFAULT_MODEL))
    parser.add_argument("--use-osg", choices=["true", "false"], default="true")


    parser.add_argument("--delta-time", type=int, default=5)
    parser.add_argument("--yellow-time", type=int, default=3)
    parser.add_argument("--all-red-time", type=int, default=2)
    parser.add_argument("--min-green", type=int, default=30)
    parser.add_argument("--max-green", type=int, default=60)
    args = parser.parse_args()
    args.use_osg = args.use_osg.lower() == "true"

    ensure_sumo()
    if args.use_osg and not supports_osg_view():
        raise RuntimeError(
            "Requested --use-osg true, but this SUMO build does not support --osg-view. "
            "Install an OSG-enabled SUMO build or run with --use-osg false."
        )
    if args.controller == "fixed":
        render_fixed(args)
    else:
        render_rl(args)


if __name__ == "__main__":
    main()
