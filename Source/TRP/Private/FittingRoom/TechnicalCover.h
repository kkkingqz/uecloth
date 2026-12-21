#pragma once
#include "MiraSurface.h"
#include "../TissueLab/TissueModel.h"

namespace TRPRoom::Studio
{
// Render-only partition of a continuous skinned mesh. Samples store interpolation
// on render edges (UV seams stay split). Both sections use the same welded normals.
struct FTechnicalCover
{
    struct FSample { int32 A,B; float T; };
    struct FSection
    {
        TArray<FSample> Samples;
        TArray<int32> Faces;
        TArray<FVector> V,N;
        TArray<FVector2D> UV,Marks,Kind;
        TArray<FProcMeshTangent> Tangents;
        void Prepare(const FRecordedPart& Part);
        void Draw(UProceduralMeshComponent& Component,int32 Id,const FRecordedPart& Part);
    };
    FSection Skin,Cloth;
    void Build(const FMiraSurface& Head,const TRPTissue::FBody& Body,bool Upper,bool Lower);
    bool Active() const { return !Cloth.Faces.IsEmpty(); }
};
}
