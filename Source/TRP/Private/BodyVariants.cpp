// V01.2. Transient editor import only. No changes to the wardrobe or saved packages.
#if WITH_EDITOR
#include "CoreMinimal.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/Skeleton.h"
#include "Animation/MorphTarget.h"
#include "AssetCompilingManager.h"
#include "BoneContainer.h"
#include "Components/SkeletalMeshComponent.h"
#include "Materials/Material.h"
#include "MeshDescription.h"
#include "Misc/FileHelper.h"
#include "Rendering/SkeletalMeshModel.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkinWeightVertexBuffer.h"
#include "SkeletalMeshAttributes.h"
#include "StaticToSkeletalMeshConverter.h"
#include "RetargetStudy.h"

namespace TRPBodyVariants
{
constexpr int32 Vertices=68558, Triangles=137100;
struct FShape
{
    TArray<FVector3f> Points;
    TArray<FTransform> Bind;
};
struct FInput
{
    int32 Slots=0;
    TArray<int32> Parent, Faces;
    TArray<FVector2f> UV;
    TArray<uint8> Indices;
    TArray<float> Weights;
    TArray<FString> Names;
    FShape Shapes[3]; // S, B, T
    template<typename T>
    bool Read(FArchive& In,TArray<T>& A,int32 N)
    {
        A.SetNumUninitialized(N);
        In.Serialize(A.GetData(),N*sizeof(T));
        return !In.IsError();
    }
    bool ReadShape(FArchive& In,FShape& Shape)
    {
        Shape.Bind.Reset();
        if (!Read(In,Shape.Points,Vertices)) return false;
        for (int32 I=0;I<Names.Num();++I)
        {
            FMatrix M;
            In.Serialize(&M.M[0][0],sizeof(double)*16);
            if (In.IsError() || Parent[I]>=I || Parent[I]<(I==0?-1:0)) return false;
            FTransform T(M);
            if (!T.IsValid()) return false;
            Shape.Bind.Add(T);
        }
        for (const auto& V:Shape.Points) if (V.ContainsNaN()) return false;
        return true;
    }
    bool Load(const FString& Path, bool Batch)
    {
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*(Path/TEXT("input.bin"))));
        if (!File || !FFileHelper::LoadFileToStringArray(Names,*(Path/TEXT("bones.txt")))) return false;
        const int32 Bones=Names.Num();
        if (Bones!=104 && Bones!=163) return false;
        // Both Anny and MakeHuman without facial bones have 104 joints.
        const bool HasBreasts=Names.Contains(TEXT("breast.L")) && Names.Contains(TEXT("breast.R"));
        Slots=Bones==163 ? 14 : (HasBreasts ? 13 : 11);
        if (!Read(*File,Parent,Bones) || !Read(*File,Faces,3*Triangles) ||
            !Read(*File,UV,3*Triangles) || !Read(*File,Indices,Vertices*Slots) ||
            !Read(*File,Weights,Vertices*Slots)) return false;
        if (!Batch)
            for (auto& Shape:Shapes)
                if (!ReadShape(*File,Shape)) return false;
        for (int32 I:Faces) if (I<0 || I>=Vertices) return false;
        for (int32 I=0;I<Indices.Num();++I)
            if (Indices[I]>=Bones || !(Weights[I]>=0 && Weights[I]<=1)) return false;
        return File->AtEnd();
    }
};

static bool Build(const FInput& Data, int32 ShapeIndex, bool Shared, const FString& Path)
{
    const auto& Shape=Data.Shapes[ShapeIndex];
    const int32 Bones=Data.Names.Num(), Slots=Data.Slots;
    const double Start=FPlatformTime::Seconds();
    FReferenceSkeleton Ref;
    FMeshDescription Desc;
    FSkeletalMeshAttributes Attr(Desc);
    Attr.Register();
    {
        FReferenceSkeletonModifier Modifier(Ref,nullptr);
        for (int32 I=0;I<Bones;++I)
        {
            const FName Name(*Data.Names[I]);
            Modifier.Add(FMeshBoneInfo(Name,Data.Names[I],Data.Parent[I]),Shape.Bind[I]);
            const FBoneID Bone=Attr.CreateBone();
            Attr.GetBoneNames().Set(Bone,Name);
            Attr.GetBoneParentIndices().Set(Bone,Data.Parent[I]);
            Attr.GetBonePoses().Set(Bone,Shape.Bind[I]);
        }
    }
    auto Positions=Attr.GetVertexPositions();
    auto Skin=Attr.GetVertexSkinWeights();
    auto Tex=Attr.GetVertexInstanceUVs();
    Tex.SetNumChannels(1);
    Desc.ReserveNewVertices(Vertices);
    Desc.ReserveNewVertexInstances(Triangles*3);
    Desc.ReserveNewTriangles(Triangles);
    TArray<UE::AnimationCore::FBoneWeight> Weights;
    for (int32 I=0;I<Vertices;++I)
    {
        const FVertexID V=Desc.CreateVertex();
        Positions[V]=Shape.Points[I];
        Weights.Reset();
        for (int32 K=I*Slots;K<(I+1)*Slots;++K)
            if (Data.Weights[K]>0) Weights.Emplace(Data.Indices[K],Data.Weights[K]);
        if (Weights.IsEmpty()) return false;
        Skin.Set(V,Weights);
    }
    const FName MorphNames[]={NAME_None,TEXT("BodyB"),TEXT("BodyT")};
    if (Shared)
        for (int32 J=1;J<3;++J)
        {
            if (!Attr.RegisterMorphTargetAttribute(MorphNames[J],false)) return false;
            auto Deltas=Attr.GetVertexMorphPositionDelta(MorphNames[J]);
            for (int32 I=0;I<Vertices;++I)
                Deltas[FVertexID(I)]=Data.Shapes[J].Points[I]-Shape.Points[I];
        }
    const FPolygonGroupID Group=Desc.CreatePolygonGroup();
    Attr.GetPolygonGroupMaterialSlotNames()[Group]=TEXT("Body");
    for (int32 I=0;I<Data.Faces.Num();I+=3)
    {
        FVertexInstanceID Corners[3];
        for (int32 K=0;K<3;++K)
        {
            Corners[K]=Desc.CreateVertexInstance(FVertexID(Data.Faces[I+K]));
            Tex.Set(Corners[K],0,Data.UV[I+K]);
        }
        Desc.CreateTriangle(Group,Corners);
    }
    const double Prepared=FPlatformTime::Seconds();
    auto* Mesh=NewObject<USkeletalMesh>(GetTransientPackage(),NAME_None,RF_Transient);
    TArray<FSkeletalMaterial> Materials;
    Materials.Emplace(UMaterial::GetDefaultMaterial(MD_Surface),true,false,TEXT("Body"),TEXT("Body"));
    FStaticToSkeletalMeshConverter::FInitializationParams Params;
    Params.bRecomputeNormals=true;
    Params.Materials=Materials;
    TArray<const FMeshDescription*> Descs{&Desc};
    if (!FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(Mesh,Descs,Ref,Params))
        return false;
    FAssetCompilingManager::Get().FinishAllCompilation();
    auto* Skeleton=NewObject<USkeleton>(GetTransientPackage(),NAME_None,RF_Transient);
    if (!Skeleton->MergeAllBonesToBoneTree(Mesh,false)) return false;
    Mesh->SetSkeleton(Skeleton);
    if (Skeleton->GetReferenceSkeleton().GetNum()!=Bones) return false;
    for (int32 I=0;I<Bones;++I)
        if (Mesh->GetRefSkeleton().GetBoneName(I)!=FName(*Data.Names[I]) ||
            Mesh->GetRefSkeleton().GetParentIndex(I)!=Data.Parent[I]) return false;
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPProfileWeights16")))
    {
        FSkeletalMeshLODInfo* Info=Mesh->GetLODInfo(0);
        if (!Info) return false;
        Info->BuildSettings.bUseHighPrecisionSkinWeights=true;
        Mesh->Build();
        FAssetCompilingManager::Get().FinishAllCompilation();
    }
    const double Built=FPlatformTime::Seconds();
    const auto* Render=Mesh->GetResourceForRendering();
    if (!Render || Render->LODRenderData.IsEmpty()) return false;
    const auto& LOD=Render->LODRenderData[0];
    const auto& Ids=Mesh->GetImportedModel()->LODModels[0].MeshToImportVertexMap;
    const auto* Buffer=LOD.GetSkinWeightVertexBuffer();
    const int32 Count=Ids.Num();
    if (!Buffer) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_PROFILE_WEIGHT_BITS=%d"),Buffer->Use16BitBoneWeight()?16:8);
    const int32 Max=Buffer->GetMaxBoneInfluences();
    UE_LOG(LogTemp,Display,TEXT("TRP_VARIANT shared=%d shape=%d count=%d bones=%d influences=%d morphs=%d prep_ms=%.3f build_ms=%.3f bytes=%llu"),
        int32(Shared),ShapeIndex,Count,Mesh->GetRefSkeleton().GetNum(),Max,Mesh->GetMorphTargets().Num(),
        (Prepared-Start)*1000.,(Built-Prepared)*1000.,uint64(Mesh->GetResourceSizeBytes(EResourceSizeMode::Exclusive)));
    if (Count!=int32(LOD.GetNumVertices()) || Count<Vertices || Max<1 || Max>32) return false;
    TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*Path));
    if (!Out) return false;
    const auto Write=[&](const auto& A){ Out->Serialize((void*)A.GetData(),A.Num()*sizeof(A[0])); };
    TArray<int32> Header{Count,Max,int32(LOD.GetTotalFaces())};
    Write(Header);
    Write(Ids);
    TArray<FVector3f> Base;
    TArray<uint16> Influences;
    for (const auto& Section:LOD.RenderSections)
        for (uint32 I=Section.BaseVertexIndex;I<Section.BaseVertexIndex+Section.NumVertices;++I)
        {
            if (int32(I)!=Base.Num()) return false;
            Base.Add(LOD.StaticVertexBuffers.PositionVertexBuffer.VertexPosition(I));
            for (int32 K=0;K<Max;++K)
            {
                const uint16 Weight=Buffer->GetBoneWeight(I,K);
                Influences.Add(Weight?Section.BoneMap[Buffer->GetBoneIndex(I,K)]:0);
                Influences.Add(Weight);
            }
        }
    Write(Base);
    Write(Influences);
    auto* Component=NewObject<USkeletalMeshComponent>();
    Component->SetSkeletalMeshAsset(Mesh);
    const auto WriteBind=[&](const TArray<FTransform>& Transforms,const TArray<FMatrix44f>& Inverse)
    {
        if (Transforms.Num()!=Bones || Inverse.Num()!=Bones) return false;
        TArray<FMatrix44f> Local;
        for (const FTransform& T:Transforms) Local.Add(FMatrix44f(T.ToMatrixWithScale()));
        Write(Local);
        Write(Inverse);
        return true;
    };
    if (!WriteBind(Mesh->GetRefSkeleton().GetRefBonePose(),Mesh->GetRefBasesInvMatrix())) return false;
    const FString Track=FPaths::GetPath(FPaths::GetPath(Path))/TEXT("motion.bin");
    if (!Shared && FParse::Param(FCommandLine::Get(),TEXT("TRPRetarget")))
    {
        TUniquePtr<FArchive> Snapshot(IFileManager::Get().CreateFileWriter(*(Path+TEXT(".skinned"))));
        if (!Snapshot) return false;
        auto Sample=[&](TArray<FMatrix44f>& Pose)
        {
            TArray<FVector3f> Points;
            USkinnedMeshComponent::ComputeSkinnedPositions(Component,Points,Pose,LOD,*Buffer);
            if (Points.Num()!=Count) return false;
            Snapshot->Serialize(Points.GetData(),Count*sizeof(FVector3f));
            return !Snapshot->IsError();
        };
        if (!TRPRetarget::Study(Track,Path+TEXT(".motion"),Data.Names,Data.Parent,
                                 Mesh->GetRefSkeleton(),Sample) || !Snapshot->Close()) return false;
    }
    if (!Shared && IFileManager::Get().FileExists(*(Path+TEXT(".poses"))))
    {
        // Cross-check the external playback against UE's CPU skinning at every clip peak.
        TUniquePtr<FArchive> Poses(IFileManager::Get().CreateFileReader(*(Path+TEXT(".poses"))));
        TUniquePtr<FArchive> Snapshot(IFileManager::Get().CreateFileWriter(*(Path+TEXT(".native"))));
        if (!Poses || !Snapshot || Poses->TotalSize()!=11*Bones*sizeof(FMatrix44f)) return false;
        TArray<FMatrix44f> Pose;
        TArray<FVector3f> Points;
        Pose.SetNumUninitialized(Bones);
        for (int32 Index=0;Index<11;++Index)
        {
            Poses->Serialize(Pose.GetData(),Bones*sizeof(FMatrix44f));
            if (Poses->IsError()) return false;
            USkinnedMeshComponent::ComputeSkinnedPositions(Component,Points,Pose,LOD,*Buffer);
            if (Points.Num()!=Count) return false;
            Snapshot->Serialize(Points.GetData(),Count*sizeof(FVector3f));
        }
        if (!Snapshot->Close()) return false;
    }
    if (Shared)
        for (int32 J=1;J<3;++J)
        {
            auto* Morph=Mesh->FindMorphTarget(MorphNames[J]);
            if (!Morph) return false;
            TArray<FVector3f> Delta;
            Delta.Init(FVector3f::ZeroVector,Count);
            for (const auto& D:Morph->GetMorphTargetDeltas(0))
            {
                if (!Delta.IsValidIndex(D.SourceIdx)) return false;
                Delta[D.SourceIdx]=D.PositionDelta;
            }
            Write(Delta);
            Component->SetMorphTarget(MorphNames[J],1.f);
            if (Component->GetMorphTarget(MorphNames[J])!=1.f) return false;
            const double T=FPlatformTime::Seconds();
            Component->SetRefPoseOverride(Data.Shapes[J].Bind);
            const double Milliseconds=(FPlatformTime::Seconds()-T)*1000.;
            const auto& Override=Component->GetRefPoseOverride();
            if (!Override || !WriteBind(Override->RefBonePoses,Override->RefBasesInvMatrix)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_VARIANT_OVERRIDE shape=%d deltas=%d ms=%.4f"),J,
                Morph->GetMorphTargetDeltas(0).Num(),Milliseconds);
            Component->ClearRefPoseOverride();
            Component->SetMorphTarget(MorphNames[J],0.f);
        }
    return Out->Close();
}

bool Run(const FString& Path)
{
    FInput Data;
    // V01.4. Common LOD0 topology plus independent rest positions and bind poses.
    const FString List=Path/TEXT("profiles.txt");
    const bool Batch=IFileManager::Get().FileExists(*List);
    if (!Data.Load(Path,Batch)) return false;
    if (Batch)
    {
        TArray<FString> Profiles;
        if (!FFileHelper::LoadFileToStringArray(Profiles,*List) || Profiles.IsEmpty()) return false;
        for (const FString& Name:Profiles)
        {
            if (Name.IsEmpty()) return false;
            for (TCHAR Ch:Name)
                if (!FChar::IsAlnum(Ch) && Ch!=TEXT('_')) return false;
            const FString Dir=Path/Name;
            TUniquePtr<FArchive> Body(IFileManager::Get().CreateFileReader(*(Dir/TEXT("body.bin"))));
            if (!Body || !Data.ReadShape(*Body,Data.Shapes[0]) || !Body->AtEnd()) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_PROFILE name=%s"),*Name);
            if (!Build(Data,0,false,Dir/TEXT("mesh.bin"))) return false;
        }
        return true;
    }
    for (int32 I=0;I<3;++I)
        if (!Build(Data,I,false,Path/FString::Printf(TEXT("mesh%d.bin"),I))) return false;
    return Build(Data,0,true,Path/TEXT("shared.bin"));
}
}
#endif
