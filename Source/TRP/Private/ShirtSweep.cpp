#include "ShirtSweep.h"

namespace TRPNative
{
namespace
{
template<class F> void ForCells(const FBox3f& Box,F Visit)
{
    auto Cell=[](float V){return FMath::FloorToInt(V/2.f);};
    for (int32 I=Cell(Box.Min.X); I<=Cell(Box.Max.X); ++I)
        for (int32 J=Cell(Box.Min.Y); J<=Cell(Box.Max.Y); ++J)
            for (int32 K=Cell(Box.Min.Z); K<=Cell(Box.Max.Z); ++K)
                Visit(FIntVector(I,J,K));
}
constexpr float SweepTolerance=.0001f; // cm
}

void FShirtSweep::Begin()
{
    Scans=Unseparated=0;
    Planes.Reset();
    Active.Reset();
    Grid.Reset();
}

void FShirtSweep::Pair(int32 S,int32 F,TConstArrayView<FPoint> Start,TConstArrayView<FPoint> End)
{
    const FIntPoint Key(S,F);
    if (Active.Contains(Key)) return;
    FVector3f B[3],A[3],C[3],D1[3];
    for (int32 K=0; K<3; ++K)
    {
        B[K]=Start[Indices[3*S+K]];
        D1[K]=End[Indices[3*S+K]];
        A[K]=Start[Indices[3*F+K]];
        C[K]=End[Indices[3*F+K]];
    }
    // If all nine signed vertex differences are positive on one axis at
    // both ends, they stay positive throughout linear interpolation.
    float Best=0, Common=0, Level=0;
    FVector3f Axis=FVector3f::ZeroVector;
    auto Test=[&](FVector3f U)
    {
        if (!U.Normalize(1.e-14f)) return;
        const float High=FMath::Max3(B[0]|U,B[1]|U,B[2]|U);
        const float Low=FMath::Min3(B[0]|U,B[1]|U,B[2]|U);
        auto Side=[&](FVector3f V,float H)
        {
            const float D=FMath::Min3(A[0]|V,A[1]|V,A[2]|V)-H;
            if (D<=0) return;
            const float FinalHigh=MoveSkin ? FMath::Max3(D1[0]|V,D1[1]|V,D1[2]|V) : H;
            const float E=FMath::Min3(C[0]|V,C[1]|V,C[2]|V)-FinalHigh;
            Common=FMath::Max(Common,FMath::Min(D,E));
            if (D>Best) { Best=D; Axis=V; Level=H; }
        };
        Side(U,High);
        Side(-U,-Low);
    };
    const FVector3f Normal=(B[1]-B[0])^(B[2]-B[0]);
    Test(Normal);
    if (Common>=Gap) return;
    Test((A[1]-A[0])^(A[2]-A[0]));
    Test((C[1]-C[0])^(C[2]-C[0]));
    for (int32 I=0; I<3 && Common<Gap; ++I)
    {
        const FVector3f Edge=B[(I+1)%3]-B[I];
        Test(Normal^Edge);
        Test(Normal^(A[(I+1)%3]-A[I]));
        for (int32 J=0; J<3; ++J)
        {
            Test(Edge^(A[(J+1)%3]-A[J]));
            Test(Edge^(C[(J+1)%3]-C[J]));
        }
    }
    // With an already pierced or degenerate input there may be no safe side.
    // Count this separately. Do not choose an arbitrary push direction.
    if (Best<=SweepTolerance) { ++Unseparated; return; }
    const float Target=FMath::Min(Gap,.9f*Best);
    if (Common>=Target-SweepTolerance) return;
    Active.Add(Key);
    Planes.Add({S,F,Axis,Level+Target,Target});
}

bool FShirtSweep::Check(TConstArrayView<FPoint> Start,TConstArrayView<FPoint> End)
{
    for (const FPlane& P:Planes)
    {
        float Bound=P.Level;
        if (MoveSkin)
        {
            Bound=-MAX_flt;
            for (int32 J=0; J<3; ++J)
                Bound=FMath::Max(Bound,(FVector3f(End[Indices[3*P.Skin+J]])|P.Axis)+P.Minimum);
        }
        for (int32 K=0; K<3; ++K)
            if ((FVector3f(End[Indices[3*P.Face+K]])|P.Axis)<Bound-SweepTolerance) return false;
    }
    if (!Scans++ || MoveSkin)
    {
        Grid.Reset();
        Boxes.SetNumUninitialized(SkinFaces);
        for (int32 S=0; S<SkinFaces; ++S)
        {
            FBox3f Box(ForceInit);
            for (int32 K=0; K<3; ++K) Box+=FVector3f(Start[Indices[3*S+K]]);
            if (MoveSkin)
                for (int32 K=0; K<3; ++K) Box+=FVector3f(End[Indices[3*S+K]]);
            Boxes[S]=Box;
            ForCells(Box,[&](FIntVector Cell){Grid.FindOrAdd(Cell).Faces.Add(S);});
        }
    }
    const int32 Previous=Planes.Num();
    Seen.Init(-1,SkinFaces);
    Unseparated=0;
    for (int32 F=SkinFaces; F<Indices.Num()/3; ++F)
    {
        FBox3f Box(ForceInit);
        for (int32 K=0; K<3; ++K)
        {
            const uint32 I=Indices[3*F+K];
            Box+=FVector3f(Start[I]);
            Box+=FVector3f(End[I]);
        }
        Box=Box.ExpandBy(Gap);
        ForCells(Box,[&](FIntVector Cell)
        {
            if (const auto* Bucket=Grid.Find(Cell))
                for (int32 S:Bucket->Faces)
                {
                    if (Seen[S]==F) continue;
                    Seen[S]=F;
                    if (Boxes[S].Intersect(Box)) Pair(S,F,Start,End);
                }
        });
    }
    return Previous==Planes.Num();
}

void FShirtSweep::Project(TArrayView<FPoint> End,TConstArrayView<float> InvMass,
                          TConstArrayView<FPoint> Pose,TConstArrayView<float> Travel) const
{
    for (const FPlane& P:Planes)
        for (int32 K=0; K<3; ++K)
        {
            const int32 I=Indices[3*P.Face+K];
            auto& X=End[I];
            if (!MoveSkin)
            {
                const float Depth=P.Level-(FVector3f(X)|P.Axis);
                if (Depth>0) X+=P.Axis*Depth;
                continue;
            }
            for (int32 J=0; J<3; ++J)
            {
                const int32 B=Indices[3*P.Skin+J];
                const float Depth=P.Minimum-(FVector3f(X-End[B])|P.Axis);
                if (Depth<=0) continue;
                float Left=Depth;
                if (InvMass[B]>0 && Travel[B]>0)
                {
                    const float Share=InvMass[B]/(InvMass[B]+InvMass[I]);
                    const FVector3f Offset=End[B]-Pose[B];
                    const FVector3f Delta=(Offset-P.Axis*(Share*Depth)).GetClampedToMaxSize(Travel[B])-Offset;
                    End[B]+=Delta;
                    Left+=Delta|P.Axis;
                }
                if (Left>0) X+=P.Axis*Left;
            }
        }
}
}
