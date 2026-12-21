#if WITH_EDITOR
#include "AnnyIdle.h"
#include "SurfacePlayback.h"
#include "Misc/ScopeExit.h"

namespace TRPRoom
{
bool FAnnyIdle::FBinding::Load(FArchive& In,int32 Count,int32 Joints)
{
    int32 N=0, M=0;
    In << N << M;
    if (In.IsError() || N!=Count || N<=0 || M<N || M>Joints*N) return false;
    Offsets.SetNumUninitialized(N+1);
    Entries.SetNumUninitialized(M);
    In.Serialize(Offsets.GetData(),Offsets.Num()*sizeof(int32));
    In.Serialize(Entries.GetData(),M*sizeof(FEntry));
    if (In.IsError() || !In.AtEnd() || Offsets[0]!=0 || Offsets.Last()!=M) return false;
    for (int32 I=0; I<N; ++I)
        if (Offsets[I]>=Offsets[I+1]) return false;
    for (auto E:Entries)
        if (E.Joint<0 || E.Joint>=Joints || !FMath::IsFinite(E.Weight)) return false;
    return true;
}

void FAnnyIdle::FBinding::Evaluate(const TArray<FMatrix3x4>& Bones)
{
    Pose.SetNumUninitialized(Rest.Num());
    for (int32 I=0; I<Rest.Num(); ++I)
    {
        FVector3f X(0);
        for (int32 J=Offsets[I]; J<Offsets[I+1]; ++J)
        {
            const auto& E=Entries[J];
            X+=Bones[E.Joint].Point(Rest[I])*E.Weight;
        }
        Pose[I]=X;
    }
}

bool FAnnyIdle::Bind(FSurfacePlayback& P)
{
    if (!P.Stream || P.Current().Count<=36 || P.Parts[0].Raw.Num()!=68558 ||
        !P.Body.StartsWith(TEXT("Anny ")) || P.Item!=FPaths::GetCleanFilename(P.Item)) return false;
    // Повторно читаем стойку после смены версии посадки, даже если имя не изменилось.
    if (P.Body!=Body)
    {
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*(Root/(TEXT("Idle_")+P.Body.Right(1)+TEXT(".bin")))));
        if (!File) return false;
        Body.Reset();
        int32 Magic=0,Joints=0;
        *File << Magic << Frames << Joints << Lower << Upper;
        if (File->IsError() || Magic!=0x314c4449 || Frames<2 || Frames>10000 || (Joints!=104 && Joints!=163) ||
            Lower<0 || Lower>=Joints || Upper<0 || Upper>=Joints) return false;
        Current.SetNumUninitialized(Joints);
        Keys.SetNumUninitialized(Frames*Joints);
        File->Serialize(Keys.GetData(), Keys.Num()*sizeof(FMatrix3x4));
        if (!Skin.Load(*File,P.Parts[0].Raw.Num(),Joints)) return false;
        Body=P.Body;
    }
    if (P.Item!=Item)
    {
        Item.Reset();
        Cloth=FBinding();
        if (P.Parts[1].Raw.Num())
        {
            TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*(Root/(TEXT("Idle_")+P.Item+TEXT(".bin")))));
            if (!File || !Cloth.Load(*File,P.Parts[1].Raw.Num(),Current.Num())) return false;
        }
        Item=P.Item;
    }
    const int64 Saved=P.Stream->Tell();
    ON_SCOPE_EXIT { P.Stream->Seek(Saved); };
    P.Stream->Seek(P.Current().Offset+36*P.Stride);
    int32 Id=0;
    for (auto* Part:{&Skin,&Cloth})
    {
        Part->Rest.SetNumUninitialized(P.Parts[Id++].Raw.Num());
        if (Part->Rest.Num()) P.Stream->Serialize(Part->Rest.GetData(),Part->Rest.Num()*sizeof(FVector3f));
    }
    return !P.Stream->IsError();
}

void FAnnyIdle::Evaluate(double Phase)
{
    const double Frame=Phase*(Frames-1);
    const int32 I=FMath::Min(FMath::FloorToInt(Frame),Frames-2);
    const float Alpha=Frame-I;
    for (int32 J=0; J<Current.Num(); ++J)
    {
        const int32 K=I*Current.Num()+J;
        for (int32 R=0; R<3; ++R)
            Current[J].Row[R]=FMath::Lerp(Keys[K].Row[R],Keys[K+Current.Num()].Row[R],Alpha);
    }
    Skin.Evaluate(Current);
    Cloth.Evaluate(Current);
}

FVector3f FAnnyIdle::NeckPoint(const FVector3f& X) const
{
    return FMath::Lerp(Current[Lower].Point(X),Current[Upper].Point(X),.55f);
}

void FAnnyIdle::SwapPose(FSurfacePlayback& P)
{
    Swap(Skin.Pose,P.Parts[0].Raw);
    Swap(Cloth.Pose,P.Parts[1].Raw);
}
}
#endif
