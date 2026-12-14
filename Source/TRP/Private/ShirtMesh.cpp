#include "ShirtMesh.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
bool FShirtMesh::Load(const FString& Dir)
{
    TArray<uint8> Data;
    if (!FFileHelper::LoadFileToArray(Data,*(Dir/TEXT("shirt.bin"))) || Data.Num()<36) return false;
    FMemoryReader R(Data);
    int32 Magic, Faces;
    R << Magic << Count << Faces;
    if (Magic!=0x53485431 || Count<3 || Count>50000 || Faces<1 || Faces>100000 ||
        Data.Num()!=36+Faces*16) return false;
    for (auto& Pair:Focus)
        for (int32& I:Pair)
        {
            R << I;
            if (I<0 || I>=Count) return false;
        }
    for (int32 K=0; K<Faces; ++K)
    {
        int32 A,B,C,M;
        R << A << B << C << M;
        if (uint32(A)>=uint32(Count) || uint32(B)>=uint32(Count) || uint32(C)>=uint32(Count) ||
            A==B || B==C || C==A || uint32(M)>2) return false;
        Triangles.Append({A,B,C});
        Materials.Add(uint8(M));
    }
    return !R.IsError();
}

// A single subdivision pass for display. Seams use the same midpoint on
// both panels. Turn the four open edges inward to give the hems thickness.
void FShirtMesh::BuildDisplay(TArray<FVector>& Points,TArray<int32>* Faces)
{
    const int32 Base=Points.AddZeroed(Count);
    Neighbors.SetNum(Count);
    TMap<FIntPoint,int32> Lookup;
    auto Midpoint=[&](int32 A,int32 B,int32 C)
    {
        Neighbors[A].AddUnique(B);
        Neighbors[B].AddUnique(A);
        const FIntPoint Key(FMath::Min(A,B),FMath::Max(A,B));
        if (int32* Id=Lookup.Find(Key))
        {
            Edges[*Id].D=C;
            return Base+Count+*Id;
        }
        const int32 Id=Edges.Add(FEdge{A,B,C,INDEX_NONE});
        Lookup.Add(Key,Id);
        return Base+Count+Id;
    };
    for (int32 I=0; I<Materials.Num(); ++I)
    {
        const int32* T=Triangles.GetData()+3*I;
        const int32 A=Base+T[0],B=Base+T[1],C=Base+T[2];
        const int32 D=Midpoint(T[0],T[1],T[2]);
        const int32 E=Midpoint(T[1],T[2],T[0]);
        const int32 F=Midpoint(T[2],T[0],T[1]);
        Faces[4+Materials[I]].Append({A,D,F,D,B,E,F,E,C,D,E,F});
    }
    Points.AddZeroed(Edges.Num());
    TMap<int32,int32> Inner;
    auto Inset=[&](int32 Id)
    {
        if (const int32* I=Inner.Find(Id)) return *I;
        Lining.Add(Id);
        const int32 J=Points.AddZeroed();
        Inner.Add(Id,J);
        return J;
    };
    for (int32 I=0; I<Edges.Num(); ++I)
    {
        const auto& Edge=Edges[I];
        if (Edge.D!=INDEX_NONE) continue;
        const int32 A=Base+Edge.A,B=Base+Edge.B,M=Base+Count+I;
        const int32 U=Inset(A),V=Inset(B),W=Inset(M);
        Faces[5].Append({M,A,U,M,U,W,B,M,W,B,W,V});
    }
}

void FShirtMesh::UpdateDisplay(const FVector3f* Source,TArray<FVector>& Points,int32 Base) const
{
    for (int32 I=0; I<Count; ++I)
    {
        FVector Sum(0.);
        for (int32 J:Neighbors[I]) Sum+=FVector(Source[J]);
        Points[Base+I]=FMath::Lerp(FVector(Source[I]),Sum/Neighbors[I].Num(),.25);
    }
    for (int32 I=0; I<Edges.Num(); ++I)
    {
        const auto& E=Edges[I];
        const FVector Mid=(FVector(Source[E.A])+FVector(Source[E.B]))*.5;
        Points[Base+Count+I]=E.D<0 ? Mid : .75*Mid+.125*(FVector(Source[E.C])+FVector(Source[E.D]));
    }
    TMap<int32,FVector> Inward;
    for (int32 I=0; I<Edges.Num(); ++I)
    {
        const auto& E=Edges[I];
        if (E.D!=INDEX_NONE) continue;
        const FVector A(Source[E.A]),B(Source[E.B]),C(Source[E.C]);
        const FVector V=((B-A)^(C-A)).GetSafeNormal();
        Inward.FindOrAdd(Base+E.A,FVector::ZeroVector)+=V;
        Inward.FindOrAdd(Base+E.B,FVector::ZeroVector)+=V;
        Inward.Add(Base+Count+I,V);
    }
    for (int32 J=0; J<Lining.Num(); ++J)
    {
        const int32 I=Lining[J];
        Points[Base+Count+Edges.Num()+J]=Points[I]+.18*Inward.FindChecked(I).GetSafeNormal();
    }
}
}
