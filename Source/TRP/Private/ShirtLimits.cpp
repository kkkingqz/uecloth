#include "ShirtLimits.h"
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

bool FShirtLimits::Constrain(TArrayView<Chaos::TVec3<float>> X)
{
    // Chaos PBD springs penalize extension but do not impose a hard upper
    // bound. Project only taut edges, then verify the entire connected mesh.
    Before.Reset(X.Num());
    Before.Append(X.GetData(),X.Num());
    for (int32 Pass=0; Pass<640; ++Pass)
    {
        float Peak=0;
        for (const auto& E:Links)
        {
            const float D2=(X[E.B]-X[E.A]).SizeSquared();
            if (D2>E.Length*E.Length*.99f) Peak=FMath::Max(Peak,FMath::Sqrt(D2)/E.Length);
        }
        if (Pass==0) PeakProposal=FMath::Max(PeakProposal,Peak);
        if (Peak<=1.f)
        {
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
    }
    return false;
}
}
