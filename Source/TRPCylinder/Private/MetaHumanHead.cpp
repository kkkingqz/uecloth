#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/ScopeExit.h"

namespace TRPMetaHuman
{
bool Capture(const FString& Path)
{
    USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr,
        TEXT("/Game/TRPGenerated/MetaHuman/FullRig/MHC_Mira25_Head.MHC_Mira25_Head"));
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
        for (int32 Frame = 0; Frame < Count; ++Frame)
        {
            const float Time = Frame / 60.f;
            Face->SetPosition(Time, false);
            Face->TickAnimation(1.f / 60, false);
            Face->RefreshBoneTransforms();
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
        bMoving &= MaxWidth > MinWidth && MaxWeight > 0;
    }
    return FFileHelper::SaveStringToFile(CSV, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM) && bMoving;
}
}
