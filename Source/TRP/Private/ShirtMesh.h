#pragma once
#include "CoreMinimal.h"

namespace TRPNative
{
// One index per stitch, shared by the two incident pattern pieces.
struct FShirtMesh
{
    int32 Count=0;
    int32 Focus[3][2]={};
    TArray<int32> Triangles;
    TArray<uint8> Materials;
    struct FEdge { int32 A,B,C,D; };
    TArray<FEdge> Edges;
    TArray<TArray<int32>> Neighbors;
    TArray<int32> Lining;
    void BuildDisplay(TArray<FVector>& Points,TArray<int32>* Faces);
    void UpdateDisplay(const FVector3f* Source,TArray<FVector>& Points,int32 Base) const;
    bool Load(const FString& Dir);
};
}
