"""Trusted, local-only adapters. Model output never provides arguments or paths."""
import csv
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[1]


class Waist:
    name = "anny_a_waist"
    axes = {"size_mm": (645, 720, 800), "mode": (0, 2), "gravity": (False, True)}
    description = ("Пояс Anny A на 28 кольцах. size_mm — длина пояса, mode — T0 или T2, "
                   "gravity — вес. 1200 шагов. На шагах 241–720 измеряются среднее и пик "
                   "mean_strain (доля) и среднее active (число активных вершин). "
                   "Эти показатели не измеряют проколы, сползание или качество картинки.")
    bytes_per_run = 40 * 2**20

    @staticmethod
    def inputs():
        artifacts = ROOT / "Artifacts"
        section = artifacts / ("GarmentArchitecture/2026-12-15_14-24-11Z_Astra_Anny_A_Wrist_Waist_Torso/"
                               "inputs/Anny_A_28x64")
        model = artifacts / "FittedShirt/2026-12-14_19-36-05Z_Stage_A_Anny_A_to_E_Four_Sport_Sizes/Shirts/A/Anny.trp"
        engine = Path(os.environ.get("UE_ROOT", Path.home() / "UE5/UnrealEngine-5.9.0")).resolve()
        return {"model": model, "waist": section / "waist.bin", "belt": section / "belt-start.bin",
                "module": ROOT / "Binaries/Linux/libUnrealEditor-TRP.so",
                "editor": engine / "Engine/Binaries/Linux/UnrealEditor",
                "env": ROOT / "Automation/ue-env.sh", "project": ROOT / "TRP.uproject"}

    @classmethod
    def launch(cls, directory, params, env, log):
        inputs = cls.inputs()
        for key in ("waist", "belt"):
            shutil.copyfile(inputs[key], directory / inputs[key].name)
        args = [str(inputs["editor"]), str(inputs["project"]), "-game", "-nullrhi", "-nosound",
                "-unattended", "-nosplash", "-nop4", "-NoCrashDialog", "-stdout", "-FullStdOutLogOutput",
                "-NoLogTimes", "-NoZenAutoLaunch", "-ddc=(Local)", f"-abslog={directory}/editor.log",
                "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False",
                f"-LocalDataCachePath={ROOT}/DerivedDataCache", f"-TRPFit={inputs['model']}",
                f"-TRPWhole={directory}", "-TRPTissueBench", "-TRPWaistLayer", "-TRPAstraWaist",
                "-TRPAstraRows=28", f"-TRPAstraBeltSize={params['size_mm']}", f"-TRPAstraBeltMode={params['mode']}"]
        if params["gravity"]:
            args.append("-TRPAstraWeight")
        env["UE_ROOT"] = str(inputs["editor"].parents[3])
        (directory / "argv.txt").write_text("\n".join(args) + "\n")
        return subprocess.Popen(["bash", "-c", 'source Automation/ue-env.sh && exec "$@"', "ue", *args],
                                env=env, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, start_new_session=True)

    @staticmethod
    def collect(directory, params):
        text = (directory / "run.log").read_text(errors="replace")
        if ("TRP_WHOLE_COMPLETE" not in text or "LogExit: Exiting." not in text or
                any(x in text for x in (": Error:", "Fatal error:", "Critical error:", "Ensure condition failed:"))):
            raise ValueError("editor_log")
        stem = f"waist_{params['size_mm']}_{params['mode']}_1_{int(params['gravity'])}"
        if (directory / (stem + ".raw")).stat().st_size != 1200 * 64 * (28 + 5) * 12:
            raise ValueError("trajectory_length")
        with (directory / (stem + ".csv")).open() as f:
            rows = list(csv.DictReader(f))
        if len(rows) != 1200:
            raise ValueError("step_count")
        for step, row in enumerate(rows, 1):
            if (int(row["step"]) != step or not 0 <= int(row["active"]) <= 320 or
                    not all(math.isfinite(float(row[x])) for x in ("rest_mm", "mean_strain")) or
                    (241 <= step <= 720 and float(row["rest_mm"]) != params["size_mm"])):
                raise ValueError("bad_measurement")
        held = rows[240:720]
        strain = [float(r["mean_strain"]) for r in held]
        return {"strain_mean": statistics.fmean(strain), "strain_peak": max(strain),
                "active_mean": statistics.fmean(int(r["active"]) for r in held)}


BENCHES = {Waist.name: Waist}
