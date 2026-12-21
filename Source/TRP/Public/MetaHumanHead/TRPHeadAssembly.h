#pragma once

#include "Components/ActorComponent.h"
#include "CoreMinimal.h"
#include "TRPHeadAssembly.generated.h"

class UAnimInstance;
class USkeletalMesh;
class USkeletalMeshComponent;

/** One bone that both the Anny body and the MetaHuman face skeleton have. */
USTRUCT(BlueprintType)
struct TRP_API FTRPSharedBone
{
    GENERATED_BODY()

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "TRP|Head")
    FName Bone;

    /** Distance between the two reference-pose positions in component space, cm. */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "TRP|Head")
    float OffsetCm = 0.f;

    /** Angle between the two reference-pose rotations in component space, degrees. */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "TRP|Head")
    float AngleDeg = 0.f;
};

namespace TRPHead
{
/** Bones present in both meshes (FACIAL_* skipped), compared in component space at the reference pose. */
TRP_API TArray<FTRPSharedBone> CompareReferencePoses(const USkeletalMesh& Body, const USkeletalMesh& Face);
/** True if the face mesh carries a DNA asset (RigLogic needs it). Checked by class name, no RigLogic dependency. */
TRP_API bool HasDNA(const USkeletalMesh& Face);
}

/**
 * Anny body + MetaHuman head on one actor.
 *
 * The Anny body (Anny_Body_MHNeck from blender_assemble.py) is the leader. The
 * MetaHuman face stays a separate skeletal mesh with its own DNA, attached to
 * the body. Its AnimBP copies the pose of the body bones with the same names
 * (Copy Pose From Mesh, Use Attached Parent), then RigLogic runs as on any
 * MetaHuman. LODSync drives the face LOD and maps the body onto its own LODs.
 *
 * Add a "Body" and a "Face" skeletal mesh component to the actor (or set the
 * names below), then this component. It sets everything up on BeginPlay and
 * logs whether the shared neck bones match at the reference pose; when they
 * do not, the head is visibly offset from the neck.
 */
UCLASS(ClassGroup = (TRP), meta = (BlueprintSpawnableComponent))
class TRP_API UTRPHeadAssemblyComponent : public UActorComponent
{
    GENERATED_BODY()

public:
    UTRPHeadAssemblyComponent();

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TRP|Head")
    FName BodyComponentName = TEXT("Body");

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TRP|Head")
    FName FaceComponentName = TEXT("Face");

    /** Face AnimBP with Copy Pose From Mesh (Use Attached Parent). Left as is when empty. */
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TRP|Head")
    TSubclassOf<UAnimInstance> FaceAnimClass;

    /** Create a LODSync component when the actor has none. */
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TRP|Head")
    bool bCreateLODSync = true;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TRP|Head|Check")
    float MaxBoneOffsetCm = 0.05f;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TRP|Head|Check")
    float MaxBoneAngleDeg = 0.1f;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "TRP|Head|Check")
    TArray<FTRPSharedBone> SharedBones;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "TRP|Head|Check")
    bool bFaceHasDNA = false;

    /** Attach, set the face AnimBP, check the shared bones, set up LODSync. False if something is missing or off. */
    UFUNCTION(BlueprintCallable, Category = "TRP|Head")
    bool Assemble();

protected:
    virtual void BeginPlay() override;

private:
    USkeletalMeshComponent* FindMeshComponent(FName Name) const;
    void SetUpLODSync(USkeletalMeshComponent& Body, USkeletalMeshComponent& Face) const;
};
