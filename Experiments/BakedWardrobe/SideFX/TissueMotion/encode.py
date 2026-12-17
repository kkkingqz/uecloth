"""Assemble rendered measurement frames in Blender VSE, preserving RGB display values."""

import sys
from pathlib import Path

import bpy

root = Path.cwd()
files = sorted((root / sys.argv[-1]).glob("?????.png"))
assert [int(f.stem) for f in files] == list(range(1, len(files) + 1))
s = bpy.context.scene
s.render.resolution_x = 1440
s.render.resolution_y = 864
s.render.resolution_percentage = 100
s.render.fps = 30
s.frame_start = 1
s.frame_end = len(files)
seq = s.sequence_editor_create()
strip = seq.strips.new_image("SF7", str(files[0]), channel=1, frame_start=1)
for f in files[1:]:
    strip.elements.append(f.name)
strip.frame_final_duration = len(files)
s.view_settings.view_transform = "Standard"
s.render.image_settings.media_type = "VIDEO"
s.render.image_settings.file_format = "FFMPEG"
s.render.ffmpeg.format = "MPEG4"
s.render.ffmpeg.codec = "H264"
s.render.ffmpeg.constant_rate_factor = "HIGH"
s.render.filepath = str(root / (sys.argv[-1] + ".mp4"))
bpy.ops.render.render(animation=True)
clip = bpy.data.movieclips.load(s.render.filepath)
assert (clip.frame_duration, clip.fps, tuple(clip.size)) == (len(files), 30, (1440, 864))
print("validated", len(files), "frames")
