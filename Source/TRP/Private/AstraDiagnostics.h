#pragma once
#include "ShirtLimits.h"
#include "Chaos/PBDCollisionSpringConstraints.h"

namespace TRPNative::Astra
{
// Local Anny A study only. After mounting and holding, play only the
// lowerarm01.L subtree of the pre-existing pulse. Leave the leg at rest.
inline bool ElbowClip(TArray<FMatrix44f>& Pose,TArray<FMatrix44f>& World,int32 Bones)
{
    if (Bones!=104 || Pose.Num()!=721*Bones || World.Num()!=721) return false;
    for (int32 I=0; I<=150; ++I)
    {
        if (!World[I+465].Equals(FMatrix44f::Identity) || !World[90].Equals(FMatrix44f::Identity)) return false;
        for (int32 J=0; J<Bones; ++J)
        {
            if (!Pose[90*Bones+J].Equals(FMatrix44f::Identity)) return false;
            const bool Left=(J>=50 && J<=71);
            const auto& Source=Pose[(465+I)*Bones+J];
            if (Left && (!Source.Equals(Pose[(465+I)*Bones+50]) ||
                ((I==0 || I==150) && !Source.Equals(FMatrix44f::Identity)))) return false;
            if (I) Pose[(90+I)*Bones+J]=Left ? Source : FMatrix44f::Identity;
        }
        if (I) World[I+90]=World[90];
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_ASTRA_ELBOW source=465..615 bones=50..71 poses=90..240"));
    return !Pose[165*Bones+50].Equals(FMatrix44f::Identity);
}

// Diagnostic recording only. Candidate timer keys are NOT measured impulses.
inline bool Capture(FArchive& Out,int32 Tick,int32 Phase,int32 N,FShirtLimits& Limits,
    TArrayView<FShirtLimits::FPoint> X,const Chaos::Softs::FPBDCollisionSpringConstraints* C)
{
    if (!C || N!=13348 || X.Num()!=18608 || Limits.Before.Num()!=X.Num() ||
        Limits.VirtualStart.Num()!=X.Num()) return false;
    const auto& Timers=C->GetKinematicColliderTimers();
    TArray<int32> Keys;
    for (const int32 I:C->GetKinematicCollidingParticles())
    {
        if (!Timers.IsValidIndex(I) || I<N || I>=X.Num()) return false;
        for (const auto& T:Timers[I]) { Keys.Add(I); Keys.Add(T.Key); }
    }
    const auto& Pairs=C->GetConstraints();
    int32 Header[]={Tick,Phase,Keys.Num()/2,Pairs.Num()};
    Out.Serialize(Header,sizeof(Header));
    if (Keys.Num()) Out.Serialize(Keys.GetData(),4*Keys.Num());
    for (const auto& Q:Pairs)
    {
        int32 Quad[]={Q[0],Q[1],Q[2],Q[3]};
        Out.Serialize(Quad,sizeof(Quad));
    }
    for (auto P:{Limits.Before.GetData(),Limits.VirtualStart.GetData(),X.GetData()})
        Out.Serialize(P+N,12*(X.Num()-N));
    return !Out.IsError();
}
}
