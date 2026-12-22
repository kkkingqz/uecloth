#include "MetaHumanHead/TRPHeadAssembly.h"

#include "Animation/AnimInstance.h"
#include "Components/LODSyncComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/AssetUserData.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/Actor.h"
#include "ReferenceSkeleton.h"

namespace
{
TArray<FTransform> ComponentSpace(const FReferenceSkeleton& Skeleton)
{
    const TArray<FTransform>& Local = Skeleton.GetRefBonePose();
    TArray<FTransform> Out;
    Out.SetNum(Local.Num());
    for (int32 I = 0; I < Local.Num(); ++I)
    {
        const int32 Parent = Skeleton.GetParentIndex(I);
        Out[I] = Parent == INDEX_NONE ? Local[I] : Local[I] * Out[Parent];
    }
    return Out;
}
}

TArray<FTRPSharedBone> TRPHead::CompareReferencePoses(const USkeletalMesh& Body, const USkeletalMesh& Face)
{
    const FReferenceSkeleton& BodySkeleton = Body.GetRefSkeleton();
    const FReferenceSkeleton& FaceSkeleton = Face.GetRefSkeleton();
    const TArray<FTransform> BodyPose = ComponentSpace(BodySkeleton);
    const TArray<FTransform> FacePose = ComponentSpace(FaceSkeleton);
    TArray<FTRPSharedBone> Out;
    for (int32 F = 0; F < FaceSkeleton.GetNum(); ++F)
    {
        const FName Name = FaceSkeleton.GetBoneName(F);
        if (Name.ToString().StartsWith(TEXT("FACIAL_"), ESearchCase::IgnoreCase))
        {
            continue;
        }
        const int32 B = BodySkeleton.FindBoneIndex(Name);
        if (B == INDEX_NONE)
        {
            continue;
        }
        FTRPSharedBone Entry;
        Entry.Bone = Name;
        Entry.OffsetCm = float((BodyPose[B].GetLocation() - FacePose[F].GetLocation()).Size());
        Entry.AngleDeg = float(FMath::RadiansToDegrees(
            BodyPose[B].GetRotation().GetNormalized().AngularDistance(FacePose[F].GetRotation().GetNormalized())));
        Out.Add(Entry);
    }
    return Out;
}

bool TRPHead::HasDNA(const USkeletalMesh& Face)
{
    if (const auto* Data = Face.GetAssetUserDataArray())
    {
        for (const auto& Item : *Data)
        {
            if (Item && Item->GetClass()->GetName() == TEXT("DNAAsset"))
            {
                return true;
            }
        }
    }
    return false;
}

UTRPHeadAssemblyComponent::UTRPHeadAssemblyComponent()
{
    PrimaryComponentTick.bCanEverTick = false;
}

void UTRPHeadAssemblyComponent::BeginPlay()
{
    Super::BeginPlay();
    Assemble();
}

USkeletalMeshComponent* UTRPHeadAssemblyComponent::FindMeshComponent(FName Name) const
{
    TArray<USkeletalMeshComponent*> Components;
    if (AActor* Owner = GetOwner())
    {
        Owner->GetComponents<USkeletalMeshComponent>(Components);
    }
    for (USkeletalMeshComponent* Component : Components)
    {
        if (Component->GetFName() == Name)
        {
            return Component;
        }
    }
    return nullptr;
}

bool UTRPHeadAssemblyComponent::Assemble()
{
    USkeletalMeshComponent* Body = FindMeshComponent(BodyComponentName);
    USkeletalMeshComponent* Face = FindMeshComponent(FaceComponentName);
    if (!Body || !Face || !Body->GetSkeletalMeshAsset() || !Face->GetSkeletalMeshAsset())
    {
        UE_LOG(LogTemp, Error, TEXT("TRP_HEAD: need skeletal mesh components %s and %s with meshes"),
            *BodyComponentName.ToString(), *FaceComponentName.ToString());
        return false;
    }
    if (Face->GetAttachParent() != Body)
    {
        Face->AttachToComponent(Body, FAttachmentTransformRules::SnapToTargetIncludingScale);
    }
    Face->SetRelativeTransform(FTransform::Identity);
    // Cull and bound the head with the body, like a MetaHuman face.
    Face->bUseAttachParentBound = true;
    // The face copies the body pose, so it must tick after the body.
    Face->AddTickPrerequisiteComponent(Body);
    if (FaceAnimClass)
    {
        Face->SetAnimationMode(EAnimationMode::AnimationBlueprint);
        Face->SetAnimInstanceClass(FaceAnimClass);
    }
    else if (!Face->GetAnimInstance())
    {
        UE_LOG(LogTemp, Warning,
            TEXT("TRP_HEAD: %s has no AnimBP; it will not follow the neck. Set FaceAnimClass to a face AnimBP with Copy Pose From Mesh."),
            *FaceComponentName.ToString());
    }
    bFaceHasDNA = TRPHead::HasDNA(*Face->GetSkeletalMeshAsset());
    if (!bFaceHasDNA)
    {
        UE_LOG(LogTemp, Warning, TEXT("TRP_HEAD: %s has no DNA asset; RigLogic will not drive the face."),
            *Face->GetSkeletalMeshAsset()->GetName());
    }
    SharedBones = TRPHead::CompareReferencePoses(*Body->GetSkeletalMeshAsset(), *Face->GetSkeletalMeshAsset());
    bool bMatch = true;
    for (const FTRPSharedBone& Bone : SharedBones)
    {
        const bool bOk = Bone.OffsetCm <= MaxBoneOffsetCm && Bone.AngleDeg <= MaxBoneAngleDeg;
        bMatch &= bOk;
        UE_LOG(LogTemp, Display, TEXT("TRP_HEAD bone %s offset %.4f cm angle %.4f deg %s"),
            *Bone.Bone.ToString(), Bone.OffsetCm, Bone.AngleDeg, bOk ? TEXT("ok") : TEXT("MISMATCH"));
    }
    for (const TCHAR* Needed : {TEXT("neck_01"), TEXT("neck_02"), TEXT("head")})
    {
        if (!SharedBones.ContainsByPredicate([Needed](const FTRPSharedBone& B) { return B.Bone == FName(Needed); }))
        {
            UE_LOG(LogTemp, Error, TEXT("TRP_HEAD: bone %s is not in both skeletons"), Needed);
            bMatch = false;
        }
    }
    SetUpLODSync(*Body, *Face);
    return bMatch && bFaceHasDNA;
}

void UTRPHeadAssemblyComponent::SetUpLODSync(USkeletalMeshComponent& Body, USkeletalMeshComponent& Face) const
{
    AActor* Owner = GetOwner();
    ULODSyncComponent* Sync = Owner->FindComponentByClass<ULODSyncComponent>();
    if (!Sync)
    {
        if (!bCreateLODSync)
        {
            return;
        }
        Sync = NewObject<ULODSyncComponent>(Owner, TEXT("TRPLODSync"));
        Sync->RegisterComponent();
    }
    const int32 FaceLODs = Face.GetNumLODs();
    const int32 BodyLODs = FMath::Max(Body.GetNumLODs(), 1);
    Sync->NumLODs = FMath::Max(FaceLODs, BodyLODs);
    Sync->ComponentsToSync.Reset();
    FComponentSync FaceSync;
    FaceSync.Name = Face.GetFName();
    FaceSync.SyncOption = ESyncOption::Drive;
    Sync->ComponentsToSync.Add(FaceSync);
    FComponentSync BodySync;
    BodySync.Name = Body.GetFName();
    BodySync.SyncOption = ESyncOption::Passive;
    Sync->ComponentsToSync.Add(BodySync);
    Sync->CustomLODMapping.Remove(Body.GetFName());
    if (BodyLODs < Sync->NumLODs)
    {
        // Fewer body LODs: every face LOD past the last body LOD uses the last one.
        FLODMappingData Mapping;
        for (int32 L = 0; L < Sync->NumLODs; ++L)
        {
            Mapping.Mapping.Add(FMath::Min(L, BodyLODs - 1));
        }
        Sync->CustomLODMapping.Add(Body.GetFName(), Mapping);
    }
    Sync->RefreshSyncComponents();
    UE_LOG(LogTemp, Display, TEXT("TRP_HEAD LODSync: %d LODs, face %d, body %d"), Sync->NumLODs, FaceLODs, BodyLODs);
}
