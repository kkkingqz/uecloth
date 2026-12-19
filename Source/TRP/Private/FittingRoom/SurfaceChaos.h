#pragma once
#include "CoreMinimal.h"

namespace TRPRoom
{
struct FSurfacePlayback;
struct FSkirtSolve;

struct FSurfaceChaos
{
    TArray<uint8> Pinned;
    TArray<float> Weight;
    TArray<int32> SkinIds;
    TArray<uint32> Faces;
    TArray<FVector3f> Cache;
    TSharedPtr<FSkirtSolve> Active;
    int32 Clip=INDEX_NONE;
    int32 Ready=0;
    bool Load(const FString& Root, int32 N, int32 B);
    bool Apply(FSurfacePlayback& P);
};
}
