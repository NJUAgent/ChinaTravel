"""Sample Linux cgroup CPU counters and NVIDIA GPU memory during a benchmark."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time


def cgroup_cpu():
    paths = (Path("/sys/fs/cgroup"), Path("/sys/fs/cgroup/cpu"))
    for path in paths:
        try:
            counters = dict(line.split() for line in (path / "cpu.stat").read_text().splitlines())
            if (path / "cpu.max").exists():
                quota, period = (path / "cpu.max").read_text().split()
            else:
                quota = (path / "cpu.cfs_quota_us").read_text().strip()
                period = (path / "cpu.cfs_period_us").read_text().strip()
        except OSError:
            continue
        return {
            "counters": {key: int(value) for key, value in counters.items()},
            "quota_us": None if quota in {"max", "-1"} else int(quota),
            "period_us": int(period),
        }
    return None


def gpu_memory(gpus):
    result = subprocess.run(
        ["nvidia-smi", "--id", gpus, "--query-gpu=index,memory.used",
         "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True, timeout=10,
    )
    return {index.strip(): int(memory) for index, memory in
            (line.split(",") for line in result.stdout.splitlines())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpus", required=True, help="Comma-separated physical GPU indices")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--interval", type=float, default=10)
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be positive")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", buffering=1) as stream:
        try:
            while True:
                sample = {
                    "utc": datetime.now(timezone.utc).isoformat(),
                    "cgroup_cpu": cgroup_cpu(),
                }
                try:
                    sample["gpu_memory_mib"] = gpu_memory(args.gpus)
                except (OSError, subprocess.SubprocessError, ValueError) as error:
                    sample["gpu_error"] = type(error).__name__
                stream.write(json.dumps(sample) + "\n")
                time.sleep(args.interval)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
