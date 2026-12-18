"""One physical change per run. Columns are log10 membrane stiffness, support travel multiplier,
log10 pressure stiffness, inertial gain, damping after a stop and the knee correction switch.
"""

CASES = {
    "main": (1, 1, 9, 9, 0.06, 1),
    "stiff": (3, 1, 9, 9, 0.06, 1),
    "firm": (1, 0.4, 9, 9, 0.06, 1),
    "compress": (1, 1, -3, 9, 0.06, 1),
    "natural": (1, 1, 9, 1, 0.06, 1),
    "long": (1, 1, 9, 9, 0, 1),
    "gated": (1, 1, 9, 9, 0.06, 0),
}
