#pragma once
#include "CoreMinimal.h"
#include "ShirtSweep.h"
#include "VirtualContact.h"
#include "ShoulderSupport.h"
#include "Chaos/Vector.h"

namespace Chaos::Softs { class FPBDCollisionSpringConstraints; }

namespace TRPNative
{
// Per-edge limits come from both grain directions of the unstrained pattern.
// The body-dependent starting positions are stored separately from that metric.
struct FShirtLimits
{
    struct FLink { int32 A,B; float Length; };
    FShirtSweep Sweep;
    FVirtualContact Virtual;
    bool UseVirtualStart=false,UseAcceptedStart=false;
    int32 MaxPasses=640;
    TArray<Chaos::TVec3<float>> VirtualStart;
    struct FDirection { int32 A,B,C; float U,V,Scale; };
    TArray<FDirection> Grain;
    FShoulderSupport Shoulder;
    TArray<FLink> Links;
    TArray<FLink> Tethers,Binding;
    TArray<Chaos::TVec3<float>> Before;
    float PeakProposal=0, PeakAccepted=0;
    int32 MostPasses=0, Checks=0, Relaxed=0;
    bool Load(const FString& File,TArray<FVector3f>& Start,TConstArrayView<FVector3f> Flat,
              TConstArrayView<int32> Triangles);
    using FPoint=Chaos::TVec3<float>;
    bool Constrain(TArrayView<FPoint> All,int32 N,const Chaos::Softs::FPBDCollisionSpringConstraints* Contact,
                   TConstArrayView<float> InvMass,TConstArrayView<FPoint> Pose,TConstArrayView<float> Travel);
    int64 ContactCorrections=0;
    float Margin=.55f, Smooth=0.f;
    TArray<FIntPoint> Neighbors;
    TArray<FVector3f> Sum;
    TArray<int32> Degree;

private:
    struct FSupport
    {
        int32 Id[4];
        FVector3f Bary,Normal;
        float Weight[4],Gap;
    };
    TArray<FSupport> Planes;
    void Collect(TConstArrayView<FPoint> All,int32 N,const Chaos::Softs::FPBDCollisionSpringConstraints& Contact,
                 TConstArrayView<float> InvMass);
    void Separate(TArrayView<FPoint> All,int32 N,TConstArrayView<FPoint> Pose,TConstArrayView<float> Travel,float Scale);
};
}
