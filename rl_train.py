import argparse
import csv
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CallbackList, CheckpointCallback
from stable_baselines3.common.monitor import Monitor


ROOT = Path(__file__).resolve().parent
DEFAULT_SUMO_HOME = Path(r"C:\Program Files (x86)\Eclipse\Sumo")


def ensure_sumo_home():
    if "SUMO_HOME" not in os.environ:
        os.environ["SUMO_HOME"] = str(DEFAULT_SUMO_HOME)


def load_cfg(cfg_path: Path):
    with cfg_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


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


def build_reward_fn(env_cfg):
    reward_name = env_cfg.get("reward_fn", "queue")
    if reward_name != "queue_switch_penalty":
        return reward_name

    switch_penalty = float(env_cfg.get("switch_penalty", 0.0))
    last_phase = {}

    def reward_fn(ts):
        queue_term = -float(ts.get_total_queued())
        prev = last_phase.get(ts.id, ts.green_phase)
        switched = 1.0 if ts.green_phase != prev else 0.0
        last_phase[ts.id] = ts.green_phase
        return queue_term - switch_penalty * switched

    return reward_fn


def parse_metrics(tripinfo_path: Path, summary_path: Path):
    trip_root = ET.parse(tripinfo_path).getroot()
    trips = trip_root.findall("tripinfo")
    mean_tt = 0.0
    if trips:
        mean_tt = sum(float(t.attrib.get("duration", "0")) for t in trips) / len(trips)

    sum_root = ET.parse(summary_path).getroot()
    last = sum_root.findall("step")[-1]
    return {
        "departed": int(float(last.attrib.get("inserted", "0"))),
        "arrived": int(float(last.attrib.get("arrived", "0"))),
        "teleports": int(float(last.attrib.get("teleports", "0"))),
        "mean_travel_time_s": round(mean_tt, 2),
    }


def make_env(cfg, seed: int, output_dir: Path | None = None):
    from sumo_rl import SumoEnvironment

    net_file = ROOT / cfg["network"]["net_file"]
    route_file = ROOT / cfg["routes"]["peak"]
    sim = cfg["simulation"]
    env_cfg = cfg["env"]
    reward_fn = build_reward_fn(env_cfg)

    extra_cmd = "--no-step-log true"
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        tripinfo = output_dir / "tripinfo.xml"
        summary = output_dir / "summary.xml"
        queue = output_dir / "queue.xml"
        log = output_dir / "sumo.log"
        extra_cmd = (
            f"--tripinfo-output {tripinfo} "
            f"--summary-output {summary} "
            f"--queue-output {queue} "
            f"--duration-log.statistics true "
            f"--no-step-log true "
            f"--log {log}"
        )

    env = SumoEnvironment(
        net_file=str(net_file),
        route_file=str(route_file),
        use_gui=False,
        begin_time=sim["begin_time"],
        num_seconds=sim["num_seconds"],
        time_to_teleport=sim["time_to_teleport"],
        delta_time=env_cfg["delta_time"],
        yellow_time=env_cfg["yellow_time"],
        min_green=env_cfg["min_green"],
        max_green=env_cfg["max_green"],
        single_agent=env_cfg["single_agent"],
        reward_fn=reward_fn,
        sumo_seed=seed,
        fixed_ts=False,
        sumo_warnings=False,
        additional_sumo_cmd=extra_cmd,
    )
    return env


class PeriodicSeedEvalCallback(BaseCallback):
    def __init__(self, cfg, eval_every: int, eval_seed: int, eval_log_csv: Path, verbose=1):
        super().__init__(verbose)
        self.cfg = cfg
        self.eval_every = int(eval_every)
        self.eval_seed = int(eval_seed)
        self.eval_log_csv = eval_log_csv
        self.last_eval = 0

    def _on_step(self) -> bool:
        current = int(self.model.num_timesteps)
        if current - self.last_eval < self.eval_every:
            return True

        self.last_eval = current
        eval_out = ROOT / self.cfg["paths"]["eval_output_dir"] / "train_eval_seed1" / f"step_{current}"
        env = make_env(self.cfg, seed=self.eval_seed, output_dir=eval_out)
        obs, _ = env.reset()
        terminated = False
        truncated = False
        while not (terminated or truncated):
            action, _ = self.model.predict(obs, deterministic=True)
            obs, _, terminated, truncated, _ = env.step(action)
        env.close()

        metrics = parse_metrics(eval_out / "tripinfo.xml", eval_out / "summary.xml")
        row = {"timesteps": current, "seed": self.eval_seed, **metrics}
        self.eval_log_csv.parent.mkdir(parents=True, exist_ok=True)
        new_file = not self.eval_log_csv.exists()
        with self.eval_log_csv.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(
                f,
                fieldnames=["timesteps", "seed", "departed", "arrived", "mean_travel_time_s", "teleports"],
            )
            if new_file:
                w.writeheader()
            w.writerow(row)
        print(
            f"[periodic-eval] steps={current} seed={self.eval_seed} "
            f"arrived={row['arrived']} tt={row['mean_travel_time_s']} teleports={row['teleports']}"
        )
        return True


def main():
    parser = argparse.ArgumentParser(description="Train PPO single-agent on peak demand with SUMO-RL.")
    parser.add_argument("--config", default="configs/rl_peak.yaml")
    parser.add_argument("--resume-from", default=None, help="Path to an existing PPO .zip checkpoint to resume from.")
    parser.add_argument(
        "--target-total-timesteps",
        type=int,
        default=None,
        help="Absolute global timestep target (resume-safe). If set, learns only missing timesteps.",
    )
    parser.add_argument(
        "--total-timesteps",
        type=int,
        default=None,
        help="Timesteps to learn in this run (ignored when --target-total-timesteps is used).",
    )
    parser.add_argument("--device", default=None, help="SB3 device: cpu, cuda, auto.")
    args = parser.parse_args()

    ensure_sumo_home()
    cfg = load_cfg(ROOT / args.config)
    patch_all_red_traffic_signal(int(cfg["env"]["all_red_time"]))

    model_dir = ROOT / cfg["paths"]["model_dir"]
    log_dir = ROOT / cfg["paths"]["log_dir"]
    tb_dir = ROOT / cfg["paths"]["tensorboard_dir"]
    model_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    tb_dir.mkdir(parents=True, exist_ok=True)

    env = Monitor(make_env(cfg, int(cfg["training"]["seed"])), str(log_dir / "train_monitor.csv"))
    ppo_cfg = cfg["training"]["ppo"]
    device = args.device or cfg["training"].get("device", "cpu")

    if args.resume_from:
        model = PPO.load(args.resume_from, env=env, device=device)
        reset_num_timesteps = False
    else:
        model = PPO(
            "MlpPolicy",
            env,
            verbose=1,
            tensorboard_log=str(tb_dir),
            seed=int(cfg["training"]["seed"]),
            learning_rate=float(ppo_cfg["learning_rate"]),
            n_steps=int(ppo_cfg["n_steps"]),
            batch_size=int(ppo_cfg["batch_size"]),
            gamma=float(ppo_cfg["gamma"]),
            gae_lambda=float(ppo_cfg["gae_lambda"]),
            ent_coef=float(ppo_cfg["ent_coef"]),
            clip_range=float(ppo_cfg["clip_range"]),
            vf_coef=float(ppo_cfg["vf_coef"]),
            max_grad_norm=float(ppo_cfg["max_grad_norm"]),
            device=device,
        )
        reset_num_timesteps = True

    if args.target_total_timesteps is not None:
        current_steps = int(getattr(model, "num_timesteps", 0))
        total_timesteps = max(int(args.target_total_timesteps) - current_steps, 0)
        print(
            f"Resume target mode: current_steps={current_steps}, "
            f"target_total={args.target_total_timesteps}, learn_steps={total_timesteps}"
        )
    elif args.total_timesteps is not None:
        total_timesteps = int(args.total_timesteps)
    else:
        total_timesteps = int(cfg["training"]["total_timesteps"])

    if total_timesteps <= 0:
        print("Nothing to train (requested learn_steps <= 0).")
        env.close()
        return

    callbacks = [
        CheckpointCallback(
            save_freq=int(cfg["training"]["checkpoint_every"]),
            save_path=str(model_dir),
            name_prefix="ppo_peak",
        )
    ]
    eval_every = int(cfg["training"].get("eval_every_timesteps", 0))
    if eval_every > 0:
        callbacks.append(
            PeriodicSeedEvalCallback(
                cfg=cfg,
                eval_every=eval_every,
                eval_seed=int(cfg["training"].get("eval_seed", 1)),
                eval_log_csv=ROOT / cfg["paths"]["log_dir"] / "train_eval_seed1.csv",
            )
        )
    callback = CallbackList(callbacks)

    model.learn(
        total_timesteps=total_timesteps,
        callback=callback,
        progress_bar=False,
        reset_num_timesteps=reset_num_timesteps,
    )

    final_model = model_dir / "ppo_peak_final"
    model.save(str(final_model))
    env.close()

    print(f"Training finished: total_timesteps={total_timesteps}")
    print(f"Model saved: {final_model}.zip")
    print(f"Model device: {model.device}")
    print(
        "Environment: single TL, 2-action phase choice, "
        f"delta={cfg['env']['delta_time']}s, min_green={cfg['env']['min_green']}s, "
        f"max_green={cfg['env']['max_green']}s, yellow={cfg['env']['yellow_time']}s, "
        f"all_red={cfg['env']['all_red_time']}s."
    )


if __name__ == "__main__":
    main()
