#pragma once
#include "CoreMinimal.h"

namespace TRPNative
{
struct FBodyStiffness
{
    static constexpr int32 Minimum=9, Maximum=15, Uniform=12;
    TArray<FString> Keys, Titles;
    TArray<int32> Defaults, Levels;
    TArray<float> Weights;
    bool Load(const FString& Dir);
    TArray<int32> Depths,DefaultDepths;
    TArray<float> BakeThickness() const;
    bool Read(const FString& Path);
    bool Save(const FString& Path) const;
    TArray<uint8> Bake() const;
};

struct FWholeState;
struct FBodyTuning
{
    FBodyTuning();
    ~FBodyTuning();
    FBodyTuning& operator=(FBodyTuning&&);
    FBodyStiffness Map;
    FString Dir, Status, Sizes, NextBody;
    TArray<TArray<FVector3f>> History;
    bool Combined=false,Core=true,Gravity=false,DepthMode=false,Bands=false;
    int32 Material=0,Response=0;
    bool Backstop=false,Ordered=false;
    int32 MassPreset=0, SpringPreset=0;
    void CycleSprings()
    {
        SpringPreset=(SpringPreset+1)%5;
        if (SpringPreset) Core=false;
    }
    void CycleSupport()
    {
        // Inner mesh -> free skin -> native backstop -> inner mesh.
        const bool Free=!Core && !Backstop;
        Core=Backstop;
        if (Core) SpringPreset=0;
        Backstop=Free;
    }
    FString FitPath(int32 Fabric,int32 Cut) const;
    bool Available(int32 Fabric,int32 Cut) const;
    bool Blocked=false, CuffStudy=false;
    int32 Recovery=0, DepthMM=0, SlideMM=0, ShownRecovery=-1;
    float LostML=0, RimMM=0;
    float Bust=0, Waist=0;
    float Carry=0, Friction=.5f;
    int32 Width=100;
    FString ProfilePath() const { return (Sizes.IsEmpty()?Dir:Sizes)/TEXT("stiffness.txt"); }
    TUniquePtr<FWholeState> State;
    TArray<uint8> Keep, Applied;
    TArray<float> Surface;
    TArray<FVector3f> Other;
    FVector3f Center, Axis[3];
    int32 Frame=0, Target=90, Zone=0;
    bool Dirty=false, ShowMap=false, Baseline=false;
    double Delay=0;
    bool Load(const FString& Path);
    bool Advance(float Seconds,bool Play,TArray<FVector3f>& Output);
    void Edit(int32 Level);
    void Preset(bool Flat);
    void Store(bool Write);
    bool Restart();
};
}
