"""Profile ten unmodified settling intervals or a shorter contact loop, in an isolated subdirectory."""
import sys
import time
from pathlib import Path

from experiment_dense import Dense, hou, run


class Profile(Dense):
    def animate(self, inputs, settings, ids, t, x, fixed):
        if sys.argv[1] == "fewer":
            settings.update(collisionsiter=2, postcollisioniter=0)
        return super().animate(inputs, settings, ids, t, x, fixed)

    def record(self, geo):
        super().record(geo)
        t = len(self.samples) - 1
        print("step", t, time.time(), time.process_time(), time.thread_time(), flush=True)
        if t == 2:
            self.prof = hou.perfMon.startProfile("highres", hou.PerfMonRecordOptions(thread_stats=True))
        if t == 12:
            self.prof.stop()
            self.prof.exportAsCSV(str(Path("profile.csv").absolute()))


if __name__ == "__main__":
    if sys.argv[1:] not in (["original"], ["fewer"]):
        raise SystemExit("profile_contacts.py original|fewer")
    task = Profile(1, 1, 9, 9, 0.06, 1)
    task.steps = 12
    run("strong_dense", task)
