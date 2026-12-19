"""Encode every saved frame in the original P0 order of the three playlists."""

from pathlib import Path
import json, os, subprocess, sys

names = dict(
    stand="Стойка",
    walk="Ходьба",
    wide_step="Широкий шаг",
    leg_out="Отведение ноги",
    elbow="Сгибание руки",
    arms_up="Подъём рук",
    bend="Наклон вперёд",
    bend_arms="Наклон с подъёмом рук",
    sit="Посадка",
    squat="Приседание",
    turn="Поворот корпуса",
    rapid_squats="Быстрые приседания",
    reversals="Резкие развороты",
)


def run(tool, *args):
    return subprocess.check_output(
        ["flatpak", "run", "--command=" + tool, "org.blender.Blender", "-v", "error", *args], text=True
    )


root = Path.cwd().resolve()
keys = sys.argv[1:] or ["block0", "block1", "block2"]
stage = root / ("movie" if len(keys) == 3 else "testfilm")
stage.mkdir(exist_ok=True)
chapter = stage / "index.txt"
frames = 0
with chapter.open("w") as stream:
    print(";FFMETADATA1", file=stream)
    for key in keys:
        start = frames
        for name, (_, count) in json.load(open(key + "/clips.json")).items():
            print(
                f"[CHAPTER]\nTIMEBASE=1/60\nSTART={frames}\nEND={frames + count}\ntitle={names[name]}",
                file=stream,
            )
            frames += count
        for i in range(start, frames):
            src = root / key / "frames" / f"{i - start + 1:04}.png"
            assert src.stat().st_size > 50000
            dest = stage / f"{i:04}.png"
            if not dest.exists():
                os.link(src, dest)
            assert dest.samefile(src)
path = stage / "SF7_Anny_S_5_Patterns_347.mp4"
run(
    "ffmpeg",
    "-y",
    "-nostdin",
    "-threads",
    "4",
    "-framerate",
    "60",
    "-i",
    stage / "%04d.png",
    "-i",
    chapter,
    "-map",
    "0:v:0",
    "-map_metadata",
    "1",
    "-map_chapters",
    "1",
    "-an",
    "-frames:v",
    str(frames),
    "-c:v",
    "libx264",
    "-threads",
    "8",
    "-crf",
    "16",
    "-preset",
    "fast",
    "-pix_fmt",
    "yuv420p",
    "-movflags",
    "+faststart",
    path,
)
probe = json.loads(
    run("ffprobe", "-show_chapters", "-show_streams", "-select_streams", "v", "-of", "json", path)
)
v = probe["streams"][0]
assert int(v["nb_frames"]) == frames and v["avg_frame_rate"] == "60/1"
assert (v["width"], v["height"]) == (3600, 1440)
assert len(probe["chapters"]) == sum(len(json.load(open(k + "/clips.json"))) for k in keys)
run("ffmpeg", "-xerror", "-threads", "8", "-i", path, "-map", "0:v:0", "-f", "null", "-")
print(path, frames, len(probe["chapters"]), v["duration"], path.stat().st_size, flush=True)
(stage / "verified.json").write_text(json.dumps(probe, ensure_ascii=False, indent=2))
