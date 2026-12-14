#include "ShirtLimits.h"
#include "Chaos/PBDCollisionSpringConstraints.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
bool FShirtLimits::Load(const FString& File,TArray<FVector3f>& Start,TConstArrayView<FVector3f> Flat,
                        TConstArrayView<int32> Triangles)
{
    TArray<uint8> Data;
    if (!FFileHelper::LoadFileToArray(Data,*File)) return false;
    FMemoryReader Input(Data);
    int32 N=0,Count=0;
    Input << N << Count;
    if (N!=Start.Num() || Count<1 || Count>Triangles.Num() || Data.Num()!=8+12LL*(N+Count)) return false;
    TSet<FIntPoint> Required;
    for (int32 I=0; I<Triangles.Num(); ++I)
    {
        const int32 A=Triangles[I], B=Triangles[I%3==2?I-2:I+1];
        Required.Add(FIntPoint(FMath::Min(A,B),FMath::Max(A,B)));
    }
    if (Required.Num()!=Count) return false;
    for (auto& P:Start)
    {
        Input << P;
        if (P.ContainsNaN() || P.Size()>150) return false;
    }
    Links.SetNumUninitialized(Count);
    for (auto& E:Links)
    {
        Input << E.A << E.B << E.Length;
        if (!Required.Remove(FIntPoint(E.A,E.B))) return false;
        const float Rest=(Flat[E.A]-Flat[E.B]).Size();
        if (!(Rest>0 && E.Length>=Rest-.0001f && E.Length<=3*Rest+.0001f)) return false;
        if ((Start[E.A]-Start[E.B]).Size()>E.Length) return false;
    }
    return !Input.IsError();
}

void FShirtLimits::Collect(TConstArrayView<FPoint> All,int32 N,const Chaos::Softs::FPBDCollisionSpringConstraints& Contact,
                           TConstArrayView<float> InvMass)
{
    const auto& Pairs=Contact.GetConstraints();
    Planes.Reset(Pairs.Num());
    for (int32 I=0; I<Pairs.Num(); ++I)
    {
        const auto& Q=Pairs[I];
        if ((Q[0]>=N)==(Q[1]>=N)) continue;
        const FVector3f B=Contact.GetBarys()[I];
        const FVector3f A0=All[Q[0]], A1=All[Q[1]], A2=All[Q[2]], A3=All[Q[3]];
        FVector3f Normal=(A2-A1)^(A3-A1);
        if (!Normal.Normalize()) continue;
        if (Contact.GetFlipNormals()[I]) Normal=-Normal;
        // At triangle boundaries use the separation from the sampled point
        // rather than extending a face's plane through a neighboring fold.
        FVector3f Direction=A0-(A1*B.X+A2*B.Y+A3*B.Z);
        if ((Direction|Normal)>0 && Direction.Normalize()) Normal=Direction;
        const float W0=InvMass[Q[0]], W1=InvMass[Q[1]]*B.X, W2=InvMass[Q[2]]*B.Y, W3=InvMass[Q[3]]*B.Z;
        const float Total=W0+W1*B.X+W2*B.Y+W3*B.Z;
        if (Total<=0) continue;
        Planes.Add({{Q[0],Q[1],Q[2],Q[3]},B,Normal,{W0/Total,-W1/Total,-W2/Total,-W3/Total},
                    Margin*Contact.GetConstraintThickness(I)});
    }
}

void FShirtLimits::Separate(TArrayView<FPoint> All,int32 N,TConstArrayView<FPoint> Pose,TConstArrayView<float> Travel,float Scale)
{
    for (const auto& S:Planes)
    {
        const auto& B=S.Bary;
        const auto* Q=S.Id;
        const FVector3f D=All[Q[0]]-(All[Q[1]]*B.X+All[Q[2]]*B.Y+All[Q[3]]*B.Z);
        const float Depth=Scale*S.Gap-(D|S.Normal);
        if (Depth<=0.f) continue;
        for (int32 K=0; K<4; ++K)
        {
            if (S.Weight[K]==0.f) continue;
            const int32 J=Q[K];
            All[J]+=S.Normal*(Depth*S.Weight[K]);
            if (J<N)
            {
                const FVector3f Offset=All[J]-Pose[J];
                if (Offset.SizeSquared()>FMath::Square(Travel[J]))
                    All[J]=Pose[J]+Offset*(Travel[J]/Offset.Size());
            }
        }
        ++ContactCorrections;
    }
}

bool FShirtLimits::Constrain(TArrayView<FPoint> All,int32 BodyCount,const Chaos::Softs::FPBDCollisionSpringConstraints* Contact,
                             TConstArrayView<float> InvMass,TConstArrayView<FPoint> Pose,TConstArrayView<float> Travel)
{
    auto X=All.Slice(BodyCount,All.Num()-BodyCount);
    // Chaos PBD springs penalize extension but do not impose a hard upper
    // bound. Project only taut edges, then verify the entire connected mesh.
    Before.Reset(All.Num());
    Before.Append(All.GetData(),All.Num());
    if (Smooth>0)
    {
        // Optional one-ring filter on displacement relative to the posed
        // body, applied identically to contact and unloaded controls.
        Sum.Reset(BodyCount);
        Sum.AddZeroed(BodyCount);
        for (const auto& E:Neighbors) Sum[E.X]+=Before[E.Y]-Pose[E.Y];
        for (int32 J=0; J<BodyCount; ++J)
        {
            if (InvMass[J]<=0 || !Degree[J]) continue;
            const FVector3f Offset=(Before[J]-Pose[J])*(1.f-Smooth)+Sum[J]*(Smooth/Degree[J]);
            All[J]=Pose[J]+Offset.GetClampedToMaxSize(Travel[J]);
        }
    }
    if (Contact) Collect(All,BodyCount,*Contact,InvMass);
    bool RelaxedGap=false;
    for (int32 Pass=0; Pass<640; ++Pass)
    {
        float PeakSquared=0;
        for (const auto& E:Links)
        {
            const float D2=(X[E.B]-X[E.A]).SizeSquared();
            if (!FMath::IsFinite(D2)) return false;
            PeakSquared=FMath::Max(PeakSquared,D2/(E.Length*E.Length));
        }
        const float Peak=FMath::Sqrt(PeakSquared);
        if (Pass==0)
        {
            PeakProposal=FMath::Max(PeakProposal,Peak);
            if (Contact)
            {
                const int64 Previous=ContactCorrections;
                Separate(All,BodyCount,Pose,Travel,1.f);
                if (Previous!=ContactCorrections) continue;
            }
        }
        if (PeakSquared<=1.f)
        {
            ++Checks;
            if (RelaxedGap) ++Relaxed;
            MostPasses=FMath::Max(MostPasses,Pass);
            PeakAccepted=FMath::Max(PeakAccepted,Peak);
            return true;
        }
        for (int32 I=0; I<Links.Num(); ++I)
        {
            const auto& E=Links[Pass%2 ? Links.Num()-1-I : I];
            const FVector3f D=X[E.B]-X[E.A];
            const float L=E.Length*(Pass<60?.997f:.992f);
            if (D.SizeSquared()<=L*L) continue;
            const FVector3f Delta=D*((Pass<12?.55f:.8f)*(1.f-L/D.Size()));
            X[E.A]+=Delta;
            X[E.B]-=Delta;
        }
        // The clearance is a soft target. If contacts and the material cap
        // conflict, reduce the clearance before the last edge-only passes.
        if (Contact && Pass<64)
        {
            const int64 Previous=ContactCorrections;
            Separate(All,BodyCount,Pose,Travel,FMath::Min(1.f,(64-Pass)/48.f));
            RelaxedGap|=Pass>16 && Previous!=ContactCorrections;
        }
    }
    return false;
}
}
