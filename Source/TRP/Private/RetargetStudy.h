// V06.1. Editor-only replay on the reference skeleton of the transient V01 mesh.
#pragma once
#include "CoreMinimal.h"
#include "TwoBoneIK.h"

namespace TRPRetarget
{
struct FLeg
{
    int32 Hip, Knee, Ankle;
};

inline void Forward(const TArray<int32>& Parents,const TArray<FVector>& Rest,
                    const TArray<FQuat>& Rotation,FVector Travel,TArray<FVector>& P)
{
    P[0]=Rest[0]+Travel;
    for (int32 I=1;I<Rest.Num();++I)
    {
        int32 Parent=Parents[I];
        P[I]=P[Parent]+Rotation[Parent].RotateVector(Rest[I]-Rest[Parent]);
    }
}

// Rotation deltas in the common rest axes. Only the two articulated links
// change direction. Keep the foot orientation and rotate each helper with its link.
inline void Place(const FLeg& Leg,const FVector& Goal,const TArray<FVector>& P,TArray<FQuat>& R)
{
    const FVector Hip=P[Leg.Hip],Knee=P[Leg.Knee],Ankle=P[Leg.Ankle];
    if (Ankle.Equals(Goal,1.e-6)) return;
    FVector Joint,End;
    AnimationCore::SolveTwoBoneIK(Hip,Knee,Ankle,Knee,Goal,Joint,End,false,1.,1.);
    const FQuat Upper=FQuat::FindBetweenVectors(Knee-Hip,Joint-Hip);
    const FQuat Lower=FQuat::FindBetweenVectors(Ankle-Knee,End-Joint);
    for (int32 I=Leg.Hip;I<Leg.Ankle;++I)
        R[I]=((I<Leg.Knee?Upper:Lower)*R[I]).GetNormalized();
}

template<class FSample>
bool Study(const FString& Track,const FString& Output,const TArray<FString>& Names,
           const TArray<int32>& Parents,const FReferenceSkeleton& Ref,FSample Sample)
{
    const int32 N=Names.Num();
    if (N!=Ref.GetNum() || N!=Parents.Num()) return false;
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*Track));
    if (!File) return false;
    int32 Magic=0,Count=0,Frames=0,Rate=0;
    *File << Magic << Count << Frames << Rate;
    if (Magic!=602 || Count!=N || Frames<1 || Frames>60000 || Rate!=60 ||
        File->TotalSize()!=16+16LL*N+int64(Frames)*(24+16*N)) return false;
    TArray<FVector> Source,Target,SrcP,P;
    TArray<FTransform> Bind;
    TArray<FQuat> Base,R;
    TArray<FMatrix44f> Pose;
    for (int32 I=0;I<N;++I)
    {
        int32 Parent=0;
        FVector3f Head;
        *File << Parent << Head;
        if (File->IsError() || Head.ContainsNaN() || Parent!=Parents[I] ||
            Ref.GetParentIndex(I)!=Parent || Ref.GetBoneName(I)!=FName(*Names[I])) return false;
        const FTransform& Local=Ref.GetRefBonePose()[I];
        Bind.Add(I==0?Local:Local*Bind[Parent]);
        Source.Add(FVector(Head));
        Target.Add(Bind.Last().GetTranslation());
    }
    TArray<FLeg> Legs;
    for (const FString& Side : {FString(TEXT(".L")),FString(TEXT(".R"))})
    {
        const FLeg Leg{Names.Find(TEXT("upperleg01")+Side),Names.Find(TEXT("lowerleg01")+Side),
                       Names.Find(TEXT("foot")+Side)};
        if (Leg.Hip<1 || Leg.Knee!=Leg.Hip+2 || Leg.Ankle!=Leg.Knee+2) return false;
        for (int32 I=Leg.Hip+1;I<=Leg.Ankle;++I)
            if (Parents[I]!=I-1) return false;
        Legs.Add(Leg);
    }
    auto Height=[&Legs](const TArray<FVector>& H)
    {
        double Sum=0;
        for (const FLeg& L:Legs) Sum+=H[L.Hip].Z-H[L.Ankle].Z;
        return Sum*.5;
    };
    if (Height(Source)<=0 || Height(Target)<=0) return false;
    const double Scale=Height(Target)/Height(Source);
    TUniquePtr<FArchive> Result(IFileManager::Get().CreateFileWriter(*Output));
    if (!Result) return false;
    Base.SetNum(N);
    SrcP.SetNum(N);
    P.SetNum(N);
    Pose.SetNum(N);
    int32 Samples=0;
    for (int32 K=0;K<Frames;++K)
    {
        FVector3f Root;
        int32 Inspect=0;
        float Effector[2]={};
        *File << Inspect << Root << Effector[0] << Effector[1];
        for (float W:Effector) if (!(W>=0 && W<=1)) return false;
        if (Root.ContainsNaN() || (Inspect!=0 && Inspect!=1)) return false;
        for (int32 I=0;I<N;++I)
        {
            FQuat4f Q;
            *File << Q;
            if (File->IsError() || !Q.IsNormalized()) return false;
            Base[I]=((I==0?FQuat::Identity:Base[Parents[I]])*FQuat(Q)).GetNormalized();
        }
        Forward(Parents,Source,Base,FVector(Root),SrcP);
        for (int32 Mode=0;Mode<4;++Mode)
        {
            R=Base;
            const FVector Travel=FVector(Root)*(Mode==0?1.:Scale);
            Forward(Parents,Target,R,Travel,P);
            if (Mode>=2)
            {
                for (int32 Side=0;Side<Legs.Num();++Side)
                {
                    const FLeg& L=Legs[Side];
                    const FVector Goal=Target[L.Ankle]+(SrcP[L.Ankle]-Source[L.Ankle])*Scale;
                    const double Weight=Mode==2?1.:Effector[Side];
                    Place(L,FMath::Lerp(P[L.Ankle],Goal,Weight),P,R);
                }
                Forward(Parents,Target,R,Travel,P);
            }
            for (int32 I=0;I<N;++I)
            {
                Pose[I]=FMatrix44f(FTransform(R[I],P[I]-R[I].RotateVector(Target[I])).ToMatrixNoScale());
                if (Pose[I].ContainsNaN()) return false;
            }
            Result->Serialize(Pose.GetData(),N*sizeof(FMatrix44f));
            if (Inspect)
            {
                if (!Sample(Pose)) return false;
                ++Samples;
            }
        }
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_RETARGET frames=%d samples=%d scale=%.7f"),Frames,Samples,Scale);
    return File->AtEnd() && Result->Close();
}
}
