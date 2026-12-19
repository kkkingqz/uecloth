#pragma once
#include "CoreMinimal.h"

namespace TRPRoom
{
struct FSurfacePlayback;
struct FSurfaceSolve;

struct FSurfaceChaos
{
    // Defaults for UE1.1 tracks without a fabric descriptor.
    float Density=.4f, Bend=.95f, Warp=800.f, Weft=500.f, Bias=160.f;
    TArray<uint8> Pinned;
    TArray<float> Weight;
    TArray<int32> SkinIds;
    TArray<uint32> Faces;
    TArray<FVector3f> Cache;
    TSharedPtr<FSurfaceSolve> Active;
    int32 Clip=INDEX_NONE;
    int32 Ready=0;
    bool Load(const FString& Root, int32 N, int32 B);
    bool Prepare(FSurfacePlayback& P,int32 Target);
    bool Apply(FSurfacePlayback& P);
};
}
