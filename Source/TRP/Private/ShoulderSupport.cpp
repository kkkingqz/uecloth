#include "ShoulderSupport.h"
#include "Misc/FileHelper.h"

namespace TRPNative
{
bool FShoulderSupport::Load(const FString& Dir,int32 Count)
{
    if (!FParse::Value(FCommandLine::Get(),TEXT("TRPShoulderMode="),Mode)) return true;
    Joint=FParse::Param(FCommandLine::Get(),TEXT("TRPShoulderJoint"));
    TArray<FString> Lines;
    if (Mode<1 || Mode>3 || !FFileHelper::LoadFileToStringArray(Lines,*(Dir/TEXT("shoulders.txt"))) || Lines.Num()!=6)
        return false;
    for (const FString& Line:Lines)
    {
        const int32 J=FCString::Atoi(*Line);
        if (Line!=FString::FromInt(J) || J<0 || J>=Count || Stitches.Contains(J)) return false;
        Stitches.Add(J);
    }
    return true;
}

void FShoulderSupport::Capture(TConstArrayView<FPoint> X,int32 N,TConstArrayView<uint32> Indices,int32 Faces)
{
    if (Tick==60)
    {
        for (int32 J:Stitches) Targets.Add(FVector3f(X[N+J]));
        // Select skin faces once from the actual settled fit. Follow the same
        // shoulder anatomy thereafter, even as cloth slides over it.
        for (int32 T=0;T<3*Faces;T+=3)
        {
            const FVector3f C=(X[Indices[T]]+X[Indices[T+1]]+X[Indices[T+2]])/3.f;
            for (const auto& P:Targets)
                if ((C-P).SizeSquared()<=64.f) { Patch.Add(T); break; }
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_SHOULDER_PATCH mode=%d faces=%d stitches=%d"),Mode,Patch.Num(),Targets.Num());
    }
    if (Tick>=60 && Mode!=1)
    {
        Previous.Reset(X.Num());
        Previous.Append(X.GetData(),X.Num());
    }
}

void FShoulderSupport::Apply(TArrayView<FPoint> X,int32 N,TConstArrayView<uint32> Indices)
{
    if (Tick<=60) return;
    int32 Active=0;
    Peak=Sum=0;
    Bounds.Reset();
    auto Adjust=[&](int32 I,const FVector3f& Delta)
    {
        const float D=Delta.Size();
        if (D>1.e-6f) ++Active;
        X[I]+=Delta;
        Peak=FMath::Max(Peak,D);
        Sum+=D;
    };
    const int32 Fade=Joint?6:30;
    Strength=Mode==1?FMath::Clamp((90+Fade-Tick)/float(Fade),0.f,1.f):1.f;
    Radius=6.f*(1.f-Strength);
    if (Mode==1)
    {
        // Temporary fitting aid in torso coordinates, released by elapsed
        // solver time even when the animation is paused.
        for (int32 K=0;K<Stitches.Num();++K)
        {
            const int32 I=N+Stitches[K];
            if (Joint)
            {
                if (Strength>0) Bounds.Add(FBound{I,Targets[K],FVector3f::ZeroVector});
            }
            else Adjust(I,Strength*(Targets[K]-FVector3f(X[I])));
        }
    }
    else
    {
        struct FFace { int32 T; FVector3f A,B,C,Normal; FBox3f Box; };
        TArray<FFace> Surface;
        const float Reach=Joint?1.f:.6f;
        const float Gap=Joint?.6f:.4f;
        FBox3f Region(ForceInit);
        for (int32 T:Patch)
        {
            const FVector3f A=X[Indices[T]],B=X[Indices[T+1]],C=X[Indices[T+2]];
            const FVector3f Normal=((B-A)^(C-A)).GetSafeNormal();
            if (Normal.Z<.35f) continue;
            FBox3f Box(ForceInit);
            Box+=A; Box+=B; Box+=C;
            Box=Box.ExpandBy(Reach);
            Surface.Add(FFace{T,A,B,C,Normal,Box});
            Region+=Box;
        }
        auto Support=[&](int32 I)
        {
            const FVector3f V=X[I];
            if (!Region.IsInsideOrOn(V)) return;
            const FFace* Best=nullptr;
            FVector3f Q(ForceInit);
            float Min=Reach*Reach;
            for (const FFace& F:Surface)
            {
                if (!F.Box.IsInsideOrOn(V)) continue;
                const FVector3f P(FMath::ClosestPointOnTriangleToPoint(FVector(V),FVector(F.A),FVector(F.B),FVector(F.C)));
                const float D=(V-P).SizeSquared();
                if (D<Min) { Best=&F; Q=P; Min=D; }
            }
            if (!Best) return;
            const FFace& F=*Best;
            const float Height=(V-Q)|F.Normal;
            if (Height<0) return;
            if (Joint) Bounds.Add(FBound{I,Q+Gap*F.Normal,F.Normal});
            if (Height>=Gap) return;
            // Barycentric skin velocity at this sample. No attraction or
            // fixed tangential target. Limit friction by normal compression.
            const FVector3f U=F.B-F.A,W=F.C-F.A,R=Q-F.A;
            const float Det=(U|U)*(W|W)-(U|W)*(U|W);
            if (Det<1.e-8f) return;
            const float B=((R|U)*(W|W)-(R|W)*(U|W))/Det;
            const float C=((R|W)*(U|U)-(R|U)*(U|W))/Det;
            const FVector3f Old=(1.f-B-C)*Previous[Indices[F.T]]+B*Previous[Indices[F.T+1]]+C*Previous[Indices[F.T+2]];
            const FVector3f Relative=V-FVector3f(Previous[I])-(Q-Old);
            const FVector3f Tangent=Relative-(Relative|F.Normal)*F.Normal;
            const float Depth=Gap-Height;
            if (Joint) Bounds.Last().Used=true;
            Adjust(I,Depth*F.Normal-Tangent.GetClampedToMaxSize(.8f*Depth));
        };
        if (Mode==2) for (int32 J:Stitches) Support(N+J);
        else for (int32 I=N;I<X.Num();++I) Support(I);
    }
    if (Joint) Project(X);
    else
        UE_LOG(LogTemp,Display,TEXT("TRP_SHOULDER tick=%d gain=%.5f active=%d peak_mm=%.6f sum_mm=%.6f"),
        Tick,Strength,Active,10.f*Peak,10.f*Sum);
}

// Enforce the same planes during length relaxation. The tangent impulse is
// applied once, so retrying a projection never multiplies friction.
bool FShoulderSupport::Project(TArrayView<FPoint> X)
{
    bool Changed=false;
    for (auto& Bound:Bounds)
    {
        const FVector3f Offset=FVector3f(X[Bound.I])-Bound.Target;
        const FVector3f Delta=Mode==1 ? Offset.GetClampedToMaxSize(Radius)-Offset :
            -FMath::Min(0.f,Offset|Bound.Normal)*Bound.Normal;
        const float D=Delta.Size();
        if (D<=1.e-5f) continue;
        X[Bound.I]+=Delta;
        Peak=FMath::Max(Peak,D);
        Sum+=D;
        Changed=Bound.Used=true;
    }
    return Changed;
}

void FShoulderSupport::Record() const
{
    if (!Joint || Tick<=60) return;
    int32 Active=0;
    for (const auto& Bound:Bounds) if (Bound.Used) ++Active;
    UE_LOG(LogTemp,Display,TEXT("TRP_SHOULDER tick=%d gain=%.5f active=%d peak_mm=%.6f sum_mm=%.6f candidates=%d"),
        Tick,Strength,Active,10.f*Peak,10.f*Sum,Bounds.Num());
}
}
