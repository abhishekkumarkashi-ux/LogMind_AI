"""Lightweight Windows telemetry. No command lines, credentials or event contents."""

import argparse
import csv
import ctypes
import gc
import json
import os
import time
import tracemalloc
from datetime import UTC, datetime
from pathlib import Path

import psutil

MIB = 1024**2
ROOT = Path(__file__).resolve().parents[1]


def commit():
    if os.name != "nt":
        return {}

    class Info(ctypes.Structure):
        _fields_ = (
            [("size", ctypes.c_uint32)]
            + [
                (name, ctypes.c_size_t)
                for name in "used limit peak total free cache kernel paged nonpaged page".split()
            ]
            + [("counts", ctypes.c_uint32 * 3)]
        )

    info = Info()
    info.size = ctypes.sizeof(info)
    if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(info), info.size):
        raise ctypes.WinError()
    return {
        "commit_mib": round(info.used * info.page / MIB, 1),
        "commit_limit_mib": round(info.limit * info.page / MIB, 1),
    }


def launcher(role):
    path = ROOT / ".runtime" / (role + ".json")
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data["id"]
    return 0


def memory(pid):
    if not pid:
        return 0, 0, 0
    try:
        process = psutil.Process(pid)
        m = process.memory_info()
        return (
            round(m.rss / MIB, 2),
            round(getattr(m, "private", m.vms) / MIB, 2),
            process.num_threads(),
        )
    except psutil.Error:
        return None, None, None


class Monitor:
    def __init__(self, base):
        self.base = Path(base)
        self.base.parent.mkdir(parents=True, exist_ok=True)
        self.initial = {}
        self.last = time.monotonic()
        self.cpu = psutil.Process()
        self.cpu.cpu_percent()
        psutil.cpu_percent()
        self.first = True
        self.next_survey = 0

    def sample(self, phase, backend=0, frontend=0, generator=0, db=None, **extra):
        vm = psutil.virtual_memory()
        now = time.monotonic()
        info = {
            "timestamp": datetime.now(UTC).isoformat(),
            "phase": phase,
            "elapsed_s": round(now - self.last, 3),
            "total_mib": round(vm.total / MIB),
            "available_mib": round(vm.available / MIB, 1),
            "load_pct": vm.percent,
            **commit(),
            "cpu_pct": psutil.cpu_percent(),
            "monitor_process_cpu_pct": self.cpu.cpu_percent(),
            "processes": len(psutil.pids()),
            "threads": self.cpu.num_threads(),
            "gc_counts": str(gc.get_count()),
            "gc_collections": str([r["collections"] for r in gc.get_stats()]),
            "traced_bytes": tracemalloc.get_traced_memory()[0]
            if tracemalloc.is_tracing()
            else None,
        }
        self.last = now
        for role, pid in (
            ("backend", backend),
            ("frontend", frontend),
            ("generator", generator),
            ("sampler", os.getpid()),
        ):
            rss, private, threads = memory(pid) if pid != -1 else (None, None, None)
            info.update(
                {
                    role + "_pid": pid,
                    role + "_rss_mib": rss,
                    role + "_private_mib": private,
                    role + "_threads": threads,
                }
            )
        children = self.cpu.children(recursive=True)
        info["child_count"] = len(children)
        info["child_rss_mib"] = round(sum(memory(p.pid)[0] or 0 for p in children), 2)
        if generator == -1:
            info["generator_rss_mib"] = info["child_rss_mib"]
        # Full Windows process enumeration can cost over half a second.
        if now >= self.next_survey:
            self.next_survey = now + 29
            largest = (0, "")
            current = {}
            for proc in psutil.process_iter(["pid", "name", "create_time", "memory_info"]):
                item = proc.info
                if not item["memory_info"]:
                    continue
                key = (proc.pid, item["create_time"])
                value = item["memory_info"].rss
                current[key] = value
                delta = value - self.initial.get(key, 0 if not self.first else value)
                largest = max(largest, (delta, f"{item['name']}#{proc.pid}"))
            self.initial = {
                key: self.initial.get(key, value if self.first else 0)
                for key, value in current.items()
            }
            info["largest_rss_growth_mib"] = round(largest[0] / MIB, 2)
            info["largest_process"] = largest[1]
        else:
            info["largest_rss_growth_mib"] = None
            info["largest_process"] = None
        for ext, field in (
            ("", "db_bytes"),
            ("-wal", "wal_bytes"),
            ("-shm", "shm_bytes"),
        ):
            try:
                info[field] = Path(str(db) + ext).stat().st_size if db else None
            except FileNotFoundError:
                info[field] = 0
        info.update(extra)
        with self.base.with_suffix(".csv").open(
            "w" if self.first else "a", newline="", encoding="utf8"
        ) as f:
            writer = csv.DictWriter(f, fieldnames=list(info))
            if self.first:
                writer.writeheader()
            writer.writerow(info)
        # Replace the closing bracket on each append so the file remains a JSON array.
        with self.base.with_suffix(".json").open("wb" if self.first else "r+b") as f:
            if not self.first:
                f.seek(-1, 2)
            f.write((b"[" if self.first else b",\n") + json.dumps(info).encode() + b"]")
        self.first = False
        return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase")
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--frontend", type=int, default=None)
    parser.add_argument("--backend", type=int, default=None)
    args = parser.parse_args()
    if not args.phase.replace("_", "").replace("-", "").isalnum() or args.seconds < 0:
        parser.error("Use a simple phase name and nonnegative duration")
    monitor = Monitor(ROOT / ".runtime" / "audit" / args.phase)
    for i in range(args.seconds // 5 + 1):
        if i:
            time.sleep(5)
        row = monitor.sample(
            args.phase,
            backend=launcher("api") if args.backend is None else args.backend,
            frontend=launcher("web") if args.frontend is None else args.frontend,
        )
        print(
            *(
                row[k]
                for k in (
                    "phase",
                    "available_mib",
                    "commit_mib",
                    "commit_limit_mib",
                    "backend_rss_mib",
                    "frontend_rss_mib",
                    "largest_process",
                )
            ),
            flush=True,
        )
