"""Один материал показа для сваренной поверхности. Вторая пара UV кодирует часть."""
from pathlib import Path
import os
import unreal as ue

lib = ue.MaterialEditingLibrary
assets = ue.EditorAssetLibrary
tools = ue.AssetToolsHelpers.get_asset_tools()
folder = '/Game/TRPGenerated/MetaHuman/Anny'
variant = os.getenv('TRP_MIRA_VARIANT')
if variant:
    if not variant.replace('_', '').isalnum():
        raise ValueError('Некорректное имя варианта')
    folder += '/Generated/' + variant
root = Path(os.environ['TRP_MIRA_DATA'])
face = os.getenv('TRP_FACE_NAME', 'Mira') if variant else 'Mira'
if not face.isascii() or not face.replace('_', '').isalnum():
    raise ValueError(face)
name = 'M_Anny' + face
if assets.does_asset_exist(folder + '/' + name):
    mat = assets.load_asset(folder + '/' + name)
    assert assets.get_metadata_tag(mat, 'TRPGenerator') == 'Anny' + face
    lib.delete_all_material_expressions(mat)
else:
    mat = tools.create_asset(name, folder, ue.Material, ue.MaterialFactoryNew())
assets.set_metadata_tag(mat, 'TRPGenerator', 'Anny' + face)
mat.set_editor_property('shading_model', ue.MaterialShadingModel.MSM_UNLIT)


def node(cls, x, y, **args):
    expr = lib.create_material_expression(mat, cls, x, y)
    for key, value in args.items():
        expr.set_editor_property(key, value)
    return expr


inputs = {}
for i, (key, basename) in enumerate([
        ('Skin', 'Anny_Body_BaseColor'), ('Detail', 'Anny_Body_Normal_DX'),
        ('Rough', 'Anny_Body_Roughness'), ('Face', face + '_Color'), ('Micro', face + '_Normal')]):
    task = ue.AssetImportTask()
    for k, v in dict(filename=str(root / (basename + '.png')), destination_path=folder,
                     automated=True, replace_existing=True, save=False).items():
        task.set_editor_property(k, v)
    tools.import_asset_tasks([task])
    tex = assets.load_asset(folder + '/' + basename)
    assert tex.blueprint_get_size_x() == tex.blueprint_get_size_y() == 4096
    color = key in ('Skin', 'Face')
    tex.set_editor_property('compression_settings', ue.TextureCompressionSettings.TC_DEFAULT if color
                            else ue.TextureCompressionSettings.TC_MASKS)
    tex.set_editor_property('srgb', color)
    assert assets.save_loaded_asset(tex, only_if_is_dirty=False)
    inputs[key] = node(ue.MaterialExpressionTextureSample, -960, i*250, texture=tex,
                       sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR if color
                       else ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
face_uv = node(ue.MaterialExpressionTextureCoordinate, -1220, 900, coordinate_index=2)
for key in ('Face', 'Micro'):
    assert lib.connect_material_expressions(face_uv, '', inputs[key], 'Coordinates')
inputs['N'] = node(ue.MaterialExpressionPixelNormalWS, -720, -400)
inputs['Pos'] = node(ue.MaterialExpressionWorldPosition, -720, -270)
inputs['UV'] = node(ue.MaterialExpressionTextureCoordinate, -720, -120)
inputs['Part'] = node(ue.MaterialExpressionTextureCoordinate, -720, 20, coordinate_index=1)
# Та же схема освещения, что и у ткани V09.4. Касательные считаются по текущей сетке.
code = """
float3 n = normalize(N);
float3 a = cross(ddy(Pos), n), b = cross(n, ddx(Pos));
float3 u = a*ddx(UV.x) + b*ddy(UV.x), v = a*ddx(UV.y) + b*ddy(UV.y);
float s = rsqrt(max(1e-15, max(dot(u,u),dot(v,v))));
"""
# У новых поверхностей обе развёртки продолжаются на всю полосу шеи.
if os.getenv('TRP_EXTEND_UV') == '1':
    inputs['FaceUV'] = face_uv
    code += """
float w = smoothstep(0.,1.,Part.x);
float3 base = lerp(Skin.rgb, Face.rgb, w);
float rough = lerp(Rough.r, .51, w);
float3 hu = a*ddx(FaceUV.x) + b*ddy(FaceUV.x), hv = a*ddx(FaceUV.y) + b*ddy(FaceUV.y);
float hs = rsqrt(max(1e-15, max(dot(hu,hu),dot(hv,hv))));
if (Part.x < 1.5) {
    float3 bodyN = 2.*Detail.rgb-1., headN = 2.*Micro.rgb-1.;
    float3 bodyWorld = n*bodyN.z + s*(u*bodyN.x+v*bodyN.y);
    float3 headWorld = n*headN.z + hs*(hu*headN.x+hv*headN.y);
    n = normalize(lerp(bodyWorld,headWorld,w));
"""
else:
    code += """float3 base = lerp(Skin.rgb, Face.rgb, saturate(Part.x));
float rough = lerp(Rough.r, .51, saturate(Part.x));
if (Part.x < 1.5) {
    float3 nm = 2.*(Part.x < .5 ? Detail.rgb : Micro.rgb)-1.;
    n = normalize(n*nm.z+(1.-Part.y)*s*(u*nm.x+v*nm.y));
"""
code += """} else if (Part.x < 2.5) {
    base = float3(.54,.48,.39);
} else {
    float2 q = UV - .5;
    float r = length(q);
    float rays = sin(atan2(q.y,q.x)*67.+sin(r*75.));
    float3 iris = float3(.104,.067,.031)*(.9+.2*rays);
    base = lerp(.007,iris,smoothstep(.046,.052,r));
    base *= 1.-.6*smoothstep(.116,.141,r);
    base = lerp(base,float3(.64,.59,.53),smoothstep(.14,.15,r));
    base += .65*(1.-smoothstep(.009,.021,length(q-float2(-.046,-.054))));
    rough = .19;
}
float key = saturate(dot(n.yxz,float3(-.55,-.45,.70)));
float rim = saturate(dot(n.yxz,float3(.84,.25,.48)));
return base*(.30+.78*key+1.3*rim*rim*rim)+.11*(1.-rough)*pow(key,lerp(80.,9.,rough));
"""
pins = []
for key in inputs:
    pin = ue.CustomInput()
    pin.set_editor_property('input_name', key)
    pins.append(pin)
shader = node(ue.MaterialExpressionCustom, -260, 0, code=code, inputs=pins,
              output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3)
for key, value in inputs.items():
    assert lib.connect_material_expressions(value, '', shader, key)
assert lib.connect_material_property(shader, '', ue.MaterialProperty.MP_EMISSIVE_COLOR)
assert assets.save_loaded_asset(mat, only_if_is_dirty=False)
ue.log('TRP_MIRA_MATERIAL_SAVED')
