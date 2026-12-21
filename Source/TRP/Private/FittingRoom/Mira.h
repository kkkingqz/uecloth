#pragma once
#if WITH_EDITOR
#include "SurfacePlayback.h"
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
    struct FBody
    {
        FRecordedPart Mesh;
        int32 Count = 0, Ring = 0;
        int32 Anchors[3];
        FVector3f Rest[3], Shift;
        float Scale = 1;
        TArray<FIntPoint> Source, Cut;
        TArray<int32> Nearest;
        TArray<float> Blend, Follow, Fraction;
        TArray<FVector3f> Neutral;
        // Только для кадров каталога, записанных до смены B/S/T.
        TArray<int32> ShapePoints;
        TArray<FIntPoint> ShapeEdges;
        TArray<FVector3f> ShapeOffsets;
        bool Load(const FString& Path, int32 FaceCount);
    };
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
