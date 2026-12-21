"""Independent material for the UE technical viewport. Keep M_SF7 unchanged."""
from pathlib import Path
import os
import unreal as ue

lib=ue.MaterialEditingLibrary
assets=ue.EditorAssetLibrary
tools=ue.AssetToolsHelpers.get_asset_tools()
folder='/Game/TRPGenerated/Fabric'
tiles=sorted((Path(os.environ['TRP_FABRICS'])/'packed').glob('*.png'))
assert len(tiles)==50
for path in tiles:
    task=ue.AssetImportTask()
    for k,v in dict(filename=str(path),destination_path=folder,automated=True,
                    replace_existing=True,save=False).items():
        task.set_editor_property(k,v)
    tools.import_asset_tasks([task])
    tex=assets.load_asset(folder+'/'+path.stem)
    tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_MASKS)
    tex.set_editor_property('srgb',False)
    assert assets.save_loaded_asset(tex,only_if_is_dirty=False)
name='M_TRPFabric'
if assets.does_asset_exist(folder+'/'+name):
    mat=assets.load_asset(folder+'/'+name)
    assert assets.get_metadata_tag(mat,'TRPGenerator')=='V09.4'
    lib.delete_all_material_expressions(mat)
else:
    mat=tools.create_asset(name,folder,ue.Material,ue.MaterialFactoryNew())
assets.set_metadata_tag(mat,'TRPGenerator','V09.4')
mat.set_editor_property('shading_model',ue.MaterialShadingModel.MSM_UNLIT)
mat.set_editor_property('two_sided',True)
mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_MASKED)
def make(cls,x,y,**kw):
    src=lib.create_material_expression(mat,cls,x,y)
    for k,v in kw.items():
        src.set_editor_property(k,v)
    return src

uv=make(ue.MaterialExpressionTextureCoordinate,-1180,-100)
repeat=make(ue.MaterialExpressionScalarParameter,-1180,60,parameter_name='RepeatPerM',default_value=20.)
coord=make(ue.MaterialExpressionMultiply,-960,-100)
link=lib.connect_material_expressions
assert link(uv,'',coord,'A') and link(repeat,'',coord,'B')
inputs={}
for i,key in enumerate(['Mask','Weave']):
    sampler=make(ue.MaterialExpressionTextureSampleParameter2D,-710,-500+i*300,
                 parameter_name=key,texture=assets.load_asset(folder+'/'+key+'_rib'),
                 sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
    assert link(coord,'',sampler,'Coordinates')
    inputs[key]=sampler
inputs['FabricColor']=make(ue.MaterialExpressionVectorParameter,-710,150,parameter_name='FabricColor',
                           default_value=ue.LinearColor(.5,.3,.2,1.))
inputs['N']=make(ue.MaterialExpressionPixelNormalWS,-710,350)
inputs['Pos']=make(ue.MaterialExpressionWorldPosition,-710,475)
inputs['UV']=coord
inputs['Heat']=make(ue.MaterialExpressionVertexColor,-890,510)
inputs['ShowHeat']=make(ue.MaterialExpressionScalarParameter,-710,810,parameter_name='ShowHeat',default_value=0.)
inputs['Fuzz']=make(ue.MaterialExpressionScalarParameter,-710,615,parameter_name='Fuzz',default_value=.4)
# Derive the tangent frame from the moving pattern. Neutral lighting matches M_SF7.
code="""
if (ShowHeat > .5) return Heat;
float3 n=normalize(N);
float3 a=cross(ddy(Pos),n), b=cross(n,ddx(Pos));
float3 u=a*ddx(UV.x)+b*ddy(UV.x), v=a*ddx(UV.y)+b*ddy(UV.y);
float s=rsqrt(max(1e-15,max(dot(u,u),dot(v,v))));
float3 nm=Weave*2.-1.;
n=normalize(n*nm.z+s*(u*nm.x+v*nm.y)).yxz;
float key=saturate(dot(n,float3(-.55,-.45,.70)));
float rim=saturate(dot(n,float3(.84,.25,.48)));
float3 dye=FabricColor*(2.*Mask.r);
float sheen=pow(rim,3.)*Fuzz*.22;
float spec=pow(key,lerp(80.,9.,Mask.g))*(1.-Mask.g)*.18;
return Mask.b*(dye*(.30+.78*key+1.3*rim*rim*rim)+sheen*sqrt(dye)+spec);
"""
pins=[]
for key in inputs:
    pin=ue.CustomInput()
    pin.set_editor_property('input_name',key)
    pins.append(pin)
node=make(ue.MaterialExpressionCustom,-280,-100,code=code,inputs=pins,
          output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3)
for key,src in inputs.items():
    assert link(src,'',node,key)
assert lib.connect_material_property(node,'',ue.MaterialProperty.MP_EMISSIVE_COLOR)
assert lib.connect_material_property(inputs['Weave'],'A',ue.MaterialProperty.MP_OPACITY_MASK)
assert assets.save_loaded_asset(mat,only_if_is_dirty=False)
ue.log('TRP_FABRIC_SAVED')
