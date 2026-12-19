"""Generate the opaque two-sided technical material for the SF7 preview."""

import unreal as ue

lib = ue.MaterialEditingLibrary
path = "/Game/TRPGenerated/M_SF7"
if ue.EditorAssetLibrary.does_asset_exist(path):
    mat = ue.load_asset(path)
    if (
        not isinstance(mat, ue.Material)
        or ue.EditorAssetLibrary.get_metadata_tag(mat, "TRPGenerator") != "SF7"
    ):
        raise RuntimeError("Not an SF7 generated material")
    lib.delete_all_material_expressions(mat)
else:
    mat = ue.AssetToolsHelpers.get_asset_tools().create_asset(
        "M_SF7", "/Game/TRPGenerated", ue.Material, ue.MaterialFactoryNew()
    )
ue.EditorAssetLibrary.set_metadata_tag(mat, "TRPGenerator", "SF7")
mat.set_editor_property("shading_model", ue.MaterialShadingModel.MSM_UNLIT)
mat.set_editor_property("two_sided", True)
node = lib.create_material_expression(mat, ue.MaterialExpressionCustom, -310, -140)
node.set_editor_property("output_type", ue.CustomMaterialOutputType.CMOT_FLOAT3)
node.set_editor_property(
    "code",
    """
// Blender technical_view.surface. Units in pattern coordinates are metres.
float3 n = normalize(N.yxz);
float3 rgb = float3(.055,.187,.28);
float u = P.x, z = P.y;
if (Type.x > .5) {
    rgb = ClothColor;
    if(abs(z-.945)<.005 || abs(z-.959)<.003) rgb=float3(1,.71,.35);
} else {
    if (z >= .457) rgb=float3(.53,.66,.74);
    else if(min(abs(sin(z*62.83185)),abs(sin(u*62.83185)))<.066) rgb=float3(.15,.42,.51);
    if(abs(z-.113)<.0032 || abs(z-.414)<.0032) rgb=float3(.28,.78,.77);
}
if(Grid > 1.5 && Type.x > .5) {
    rgb=Type.y < .5 ? float3(.12,.42,1.) :
        (Type.y < 1.5 ? float3(1.,.62,.065) : float3(.055,.83,.48));
}
if(Grid > .5 && Grid < 1.5) {
    float2 q=frac(Tex*10.);
    rgb=lerp(float3(.065,.14,.2),float3(.32,.8,.7),fmod(abs(floor(Tex.x*10.)+floor(Tex.y*10.)),2.));
    if (min(q.x,q.y)<.035) rgb=1.;
}
float key=max(0.,dot(n,float3(-.55,-.45,.70)));
float rim=max(0.,dot(n,float3(.84,.25,.48)));
return rgb * (.30+.78*key+1.30*rim*rim*rim);
""",
)
inputs = []
sources = []
for i, name in enumerate(["Tex", "P", "Type", "N", "Grid", "ClothColor"]):
    spec = ue.CustomInput()
    spec.set_editor_property("input_name", name)
    inputs.append(spec)
    cls = [ue.MaterialExpressionTextureCoordinate] * 3 + [
        ue.MaterialExpressionPixelNormalWS,
        ue.MaterialExpressionScalarParameter,
        ue.MaterialExpressionVectorParameter,
    ]
    src = lib.create_material_expression(mat, cls[i], -700, -440 + i * 130)
    if i < 3:
        src.set_editor_property("coordinate_index", i)
    if i > 3:
        src.set_editor_property("parameter_name", name)
    if i == 5:
        src.set_editor_property("default_value", ue.LinearColor(0.11, 0.41, 0.91, 1.0))
    sources.append((src, name))
node.set_editor_property("inputs", inputs)
for src, name in sources:
    if not lib.connect_material_expressions(src, "", node, name):
        raise RuntimeError("missing " + name)
if not lib.connect_material_property(node, "", ue.MaterialProperty.MP_EMISSIVE_COLOR):
    raise RuntimeError("missing output")
if not ue.EditorAssetLibrary.save_loaded_asset(mat, only_if_is_dirty=False):
    raise RuntimeError("save failed")
ue.log("TRP_SF7_MATERIAL_SAVED")
