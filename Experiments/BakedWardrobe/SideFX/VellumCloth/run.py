"""Run four serial fresh simulations. GPU PIDs can use the host PID namespace."""

import ctypes as ct
import json
import subprocess
import sys
import time
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from hython_probe import available


class Usage(ct.Structure):
    _fields_ = [
        ("pid", ct.c_uint),
        ("timestamp", ct.c_ulonglong),
        ("sm", ct.c_uint),
        ("mem", ct.c_uint),
        ("enc", ct.c_uint),
        ("dec", ct.c_uint),
    ]


def usage():
    samples = (Usage * 512)()
    size = ct.c_uint(len(samples))
    rc = nv.nvmlDeviceGetProcessUtilization(
        device, samples, ct.byref(size), ct.c_ulonglong(int((time.time() - 2) * 1e6))
    )
    if rc != 0:
        return {}
    return {row.pid: [row.timestamp, row.sm, row.mem] for row in samples[: size.value]}


def query(field):
    out = subprocess.check_output(
        ["nvidia-smi", "-i", "0", "--query-" + field, "--format=csv,noheader,nounits"],
        text=True,
        timeout=4,
    )
    return [[int(x) for x in line.split(",")] for line in out.splitlines()]


def processes():
    return dict(query("compute-apps=pid,used_memory"))


def run_job(name, args, timeout=180, *, allow_unattributed=False):
    directory = Path(name)
    directory.mkdir()
    if available(hfs) != 1:
        raise RuntimeError("Busy")
    before = processes()
    samples = []
    start = time.time()
    with (
        (directory / "solve.log").open("x") as log,
        subprocess.Popen(
            ["timeout", "-k", "10", str(timeout), root / "hython-trp", *args],
            cwd=directory,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        ) as task,
    ):
        while task.poll() is None:
            gpu, used = query("gpu=utilization.gpu,memory.used")[0]
            new = {key: mem for key, mem in processes().items() if key not in before}
            samples.append((time.time(), gpu, used, new, usage()))
            time.sleep(0.2)
    end = time.time()
    time.sleep(1)
    after = processes()
    meta = {"name": name, "exit": task.returncode, "elapsed_s": end - start}
    (directory / "exit.json").write_text(json.dumps(meta))
    if task.returncode:
        raise RuntimeError(meta)
    for _ in range(40):
        if available(hfs) == 1:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("Process still busy")
    ids = set().union(*(set(row[3]) for row in samples)) - set(after)
    if len(ids) != 1 and not allow_unattributed:
        raise RuntimeError("Ambiguous GPU processes, repeat on an idle device")
    pid = next(iter(ids)) if len(ids) == 1 else None
    if pid is None:
        print(name, "NVML process attribution unavailable, retaining device totals only", flush=True)
    data = [
        {
            "t": t,
            "device_pct": gpu,
            "device_mib": used,
            "process_mib": new.get(pid),
            "sample": util.get(pid),
        }
        for t, gpu, used, new, util in samples
    ]
    (directory / "telemetry.json").write_text(json.dumps({"gpu_pid": pid, "data": data}, indent=2))
    print(
        meta,
        "gpu MiB",
        max(row["process_mib"] or 0 for row in data),
        "SM samples",
        sum(row["sample"] is not None for row in data),
        flush=True,
    )


root = Path.home() / "bin/sidefx"
hfs = root / "hfs22.0.508"
nv = ct.CDLL("libnvidia-ml.so.1")
device = ct.c_void_p()
assert nv.nvmlInit_v2() == 0 and nv.nvmlDeviceGetHandleByIndex_v2(0, ct.byref(device)) == 0
if __name__ == "__main__":
    for name, bend in [("soft", "-3"), ("stiff", "0"), ("soft_repeat", "-3"), ("stiff_repeat", "0")]:
        run_job(name, [here / "cloth.py", bend])
