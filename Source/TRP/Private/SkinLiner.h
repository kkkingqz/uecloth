#pragma once
#include "CoreMinimal.h"
#include "Chaos/Vector.h"

namespace TRPNative
{
// Kinematic inner mesh. Its vertices follow the posed body only. Skin and
// garment particles can exchange impulses but cannot move this boundary.
struct FSkinLiner
{
    using FPoint=Chaos::TVec3<float>;
    TArray<float> Thickness,Area,Depth,Transfer;
    TArray<FVector3f> Points,Normals;
    TArray<TArray<int32>> Faces;
    TArray<FIntVector> Triangles;
    TArray<int32> Mobile;
    float Slide=0,Return=0;
    bool Visual=false;
    int64 Hits=0;
    float MaxDepth=0,MaxSlide=0;
    bool Init(TConstArrayView<uint32> Indices,TConstArrayView<float> Travel);
    void Pose(TConstArrayView<FPoint> Rest);
    void Solve(TArrayView<FPoint> X,TConstArrayView<FPoint> Rest,TConstArrayView<float> Travel);
    void Redistribute(TArrayView<FPoint> X,TConstArrayView<FPoint> Rest,TConstArrayView<float> Travel);
};
}
