#pragma once
#include "CoreMinimal.h"
#include "Chaos/Vector.h"

namespace TRPNative
{
// Per-edge limits come from both grain directions of the unstrained pattern.
// The body-dependent starting positions are stored separately from that metric.
struct FShirtLimits
{
    struct FLink { int32 A,B; float Length; };
    TArray<FLink> Links;
    TArray<Chaos::TVec3<float>> Before;
    float PeakProposal=0, PeakAccepted=0;
    int32 MostPasses=0;
    bool Load(const FString& File,TArray<FVector3f>& Start,TConstArrayView<FVector3f> Flat,
              TConstArrayView<int32> Triangles);
    bool Constrain(TArrayView<Chaos::TVec3<float>> X);
};
}
