#pragma once
#include "CuffSimulation.h"

namespace TRPNative
{
struct FSceneModel
{
    TArray<FVector3f> Pose;
    FVector Center, Axis[3];
    TArray<FVector> Body;
    TArray<int32> Faces[4];
    struct FRegion
    {
        TArray<FVector3f> Rest;
        FVector Origin, Basis[3];
        float Length = 0;
    };
    TArray<FRegion> Regions;
    int32 Active = 0;
    void Select(int32 Index);
    bool LoadZones(const FString& Path);
    bool Load(const FString& Path);
    FVector World(const FVector& P) const { return Center + Axis[0]*P.X + Axis[1]*P.Y + Axis[2]*P.Z; }
};

// Limit the commanded change to 3 cm in 12 steps, including reversals.
inline float NextSize(float Current, float Target)
{
    return Current + FMath::Clamp(Target - Current, -0.25f, 0.25f);
}

bool StartScene(UWorld* World, const FString& File);
void TickScene(UWorld* World, float Seconds);
void EndScene();
}
