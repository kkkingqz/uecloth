#pragma once
#include "CoreMinimal.h"
#include "Chaos/Vector.h"

namespace TRPNative
{
// During a single material projection skin can optionally share the correction.
// Contact planes are local to this projection, never carried into the next frame.
struct FShirtSweep
{
    using FPoint=Chaos::TVec3<float>;
    struct FPlane { int32 Skin,Face; FVector3f Axis; float Level,Minimum; };
    TArray<uint32> Indices;
    int32 SkinFaces=0;
    float Gap=0;
    bool MoveSkin=false, Refine=false, Spread=false;
    int32 SpreadSteps=0;
    void Begin();
    bool Check(TConstArrayView<FPoint> Start,TConstArrayView<FPoint> End);
    void Project(TArrayView<FPoint> End,TConstArrayView<float> InvMass,
                 TConstArrayView<FPoint> Pose,TConstArrayView<float> Travel) const;
    int32 Scans=0, Unseparated=0;
    TArray<FPlane> Planes;

private:
    struct FCell { TArray<int32,TInlineAllocator<16>> Faces; };
    TMap<FIntVector,FCell> Grid;
    TArray<FBox3f> Boxes;
    TArray<int32> Seen;
    TSet<FIntPoint> Active;
    void Pair(int32 S,int32 F,TConstArrayView<FPoint> Start,TConstArrayView<FPoint> End);
};
}
