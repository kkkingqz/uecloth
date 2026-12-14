#include "SkinLiner.h"

namespace TRPNative
{
bool FSkinLiner::Init(TConstArrayView<uint32> Indices,TConstArrayView<float> Travel)
{
    int32 N=Thickness.Num();
    if (!N || N>Travel.Num() || Indices.Num()%3) return false;
    Points.SetNum(N);
    Normals.SetNum(N);
    Area.SetNum(N);
    Depth.SetNum(N);
    Transfer.SetNum(N);
    Faces.SetNum(N);
    for (int32 J=0; J<N; ++J)
    {
        if (!(Thickness[J]>=.09f && Thickness[J]<=1.51f)) return false;
        if (Travel[J]>0) Mobile.Add(J);
        else Thickness[J]=.1f;
    }
    for (int32 K=0; K<Indices.Num(); K+=3)
    {
        int32 I=Triangles.Add(FIntVector(Indices[K],Indices[K+1],Indices[K+2]));
        for (int32 L=0; L<3; ++L) Faces[Indices[K+L]].Add(I);
    }
    return true;
}

void FSkinLiner::Pose(TConstArrayView<FPoint> Rest)
{
    FMemory::Memzero(Normals.GetData(),Normals.Num()*sizeof(FVector3f));
    for (const auto& Q:Triangles)
    {
        const FVector3f A=Rest[Q.X],B=Rest[Q.Y],C=Rest[Q.Z];
        const FVector3f Normal=(B-A)^(C-A);
        for (int32 I=0; I<3; ++I) Normals[Q[I]]+=Normal;
    }
    for (int32 J=0; J<Points.Num(); ++J)
    {
        Area[J]=Normals[J].Size()/6.f;
        Normals[J].Normalize();
        Points[J]=FVector3f(Rest[J])-Normals[J]*Thickness[J];
    }
}

void FSkinLiner::Solve(TArrayView<FPoint> X,TConstArrayView<FPoint> Rest,TConstArrayView<float> Travel)
{
    Pose(Rest);
    for (int32 J:Mobile)
    {
        const FVector3f Axis=Normals[J],D=X[J]-Rest[J];
        const float Out=D|Axis;
        FVector3f V=X[J];
        if (Slide>0)
        {
            const FVector3f Along=D-Axis*Out;
            if (Along.SizeSquared()>Slide*Slide) V+=Along.GetClampedToMaxSize(Slide)-Along;
        }
        // Local point/triangle contact on the one-ring of the corresponding
        // material site. Ignore reversed offset faces at tight concavities.
        float Best=MAX_flt,Gap=0;
        FVector3f Direction=Axis;
        for (int32 I:Faces[J])
        {
            const auto& Q=Triangles[I];
            const auto& A=Points[Q.X];
            const auto& B=Points[Q.Y];
            const auto& C=Points[Q.Z];
            FVector3f Normal=(B-A)^(C-A);
            if (!Normal.Normalize() || (Normal|Axis)<.4f) continue;
            const FVector3f Delta=V-FVector3f(FMath::ClosestPointOnTriangleToPoint(FVector(V),FVector(A),FVector(B),FVector(C)));
            if (Delta.SizeSquared()>=Best) continue;
            Best=Delta.SizeSquared();
            Direction=Normal;
            Gap=Delta|Normal;
        }
        if (Best<MAX_flt && Gap<.025f)
        {
            ++Hits;
            V+=Direction*(.025f-Gap);
        }
        const FVector3f Offset=(V-FVector3f(Rest[J])).GetClampedToMaxSize(Travel[J]);
        X[J]=FVector3f(Rest[J])+Offset;
        MaxDepth=FMath::Max(MaxDepth,-(Offset|Axis));
        MaxSlide=FMath::Max(MaxSlide,(Offset-Axis*(Offset|Axis)).Size());
    }
    if (Return>0 && !Visual) Redistribute(X,Rest,Travel);
}

// Approximate displaced volume by area times inward displacement. Share
// locally with less compressed neighbours, avoiding repeated accumulation
// of the same volume on consecutive steps. No incompressibility assumption.
void FSkinLiner::Redistribute(TArrayView<FPoint> X,TConstArrayView<FPoint> Rest,TConstArrayView<float> Travel)
{
    FMemory::Memzero(Transfer.GetData(),Transfer.Num()*sizeof(float));
    for (int32 J:Mobile) Depth[J]=FVector3f(Rest[J]-X[J])|Normals[J];
    for (int32 J:Mobile)
    {
        if (Depth[J]<=0) continue;
        int32 Count=0;
        for (int32 I:Faces[J])
            for (int32 K=0; K<3; ++K)
            {
                int32 B=Triangles[I][K];
                if (Travel[B]>0 && Depth[B]<.25f*Depth[J]) ++Count;
            }
        if (!Count) continue;
        const float Share=Return*Area[J]*Depth[J]/Count;
        for (int32 I:Faces[J])
            for (int32 K=0; K<3; ++K)
            {
                int32 B=Triangles[I][K];
                if (Travel[B]>0 && Depth[B]<.25f*Depth[J]) Transfer[B]+=Share;
            }
    }
    for (int32 J:Mobile)
    {
        if (Transfer[J]<=0 || Area[J]<=0) continue;
        const float Raise=FMath::Clamp(FMath::Min(.3f,Transfer[J]/Area[J])+FMath::Min(0.f,Depth[J]),0.f,.3f);
        const FVector3f V=FVector3f(X[J]-Rest[J])+Raise*Normals[J];
        X[J]=FVector3f(Rest[J])+V.GetClampedToMaxSize(Travel[J]);
    }
}
}
