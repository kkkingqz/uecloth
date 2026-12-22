#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Misc/FileHelper.h"
#include "Misc/ScopeExit.h"

namespace TRPMetaHuman
{
static USkeletalMesh* LoadHead()
{
    FString Asset = TEXT("/Game/TRPGenerated/MetaHuman/FullRig/MHC_Mira25_Head.MHC_Mira25_Head");
    FParse::Value(FCommandLine::Get(), TEXT("TRPHeadAsset="), Asset);
    return LoadObject<USkeletalMesh>(nullptr, *Asset);
}

bool Capture(const FString& Path)
{
    USkeletalMesh* Mesh = TRPMetaHuman::LoadHead();
    if (!Mesh || !Mesh->GetPostProcessAnimBlueprint() || !GWorld) return false;

    USkeletalMeshComponent* Face = NewObject<USkeletalMeshComponent>();
    Face->SetSkeletalMeshAsset(Mesh);
    Face->SetForcedLOD(1); // В API UE единица соответствует LOD 0.
    Face->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    Face->RegisterComponentWithWorld(GWorld);
    ON_SCOPE_EXIT { Face->UnregisterComponent(); };

    const FName Bones[] = {TEXT("FACIAL_L_LipCorner"), TEXT("FACIAL_R_LipCorner"),
        TEXT("FACIAL_L_EyelidUpperA"), TEXT("FACIAL_L_EyelidLowerA"), TEXT("FACIAL_C_Jaw"), TEXT("FACIAL_L_Eye")};
    for (FName Bone : Bones)
        if (Face->GetBoneIndex(Bone) == INDEX_NONE) return false;
    auto DistanceMM = [&](int32 I)
    {
        return 10.0 * FVector::Distance(Face->GetSocketLocation(Bones[I]), Face->GetSocketLocation(Bones[I+1]));
    };

    struct FClip { const TCHAR* Name; const TCHAR* Asset; };
    const FClip Clips[] = {
        {TEXT("Idle"), TEXT("Technical_Loops/Idle/mhc_mh001_fmn_f_idle")},
        {TEXT("HappyA"), TEXT("Expression_Loops/HappyA/mhc_mh002_fmn_f_facialloop_happy_f_s001")},
        {TEXT("FaceROM"), TEXT("Technical_Loops/FaceROM/mhc_mh001_fmn_rom_face")}
    };
    FString CSV = TEXT("clip,frame,time_s,lip_width_mm,left_lid_mm,jaw_to_left_eye_mm,max_abs_morph\n");
    bool bMoving = true;
    for (const FClip& Clip : Clips)
    {
        const FString Asset = FString(TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/")) + Clip.Asset;
        UAnimSequence* Anim = LoadObject<UAnimSequence>(nullptr, *Asset);
        if (!Anim || Anim->GetSkeleton() != Mesh->GetSkeleton()) return false;
        Face->PlayAnimation(Anim, false);
        Face->SetPlayRate(0.f);
        if (!Face->GetPostProcessInstance()) return false;
        const int32 Count = FMath::RoundToInt(Anim->GetPlayLength() * 60) + 1;
        double MinWidth = MAX_dbl, MaxWidth = 0;
        float MaxWeight = 0;
        const auto& LOD = Mesh->GetResourceForRendering()->LODRenderData[0];
        const auto& Positions = LOD.StaticVertexBuffers.PositionVertexBuffer;
        TArray<FMatrix44f> Matrices;
        TArray<int32> Neck;
        if (Anim && FString(Clip.Name) == TEXT("Idle"))
        {
            for (uint32 I = 0; I < Positions.GetNumVertices(); ++I)
                if (FMath::Abs(Positions.VertexPosition(I).Z - 146.5f) < 1.5f) Neck.Add(I);
        }
        float Drift = 0;
        for (int32 Frame = 0; Frame < Count; ++Frame)
        {
            const float Time = Frame / 60.f;
            Face->SetPosition(Time, false);
            Face->TickAnimation(1.f / 60, false);
            Face->RefreshBoneTransforms();
            if (!Neck.IsEmpty())
            {
                Face->CacheRefToLocalMatrices(Matrices);
                for (int32 I : Neck)
                {
                    auto X = Face->GetSkinnedVertexPosition(Face, I, LOD, *Face->GetSkinWeightBuffer(0), Matrices);
                    Drift = FMath::Max(Drift, FVector3f::Distance(X, Positions.VertexPosition(I)));
                }
            }
            float Peak = 0;
            for (float Weight : Face->MorphTargetWeights)
                Peak = FMath::Max(Peak, FMath::Abs(Weight));
            MaxWeight = FMath::Max(MaxWeight, Peak);
            const double Width = DistanceMM(0);
            MinWidth = FMath::Min(MinWidth, Width);
            MaxWidth = FMath::Max(MaxWidth, Width);
            CSV.Appendf(TEXT("%s,%d,%.6f,%.6f,%.6f,%.6f,%.6f\n"), Clip.Name, Frame, Time,
                Width, DistanceMM(2), DistanceMM(4), Peak);
        }
        UE_LOG(LogTemp, Display, TEXT("TRP_CLIP %s samples=%d lip_span_mm=%.4f morphs=%d"),
            Clip.Name, Count, MaxWidth - MinWidth, Mesh->GetMorphTargets().Num());
        if (!Neck.IsEmpty()) UE_LOG(LogTemp, Display, TEXT("TRP_IDLE_NECK vertices=%d drift_mm=%.6f"), Neck.Num(), Drift * 10);
        bMoving &= MaxWidth > MinWidth && MaxWeight > 0;
    }
    return FFileHelper::SaveStringToFile(CSV, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM) && bMoving;
}
}

// Геометрия именно того LOD, который воспроизводится в примерочной. Координаты UE, см.
bool TRPExportMira(const FString& Path)
{
    auto* Mesh = TRPMetaHuman::LoadHead();
    if (!Mesh || !Mesh->GetResourceForRendering()) return false;
    const auto& LOD = Mesh->GetResourceForRendering()->LODRenderData[0];
    const auto& Buffers = LOD.StaticVertexBuffers;
    const auto* Indices = LOD.MultiSizeIndexContainer.GetIndexBuffer();
    if (!Indices || !Buffers.StaticMeshVertexBuffer.GetNumTexCoords()) return false;
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*Path));
    if (!File) return false;
    int32 Count = LOD.GetNumVertices();
    *File << Count;
    for (int32 I = 0; I < Count; ++I)
    {
        FVector3f X = Buffers.PositionVertexBuffer.VertexPosition(I);
        FVector2f UV = Buffers.StaticMeshVertexBuffer.GetVertexUV(I, 0);
        *File << X << UV;
    }
    for (const auto& S : LOD.RenderSections)
    {
        int32 Id = S.MaterialIndex, Triangles = S.NumTriangles;
        *File << Id << Triangles;
        for (uint32 I = 0; I < S.NumTriangles * 3; ++I)
        {
            int32 V = Indices->Get(S.BaseIndex + I);
            *File << V;
        }
        UE_LOG(LogTemp, Display, TEXT("TRP_MIRA_SECTION %d %s triangles=%d"), Id,
            *Mesh->GetMaterials()[Id].MaterialSlotName.ToString(), Triangles);
    }
    return File->Close();
}

// Локальный парный клип Creator. Перед кадром 0 записана исходная поза скелета.
bool TRPExportBodyIdle(const FString& Path)
{
    auto* Mesh = LoadObject<USkeletalMesh>(nullptr,TEXT("/MetaHumanCharacter/Body/IdentityTemplate/SKM_Body"));
    auto* Clip = LoadObject<UAnimSequence>(nullptr,
        TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Technical_Loops/Idle/mhc_mh001_fmn_b_idle"));
    if (!Mesh || !Clip || Clip->GetSkeleton()!=Mesh->GetSkeleton() || !GWorld) return false;
#if WITH_EDITOR
    // При первом открытии сжатие идёт в фоне. Нельзя менять источник поз посреди цикла.
    Clip->WaitOnExistingCompression();
#endif
    auto* Body = NewObject<USkeletalMeshComponent>();
    Body->SetSkeletalMeshAsset(Mesh);
    Body->SetForcedLOD(1);
    Body->SetDisablePostProcessBlueprint(true);
    Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    Body->RegisterComponentWithWorld(GWorld);
    ON_SCOPE_EXIT { Body->UnregisterComponent(); };
    const auto& Ref = Mesh->GetRefSkeleton();
    TArray<FTransform> Bind = Ref.GetRefBonePose();
    TArray<FString> Names;
    for (int32 I=0; I<Bind.Num(); ++I)
    {
        Names.Add(Ref.GetBoneName(I).ToString());
        if (I>0) Bind[I] *= Bind[Ref.GetParentIndex(I)];
    }
    if (!FFileHelper::SaveStringArrayToFile(Names, *(Path+TEXT(".txt")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*Path));
    if (!Out) return false;
    Body->PlayAnimation(Clip,false);
    Body->SetPlayRate(0);
    const int32 Frames = FMath::RoundToInt(Clip->GetPlayLength()*60)+1;
    for (int32 I=-1; I<Frames; ++I)
    {
        if (I>=0)
        {
            Body->SetPosition(I/60.f,false);
            Body->TickAnimation(1.f/60,false);
            Body->RefreshBoneTransforms();
        }
        const auto& Transforms = I<0 ? Bind : Body->GetComponentSpaceTransforms();
        if (Transforms.Num()!=Bind.Num()) return false;
        for (const FTransform& Bone : Transforms)
        {
            FVector3f P(Bone.GetTranslation());
            FQuat4f Q(Bone.GetRotation());
            *Out << P << Q;
        }
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_BODY_IDLE frames=%d duration=%.6f bones=%d"),Frames,Clip->GetPlayLength(),Bind.Num());
    return Out->Close();
}
