"""Новая фигура Anny в системе координат расчётной поверхности 2403."""
import importlib.util
import json
import os
from pathlib import Path
import sys

import numpy as np
import torch
import anny
from anny.shape_distribution import SimpleShapeDistribution
from scipy.sparse import csr_matrix

lab = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(lab / name) for name in ('ProfileTransfer', 'Body', 'MetaHumanHead')]
# generate.py есть и в Body, и в ProfileTransfer. Подбор формы берём явно из ProfileTransfer.
_spec = importlib.util.spec_from_file_location('profile_generate', lab / 'ProfileTransfer/generate.py')
generate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(generate)
import editor_input
import audit
import fit_mira
from profile_input import DEFAULT_MODEL, WAIST, head_options


def inputs(template, config=None):
    model = anny.Anny(**(config or DEFAULT_MODEL)).float()
    # Шаблон даёт только общие связи, UV, веса и оператор сглаживания.
    top = dict(np.load(template / 'S/topology.npz'))
    if len(model.bone_labels) != 104 or not {'breast.L', 'breast.R'} <= set(model.bone_labels):
        raise ValueError('Требуется MakeHuman 104 с костями груди')
    for name, actual in dict(labels=model.bone_labels, parents=model.bone_parents,
                             indices=model.vertex_bone_indices.numpy(), weights=model.vertex_bone_weights.numpy(),
                             faces=model.faces.numpy(), uv=model.texture_coordinates.numpy(),
                             uv_faces=model.face_texture_coordinate_indices.numpy()).items():
        np.testing.assert_array_equal(actual, top[name], err_msg=name)
    ref = dict(np.load(template / 'S/dense.npz'))
    if ref['weights'].shape != (68558, 13):
        raise ValueError('Несовместимые веса плотной сетки')
    with np.load(template / 'stencil.npz') as s:
        refine = csr_matrix((s['weight'], s['ids'], s['start']), shape=(68558, 13718))
    return model, top, ref, refine


@torch.no_grad()
def build(out, template, cut_cm=fit_mira.CUT_CM):
    torch.set_num_threads(2)
    profile = json.loads((out / 'request.json').read_text())
    key = profile.pop('id')
    profile.pop('skin_seed')
    head_args = head_options(profile)
    model, top, ref, refine = inputs(template, profile.get('model'))
    local = profile.get('local_changes_kwargs', profile.get('local_changes', {}))
    needed = set(local) | ({WAIST} if 'waist_mm' in profile else set())
    unknown = needed - set(model.local_change_labels)
    if unknown:
        raise ValueError(f'Неизвестные каналы Anny {sorted(unknown)}')
    age = None
    if 'morphological_age' in profile:
        age_map = SimpleShapeDistribution(model).morphological_age_mapping
        age = float(age_map.morphological_to_anny_age(torch.tensor([float(profile['morphological_age'])])))
        if not 0 <= age <= 1:
            grid = np.linspace(0, 120, 241)
            mapped = age_map.morphological_to_anny_age(torch.tensor(grid, dtype=torch.float32)).numpy()
            inside = grid[(mapped >= 0) & (mapped <= 1)]
            span = f'{inside.min():g}…{inside.max():g}' if len(inside) else 'нет'
            raise ValueError(f"Морфологический возраст {profile['morphological_age']} вне диапазона Anny: "
                             f'доступно {span} лет')
    folder = out / 'body' / key
    folder.mkdir(parents=True)
    neutral, tails, resolved, params, stats = generate.resolve_shape(
        model, anny.Anthropometry(model), age, profile, top, ref, refine)
    if 'model' in profile:
        params = dict(model=profile['model'], **params)
    for name, values in [('profile', resolved), ('parameters', params)]:
        (folder / f'{name}.json').write_text(json.dumps(values, ensure_ascii=False, indent=2) + '\n')
    ends = dict(heads=neutral['bone_heads_cm'], tails=tails)
    dense = dict(ref, vertices_cm=refine @ neutral['vertices_cm'])
    for name, values in [('topology', top), ('neutral', neutral), ('bone_ends_cm', ends), ('dense', dense)]:
        np.savez_compressed(folder / f'{name}.npz', **values)
    _, bind = audit.rig(key, top, neutral, ends, folder)
    mesh = audit.geometry(key, 'dense', dense, ref, 104)
    editor_input.write(out / 'body', out / 'Editor', [key], poses=False)
    head = fit_mira.read_head(out / 'head.bin', cut_cm)
    scaling = {}
    placement = fit_mira.place(dense, np.load(folder / 'bind_cm.npz'), head[0], cut_cm,
                               head=head, report=scaling, **head_args)
    neck_mapping = None
    if os.getenv('TRP_EXTEND_UV') == '1':
        import neck as neck_mapping
    seam = fit_mira.fit(out, out / 'body', key, head, placement, neck_mapping=neck_mapping)
    seam['cut_cm'] = cut_cm
    seam['head_scale'] = scaling
    (out / 'fit.json').write_text(json.dumps({key: seam}, indent=2) + '\n')
    report = dict(anny=anny.__version__, rig='makehuman-noexpression', bones=104, version=2403,
                  measures=stats,
                  bind=bind, dense=mesh, fit=seam)
    (out / 'body.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    build(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else fit_mira.CUT_CM)
