#pragma once
#include "CoreMinimal.h"
#include "Chaos/Vector.h"

namespace TRPNative
{
// Offline study. The shirt follows the moving skin in the contact patch.
// The regular edge cap and the swept contact check still have the final say.
struct FShoulderSupport
{
    using FPoint=Chaos::TVec3<float>;
    int32 Mode=0,Tick=0;
    TArray<int32> Stitches,Patch;
    TArray<FVector3f> Targets;
    TArray<FPoint> Previous;

    bool Joint=false;
    struct FBound { int32 I; FVector3f Target,Normal; bool Used=false; };
    TArray<FBound> Bounds;
    float Radius=0,Peak=0,Sum=0,Strength=0;

    bool Load(const FString& Dir,int32 Count);
    void Capture(TConstArrayView<FPoint> X,int32 N,TConstArrayView<uint32> Indices,int32 Faces);
    void Apply(TArrayView<FPoint> X,int32 N,TConstArrayView<uint32> Indices);
    bool Project(TArrayView<FPoint> X);
    void Record() const;
};
}
