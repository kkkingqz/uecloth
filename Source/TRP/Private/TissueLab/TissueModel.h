#pragma once
#if WITH_EDITOR
#include "CoreMinimal.h"

namespace TRPTissue
{
constexpr int32 NZone=9, NAnchor=16, NV=68558, NActive=26767;
constexpr float Dt=1.f/60;
enum EControl { amplitude, frequency, damping, inertia, gravity, limit, asymmetry, blend, extra, count };
enum EMode { Spring, Boost, Morph };
struct FSpec { const TCHAR *Key, *Label, *Tip; float Min, Max, Initial; };
extern const FSpec Spec[count];
extern const TCHAR* const Labels[NZone];
struct FSettings
{
    static constexpr float DefaultShoulderFollow=.25f;
    float ShoulderFollow=DefaultShoulderFollow;
    int32 Mode=Spring;
    float V[NZone][count]{};
    FSettings() { Reset(); }
    void Reset(int32 Zone=-1);
    void Preset(int32 Index);
    bool Save(const FString& Path) const;
    bool Load(const FString& Path);
};
struct FMatrix34
{
    float A[3][4];
    FVector3f Apply(FVector3f X,float W=1) const
    {
        auto Row=[&](int32 I){return A[I][0]*X.X+A[I][1]*X.Y+A[I][2]*X.Z+A[I][3]*W;};
        return {Row(0),Row(1),Row(2)};
    }
    FVector3f Local(FVector3f X) const
    {
        auto Col=[&](int32 J){return A[0][J]*X.X+A[1][J]*X.Y+A[2][J]*X.Z;};
        return {Col(0),Col(1),Col(2)};
    }
};
struct FJoint { float Id, A, B, Alpha, Mix; };
struct FClip { FString Key; TArray<FMatrix34> Data; int32 NBone=0; int32 Num() const { return Data.Num()/NBone; } };
struct FLink { int32 K; float Weight; };
struct FShoulderRig
{
    int32 Spine=INDEX_NONE;
    int32 Arm[2]{}, Breast[2]{};
    FVector HeadCm[2]{};
    bool Read(const FString& File,int32 Version);
    void Apply(FMatrix34* Pose,float Gain) const;
};
struct FBody
{
    FShoulderRig Shoulders;
    int32 NBone=0, Slots=0;
    TArray<FVector3f> Rest, Fields;
    TArray<int32> Faces, Active, Group, Bone, Starts, Dominant;
    TArray<uint8> Index;
    TArray<float> Skin;
    TArray<double> Coeff;
    TArray<FJoint> Joints;
    TArray<FClip> Clips;
    TArray<FLink> Links;
    bool Read(const FString& File,const TArray<FString>& Keys);
    FVector3f SkinPoint(int32 I,const FMatrix34* M,FVector3f P,float W) const;
};
struct FDrive;
struct FModel
{
    TSharedPtr<FDrive> Drive;
    FBody Body;
    FSettings Settings;
    FString Root;
    TArray<FString> Profiles,Keys;
    int32 Profile=0, Clip=0, Frame=0;
    TArray<FMatrix34> CurrentPose;
    TArray<FVector3f> Base, Points, Delta;
    FVector3f Raw[NAnchor], Accel[NAnchor], Extra[NAnchor];
    float Peak=0, PeakZone[NZone]{};
    bool Init(UWorld* World,const FString& Path);
    bool Select(int32 Index);
    bool Start(int32 Index);
    bool Advance(bool Surface=true);
    bool Pose(bool First,bool Surface=true);
    bool Seek(int32 Target,int32 From=0);
    bool Apply();
    int32 Last() const { return Body.Clips[Clip].Num()-1; }
    FMatrix34* Matrices() { return CurrentPose.GetData(); }
    const FMatrix34* Matrices() const { return CurrentPose.GetData(); }
};
bool Check(FModel& Model,const FString& Dir);
bool Tick(UWorld* World,const FString& Path,float Seconds);
void End();
}
#endif
