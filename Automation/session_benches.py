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



class Oscillation:
    name = "anny_oscillation"
    axes = {"figure": ("A", "B", "N"),
            "profile": ("base", "uncoupled", "low_drag", "gain5", "low_hz", "high_hz")}
    bytes_per_run = 8 * 2**20
    description = (
        "UE, 60 шагов/с. Один запуск содержит шесть траекторий для одной фигуры и настройки. "
        "Префиксы bare, t32, t34 означают без тестовой вещи, Teagan 32 и 34. "
        "Толчок вверх в стойке 120 шагов, ходьба с отдельного старта 240. "
        "Смещение пружины груди слева по вертикали относительно скелета до локального сжатия, мм. "
        "up — максимум вверх, back — величина максимального ухода вниз, tail — RMS на шагах 61–120 толчка. "
        "walk — RMS за ходьбу, span — размах при ходьбе, step — максимальный модуль изменения за шаг ходьбы. "
        "area и contact — минимумы отношения ориентированной проекции площади к исходной в той же позе до и после "
        "давления по граням с градиентом маски за обе записи. Малые значения указывают на уплощение проекции. "
        "depth — максимальное сжатие в мм за обе записи. Проколы и внешнее качество не измеряются. "
        "base — амплитуда 2,5, затухание 0,45, частота 0,85, инерция 5,5, предел 2,3. "
        "Профили меняют по одному параметру. uncoupled отключает влияние прижима на пружину при сохранении сжатия, "
        "low_drag снижает затухание до 0,25, gain5 повышает амплитуду до 5, low_hz и high_hz ставят "
        "частотный множитель 0,65 и 1,15 соответственно. Повтор означает новый процесс."
    )
    room = ROOT / "Artifacts/FittingRoom/2026-12-16_10-01-37Z_Anny_Stages_8_9_Interactive/Room"

    @classmethod
    def inputs(cls):
        engine = Path(os.environ.get("UE_ROOT", Path.home() / "UE5/UnrealEngine-5.9.0")).resolve()
        entries = {"editor": engine / "Engine/Binaries/Linux/UnrealEditor",
                   "module": ROOT / "Binaries/Linux/libUnrealEditor-TRP.so",
                   "env": ROOT / "Automation/ue-env.sh", "project": ROOT / "TRP.uproject"}
        files = ["labs.txt", "catalog.txt", "motion.txt", "map.txt", "volume.txt", "bounded.txt",
                 "search.txt", "combo.txt", "narrow70_A.bin", "narrow70_A.start", "narrow70_A.skin"]
        for body in cls.axes["figure"]:
            files.extend([body+".input", body+".surface"])
            for item in ("bare", "teagan32", "teagan34"):
                for suffix in (["bin", "skin"] if item == "bare" else ["bin", "skin", "rest"]):
                    files.append(f"motion_{item}_{body}.{suffix}")
        return {**entries, **{file: cls.room / file for file in files}}

    @classmethod
    def launch(cls, directory, params, env, log):
        if set(params) != set(cls.axes) or any(params[k] not in v for k, v in cls.axes.items()):
            raise ValueError("invalid oscillation parameters")
        return cls.editor(directory, env, log, [
                "-TRPOscillationCheck", f"-TRPOscillationTrial={params['profile']}",
                f"-TRPOscillationFigure={params['figure']}", f"-TRPOscillationCsv={directory}/motion.csv"])

    @classmethod
    def editor(cls, directory, env, log, flags):
        inputs = cls.inputs()
        args = [str(inputs["editor"]), str(inputs["project"]), "-game", "-nullrhi", "-nosound",
                "-unattended", "-nosplash", "-nop4", "-NoCrashDialog", "-stdout", "-FullStdOutLogOutput",
                "-NoLogTimes", "-NoZenAutoLaunch", "-ddc=(Local)", f"-abslog={directory}/editor.log",
                "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False",
                f"-LocalDataCachePath={ROOT}/DerivedDataCache", f"-TRPFittingRoom={cls.room}"] + flags
        env["UE_ROOT"] = str(inputs["editor"].parents[3])
        (directory / "argv.txt").write_text("\n".join(args) + "\n")
        return subprocess.Popen(["bash", "-c", 'source Automation/ue-env.sh && exec "$@"', "ue", *args],
                                env=env, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, start_new_session=True)

    @staticmethod
    def collect(directory, params):
        text = (directory / "run.log").read_text(errors="replace")
        marker = f"TRP_OSCILLATION_TRIAL figure={params['figure']} profile={params['profile']}"
        if (marker not in text or "TRP_OSCILLATION_COMPLETE" not in text or "LogExit: Exiting." not in text or
                any(x in text for x in (": Error:", "Fatal error:", "Critical error:", "Ensure condition failed:"))):
            raise ValueError("editor_log")
        with (directory / "motion.csv").open() as f:
            rows = list(csv.DictReader(f))
        if len(rows) != 1080:
            raise ValueError("step_count")
        metrics = {}
        level = 3 if params["profile"] == "gain5" else 2
        for i, (item, prefix) in enumerate([("bare", "bare"), ("teagan32", "t32"), ("teagan34", "t34")]):
            seq = rows[i*360:(i+1)*360]
            for k, row in enumerate(seq):
                name, step = ("up", k+1) if k < 120 else ("walk", k-119)
                if (row["figure"] != params["figure"] or row["garment"] != item or row["case"] != name or
                        int(row["frame"]) != step or int(row["level"]) != level or
                        not all(math.isfinite(float(v)) for key, v in row.items() if key not in ("figure", "garment", "case"))):
                    raise ValueError("bad_measurement")
            z = [float(r["chest_z_mm"]) for r in seq]
            up, walk = z[:120], z[120:]
            def rms(values):
                return math.sqrt(statistics.fmean(x*x for x in values))
            vals = dict(up=max(0, max(up)), back=max(0, -min(up)), tail=rms(up[60:]), walk=rms(walk),
                        span=max(walk)-min(walk), step=max(abs(a-b) for a,b in zip(walk,walk[1:])),
                        area=min(float(r["min_area"]) for r in seq),
                        contact=min(float(r["min_contact_area"]) for r in seq),
                        depth=max(float(r["depth_mm"]) for r in seq))
            metrics.update({prefix+"_"+k: round(v, 5) for k, v in vals.items()})
        return metrics


class HemTransfer(Oscillation):
    name = "teagan_hem"
    axes = {"shirt": ("teagan32", "teagan34"), "k": (20, 100, 1000), "mu100": (5, 80), "support": (0, 2)}
    description = (
        "UE Chaos, неподвижная Anny A. Кофта из сохранённой позы. K — основа и уток, косая 0,4 K. "
        "Трение mu100/100. Опора 0 жёсткая, 2 сжатие и возврат объёма. Каждый ID — две записи с весом, "
        "контроль с неподвижным захватом и подъём полосы спинки под плечами по Z ступенями 50/100/200/300 мм "
        "последовательно за 60 кадров с удержанием 30, шаг 1/60 с. r50..r300 — сдвиг центра заднего края "
        "в мм за вычетом контроля, m — середины спинки, f — переднего края, средние последних 15 кадров. "
        "p — средний p95 удлинения рёбер всей вещи относительно выкройки в процентах при тяге, "
        "x — максимум удлинения на ступени в процентах. 2/10/30/60% только ориентиры, жёсткого предела нет. "
        "drift — смещение заднего края в конце контроля, мм. Это принудительная тяга, наклон и проколы не измеряются."
    )

    @classmethod
    def inputs(cls):
        return Oscillation.inputs()

    @classmethod
    def launch(cls, directory, params, env, log):
        if set(params) != set(cls.axes) or any(params[k] not in v for k, v in cls.axes.items()):
            raise ValueError("invalid hem parameters")
        return cls.editor(directory, env, log, [
            "-TRPHemCheck", f"-TRPHemCsv={directory}/hem.csv", f"-TRPHemShirt={params['shirt']}",
            f"-TRPHemK={params['k']}", f"-TRPHemMu={params['mu100']}", f"-TRPHemSupport={params['support']}"])

    @staticmethod
    def collect(directory, params):
        text = (directory / "run.log").read_text(errors="replace")
        marker = "TRP_HEM_COMPLETE {shirt} {k} {mu100} {support}".format(**params)
        if (marker not in text or "LogExit: Exiting." not in text or
                any(x in text for x in (": Error:", "Fatal error:", "Critical error:", "Ensure condition failed:"))):
            raise ValueError("editor_log")
        with (directory / "hem.csv").open() as f:
            rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
        if len(rows) != 840:
            raise ValueError("step_count")
        for i, row in enumerate(rows):
            if (row["pull"] != i//420 or row["frame"] != i%420 or not all(map(math.isfinite, row.values()))
                    or (i < 480 and row["input_mm"] != 0)):
                raise ValueError("bad_measurement")
        result = {"drift": statistics.fmean(r["rear_mm"] for r in rows[405:420])}
        for n, lift in enumerate((50, 100, 200, 300)):
            end = 150 + 90*n
            fixed, moving = rows[end-15:end], rows[end+405:end+420]
            if any(r["input_mm"] != lift for r in moving):
                raise ValueError("wrong_lift")
            for k in ("rear_mm", "mid_mm", "front_mm"):
                result[k[0]+str(lift)] = statistics.fmean(a[k]-b[k] for a,b in zip(moving, fixed))
            result["p"+str(lift)] = statistics.fmean(r["p95_pct"] for r in moving)
            result["x"+str(lift)] = max(r["max_pct"] for r in rows[end+330:end+420])
        return {k: round(v, 3) for k, v in result.items()}


BENCHES = {bench.name: bench for bench in (Waist, Oscillation, HemTransfer)}
