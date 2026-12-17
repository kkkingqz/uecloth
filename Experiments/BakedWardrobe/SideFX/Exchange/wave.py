"""Embedded Python SOP. Positions in metres, Y up, two distinct UV islands."""

import math

import hou

geo = hou.pwd().geometry()
t = (hou.frame() - 1) / 99
tau = 2 * math.pi
uv = geo.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
for prim in geo.prims():
    right = sum(v.point().position()[0] for v in prim.vertices()) > 0
    for v in prim.vertices():
        x, _, z = v.point().position()
        u = x / 0.92 + 0.5
        v.setAttribValue(uv, (0.90 * u + (0.1 if right else 0.0), 0.5 - z / 0.58, 0.0))
for point in geo.points():
    x, _, z = point.position()
    u, v = x / 0.92 + 0.5, z / 0.58 + 0.5
    phase = tau * (1.2 * u + 0.34 * v - 1.65 * t)
    w = (0.25 + 0.75 * u) * math.sin(phase)
    point.setPosition(
        (
            x + 0.127 + 0.025 * t * v,
            0.284 + 0.145 * w + 0.046 * t * u,
            z - 0.071 + 0.022 * u * math.cos(phase),
        )
    )
