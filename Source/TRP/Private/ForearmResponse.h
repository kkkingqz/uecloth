#pragma once
#include "CoreMinimal.h"

namespace TRPNative
{
// Local experiment on Anny A's left forearm. Distances in cm, volumes in ml.
// Travel limits alter the solver state. Redistribution only changes the view.
struct FForearmResponse
{
    struct FSite { int32 Id; FVector3f Radial; float Weight, Rim; };
    struct FSample { float Loss, Quarter, Half; };
    TArray<FSite> Sites;
    TArray<FIntVector> Faces;
    TArray<FSample> Samples;
    TArray<FVector3f> Scratch, Free;
    float Depth=0, Slide=0;
    static constexpr int32 ForearmBone=50;

    bool Init(TConstArrayView<FVector3f> Points,TConstArrayView<uint32> Indices,TConstArrayView<FVector3f> Garment,int32 N)
    {
        if (N!=13348 || Garment.Num()!=640) return false;
        auto Center=[&](int32 Row){
            FVector3f C(0);
            for (int32 I=0; I<32; ++I) C+=Garment[320+32*Row+I];
            return C/32.f;
        };
        const FVector3f O=Center(2), Axis=(Center(4)-Center(0)).GetSafeNormal();
        TBitArray<> Selected(false,N);
        for (int32 I=0; I<N; ++I)
        {
            const FVector3f Q=Points[I]-O;
            const float Z=Q|Axis, D=FMath::Abs(Z);
            const auto R=Q-Z*Axis;
            if (D>=8.5f || R.SizeSquared()>25.f) continue;
            const float W=1.f-FMath::SmoothStep(6.f,8.5f,D);
            const float Rim=FMath::SmoothStep(3.3f,5.6f,D)*(1.f-FMath::SmoothStep(5.6f,8.5f,D));
            Sites.Add({I,R.GetSafeNormal(),W,Rim});
            Selected[I]=true;
        }
        for (int32 I=0; I<Indices.Num(); I+=3)
        {
            const int32 A=Indices[I], B=Indices[I+1], C=Indices[I+2];
            if (A<N && (Selected[A] || Selected[B] || Selected[C])) Faces.Emplace(A,B,C);
        }
        return !Faces.IsEmpty();
    }

    FVector3f Bound(const FSite& Site,const FMatrix44f& Pose,FVector3f X) const
    {
        const FVector3f U=Free[Site.Id], Normal=Pose.TransformVector(Site.Radial);
        const float D=(X-U)|Normal;
        const FVector3f T=X-U-D*Normal;
        FVector3f Delta(0);
        if (Depth>0 && D < -Depth) Delta+=(-Depth-D)*Normal;
        if (Slide>0 && T.SizeSquared()>Slide*Slide) Delta+=T*(Slide/T.Size()-1.f);
        return Site.Weight*Delta;
    }

    void AddRim(TArray<FVector3f>& X,const FMatrix44f& Pose,float Height) const
    {
        for (const auto& Site:Sites)
            X[Site.Id]+=FVector3f(Pose.TransformVector(Site.Radial))*(Height*Site.Rim);
    }

    void Measure(const TArray<FVector3f>& X,const FMatrix44f& Pose)
    {
        // Outside the selected patch, both surfaces are identical. All
        // unaffected tetrahedra cancel, including the open patch boundary.
        const FVector3d Origin(X[Sites[0].Id]);
        auto Volume=[&](const TArray<FVector3f>& Y){
            double Sum=0;
            for (const FIntVector& F:Faces)
            {
                const FVector3d A=FVector3d(Y[F.X])-Origin, B=FVector3d(Y[F.Y])-Origin, C=FVector3d(Y[F.Z])-Origin;
                Sum+=A|(B^C);
            }
            return Sum/6.;
        };
        const double Base=Volume(X);
        Scratch=X;
        for (const auto& S:Sites) Scratch[S.Id]=FMath::Lerp(X[S.Id],Free[S.Id],S.Weight);
        const double Original=Volume(Scratch);
        auto Gain=[&](float H){
            Scratch=X;
            AddRim(Scratch,Pose,H);
            return Volume(Scratch)-Base;
        };
        const double Sign=Gain(.1f)>0 ? 1. : -1.;
        const double Lost=FMath::Max(0.,Sign*(Original-Base));
        auto Height=[&](double Ratio){
            if (Lost<.001) return 0.f;
            float L=0,H=.6f;
            for (int32 I=0; I<13; ++I)
            {
                const float M=(L+H)*.5f;
                if (Sign*Gain(M)<Lost*Ratio) L=M; else H=M;
            }
            return (L+H)*.5f;
        };
        Samples.Add({float(Lost),Height(.25),Height(.5)});
    }
};
}
