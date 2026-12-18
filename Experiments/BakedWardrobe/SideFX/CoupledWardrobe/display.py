"""Presentation only. Both views share the complete, unmodified Vellum outputs."""

import os
from pathlib import Path

import numpy as np


class View:
    def __init__(self, case, track, garment, frames):
        self.tee = case == "tee"
        self.count = len(frames)
        assert case in ("tee", "skirt") and self.count == len(track["m"])
        assert self.count == (271 if self.tee else 437)
        self.seen = np.zeros(self.count, bool)
        self.title = "Tee-A01    /    Подъём рук" if self.tee else "Юбка    /    Свободный пояс"
        self.title += "    /    Контакт с телом"
        fabric = frames[:, int(garment["n"]) :]
        assert fabric.shape[1:] == garment["rest"].shape
        if self.tee:
            self.phases = [
                (76, "Стойка"),
                (130, "Подъём рук"),
                (171, "Удержание"),
                (226, "Опускание рук"),
                (271, "Остановка"),
            ]
            pat = np.load(Path(os.environ["P0"]) / "patterns/G1.npz")
            np.testing.assert_array_equal(garment["f"], pat["faces"])
            f = pat["faces"]
            edges = np.sort(np.stack([f, np.roll(f, 1, 1)], 2).reshape(-1, 2), 1)
            e, n = np.unique(edges, axis=0, return_counts=True)
            rim = np.unique(e[n == 1])
            x, y, z = pat["form_cm"].T
            hem = rim[z[rim] < 20]
            assert len(hem) == 64
            self.pattern = np.c_[x / 25, y / 25, (z - z.min()) / np.ptp(z)]
            move = (fabric[:, :, 2] - fabric[60, :, 2]) * 1000
            self.front = np.median(move[:, hem[y[hem] < -9]], axis=1)
            self.back = np.median(move[:, hem[y[hem] > 0]], axis=1)
        else:
            self.phases = [(121, "Стойка"), (261, "Приседания"), (367, "Развороты"), (437, "Остановка")]
            z = fabric[:, :, 2] * 1000 - track["m"][:, 0, 2, 3, None] * 10
            self.belt = z[:, :104].mean(1) - 110
            self.front = z[:, -26] - z[120, -26]

    def text(self, k):
        self.seen[k] = True
        phase = next(label for end, label in self.phases if k < end)
        if self.tee:
            info = f"Низ футболки     /     Спереди {self.front[k]:+.1f} мм     /     Сзади {self.back[k]:+.1f} мм"
        else:
            info = f"Пояс {self.belt[k]:+.1f} мм     /     Подол спереди {self.front[k]:+.1f} мм"
        return phase, info.replace(".", ",")
