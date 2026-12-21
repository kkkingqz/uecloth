// -TRPHeadCheck=<body mesh>;<face mesh>;<out.json>
// Loads the Anny body (Anny_Body_MHNeck) and the MetaHuman face skeletal meshes,
// spawns an actor with Body, Face and UTRPHeadAssemblyComponent, runs Assemble()
// and writes what it found: shared bones at the reference pose, DNA, LODs.
// Editor builds only (UnrealEditor -game), like the other TRP runs that write JSON.
#if WITH_EDITOR
#include "MetaHumanHead/TRPHeadAssembly.h"

#include "Components/LODSyncComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"

namespace TRPHeadCheck
{
bool Run(UWorld* World, const FString& Argument)
{
    TArray<FString> Parts;
    Argument.ParseIntoArray(Parts, TEXT(";"));
    if (Parts.Num() != 3)
    {
        UE_LOG(LogTemp, Error, TEXT("TRP_HEAD_CHECK expects <body mesh>;<face mesh>;<out.json>"));
        return false;
    }
    USkeletalMesh* BodyMesh = LoadObject<USkeletalMesh>(nullptr, *Parts[0]);
    USkeletalMesh* FaceMesh = LoadObject<USkeletalMesh>(nullptr, *Parts[1]);
    if (!BodyMesh || !FaceMesh)
    {
        UE_LOG(LogTemp, Error, TEXT("TRP_HEAD_CHECK cannot load %s or %s"), *Parts[0], *Parts[1]);
        return false;
    }
    AActor* Actor = World->SpawnActor<AActor>();
    USkeletalMeshComponent* Body = NewObject<USkeletalMeshComponent>(Actor, TEXT("Body"));
    Actor->SetRootComponent(Body);
    Body->SetSkeletalMeshAsset(BodyMesh);
    Body->RegisterComponent();
    USkeletalMeshComponent* Face = NewObject<USkeletalMeshComponent>(Actor, TEXT("Face"));
    Face->SetupAttachment(Body);
    Face->SetSkeletalMeshAsset(FaceMesh);
    Face->RegisterComponent();
    UTRPHeadAssemblyComponent* Assembly = NewObject<UTRPHeadAssemblyComponent>(Actor, TEXT("HeadAssembly"));
    Assembly->RegisterComponent();
    const bool bOk = Assembly->Assemble();

    TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
    Root->SetStringField(TEXT("body"), BodyMesh->GetPathName());
    Root->SetStringField(TEXT("face"), FaceMesh->GetPathName());
    Root->SetBoolField(TEXT("assembled"), bOk);
    Root->SetBoolField(TEXT("face_has_dna"), Assembly->bFaceHasDNA);
    Root->SetNumberField(TEXT("body_lods"), Body->GetNumLODs());
    Root->SetNumberField(TEXT("face_lods"), Face->GetNumLODs());
    Root->SetNumberField(TEXT("body_bones"), BodyMesh->GetRefSkeleton().GetNum());
    Root->SetNumberField(TEXT("face_bones"), FaceMesh->GetRefSkeleton().GetNum());
    Root->SetNumberField(TEXT("max_offset_cm_allowed"), Assembly->MaxBoneOffsetCm);
    Root->SetNumberField(TEXT("max_angle_deg_allowed"), Assembly->MaxBoneAngleDeg);
    TArray<TSharedPtr<FJsonValue>> Bones;
    for (const FTRPSharedBone& Bone : Assembly->SharedBones)
    {
        TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
        Entry->SetStringField(TEXT("bone"), Bone.Bone.ToString());
        Entry->SetNumberField(TEXT("offset_cm"), Bone.OffsetCm);
        Entry->SetNumberField(TEXT("angle_deg"), Bone.AngleDeg);
        Bones.Add(MakeShared<FJsonValueObject>(Entry));
    }
    Root->SetArrayField(TEXT("shared_bones"), Bones);
    if (const ULODSyncComponent* Sync = Actor->FindComponentByClass<ULODSyncComponent>())
    {
        Root->SetNumberField(TEXT("lodsync_lods"), Sync->NumLODs);
        Root->SetNumberField(TEXT("lodsync_components"), Sync->ComponentsToSync.Num());
    }
    FString Text;
    const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Text);
    FJsonSerializer::Serialize(Root, Writer);
    if (!FFileHelper::SaveStringToFile(Text, *Parts[2]))
    {
        UE_LOG(LogTemp, Error, TEXT("TRP_HEAD_CHECK cannot write %s"), *Parts[2]);
        return false;
    }
    return bOk;
}
}
#endif
