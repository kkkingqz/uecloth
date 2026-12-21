#pragma once
#if WITH_EDITOR
#include "MiraSurface.h"
#include "AnnyIdle.h"
#include "UObject/StrongObjectPtr.h"

class USkeletalMeshComponent;
namespace TRPRoom
{
// Геометрия для показа. В исходном потоке одежды остаются все точки Anny.
struct FMira
{
    ~FMira();
    bool Init(const FString& Root, UWorld* World);
    bool Advance(float Seconds);
    bool Submit(FSurfacePlayback& P, bool Check);
    bool Start(FSurfacePlayback& P);
    void Stop();
    FAnnyIdle Idle;
    double Clock = 0;
    double Duration = 0;
    bool CheckIdle(struct FFabricLab& Lab);
    bool Enabled = false;
private:
    using FBody=FMiraSurface;
    TMap<FString, FBody> Bodies;
    TStrongObjectPtr<USkeletalMeshComponent> Face;
    TStrongObjectPtr<UMaterialInterface> Material;
    struct FInfluence { int32 Joint; float Weight; };
    TArray<int32> Offsets;
    TArray<FInfluence> Influences;
    TArray<FVector3f> Rest, Morphed, Animated, RingDelta;
    TArray<FMatrix44f> Matrices;
    bool Changed = false;
};
}
#endif
