"""Export numeric measurements and plain text. Never evaluate provider output."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import statistics as stats
import subprocess

BASE = Path("Artifacts/AgentSessions")
SOURCES = [
    "2026-12-16_12-04-09-260166Z_Anny_A_Arm_Kinematics_Slow_Fast",
    "2026-12-16_12-29-50-528587Z_Anny_ABN_Teagan_32_34_Oscillation_and_Pressure",
    "2026-12-16_13-00-34-860133Z_Anny_A_Teagan_Back_Pull_50_to_300_mm",
]
PROFILES = ["base", "uncoupled", "low_drag", "gain5", "low_hz", "high_hz"]
NAMES = ["База", "Без связи", "Затухание 0,25", "Амплитуда 5", "Частота 0,65", "Частота 1,15"]


def export(room):
    sources = [BASE/name for name in SOURCES]
    groups = json.loads(subprocess.check_output(["./Automation/sessions.py","collect",*sources]))
    assert [g["plan_id"] for g in groups] == ["9f59b38853f00107cf7c","4c73411873794b86fdcb","64ce3aba1af32ed22c1b"]
    _, motion, pull = (g["runs"] for g in groups)
    assert len(motion)==36 and len(pull)==24
    assert all(r["status"]=="measured" for r in motion+pull)
    lines = {}
    for body in "ABN":
        for i,profile in enumerate(PROFILES):
            pair = [r for r in motion if r["params"]=={"profile":profile,"figure":body}]
            assert sorted(r["repeat"] for r in pair)==[1,2]
            for item,prefix in (("bare","bare"),("teagan32","t32"),("teagan34","t34")):
                up,back,walk = [stats.mean(r["metrics"][prefix+"_"+k] for r in pair)
                                for k in ("up","back","walk")]
                lines[f"osc_{body}_{item}_{i}"] = (
                    f"Архив · {NAMES[i]} · 2 повтора~Вверх {up:.1f} мм   ·   Вниз {back:.1f} мм~Ходьба · RMS {walk:.1f} мм")
    for r in pull:
        p,m = r["params"],r["metrics"]
        key = "pull_{shirt}_{k}_{mu100}_{support}".format(**p)
        # The live display reports the physical height change from the
        # checkpoint. Compute the matching readout independently of drift.
        with (sources[2]/f"case_{r['id']:04d}"/"hem.csv").open() as f:
            frames = list(csv.DictReader(f))
        assert len(frames)==840 and all(x["pull"]=="1" for x in frames[-15:])
        z = stats.mean(float(x["rear_mm"]) for x in frames[-15:])
        lines[key] = (f"Архив №{r['id']} · захват 300 мм~Край от стойки {z:.1f} мм~"
                      f"За вычетом контроля {m['r300']:.1f} мм~Удлинение рёбер · P95 {m['p300']:.1f} %")
    assert len(lines)==78
    assert not (room.parent/"Room.sha256").exists()
    for src,name in zip(sources,("Arm","Oscillation","BackPull")):
        shutil.copyfile(src/"HANDOFF.md",room/f"OpenRouter-{name}.md")
        if src!=sources[0]:
            shutil.copyfile(src/"results.csv",room/f"OpenRouter-{name}.csv")
    shutil.copyfile(Path(__file__).with_name("OpenRouter.txt"),room/"OpenRouter.txt")
    (room/"comparisons.txt").write_text("".join(f"{k}|{v}\n" for k,v in sorted(lines.items())))


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("room",type=Path)
    export(ap.parse_args().room)
