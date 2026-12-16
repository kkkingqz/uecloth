#pragma once
#include "CoreMinimal.h"
#include "FitDisplay.h"

class UGameViewportClient;
class SWidget;

namespace TRPRoom
{
struct FChoice { FString Key, Title, Sizes; };
struct FPair { int32 Body, Garment; FString File; };
struct FClip { FString Key, Title; int32 Start, End; };
struct FCatalog
{
    FString Root;
    TArray<FChoice> Bodies, Garments;
    TArray<FPair> Pairs;
    TArray<FClip> Clips;
    bool Load(const FString& Path);
    int32 Find(int32 Body,int32 Garment) const;
};

enum EField : int32
{
    Warp, Weft, Bias, Bend, Density, Damping, SpringDamping, Friction, Thickness,
    Pressure, Cap, Volume, Attack, Recovery, Gain, Frequency, Drag, Travel,
    FieldCount
};
struct FField
{
    const TCHAR* Key;
    const TCHAR* Label;
    float Default, Min, Max;
    bool Log=false;
    float ToSlider(float Value) const;
    float FromSlider(float Alpha) const;
};
extern const FField Fields[FieldCount];
struct FParameters
{
    float V[FieldCount];
    FParameters();
    bool SameCloth(const FParameters& Other) const;
    bool Write(const FString& Path,const FString& Context) const;
    bool Read(const FString& Path);
};

struct FSimulation
{
    TArray<FVector3f> Body, Cloth, Links;
    TArray<int32> Surface[4], Outer;
    float Ground=0, DepthMm=0, RiseMm=0, Mass=0;
    int32 Pins=0;
    double StepMs=0;
    virtual ~FSimulation()=default;
    virtual bool Step(int32 Sample)=0;
    virtual void Tune(const FParameters& P)=0;
    static TUniquePtr<FSimulation> Create(const FCatalog& Data,int32 Index,const FParameters& P);
};

struct FRoom
{
    FCatalog Data;
    FString ProfileDir, Message;
    TUniquePtr<FSimulation> Sim;
    TRPNative::FFitDisplay Display;
    TRPNative::FSceneModel Model;
    FParameters Active, Edit;
    int32 Pair=0, Clip=INDEX_NONE, Frame=0, Settle=0;
    double Time=0;
    float Rate=1;
    bool Loop=false, Paused=false, Failed=false, HideCloth=false;
    const FPair& Current() const { return Data.Pairs[Pair]; }
    bool Pending() const { return !Active.SameCloth(Edit); }
    bool Busy() const { return Clip!=INDEX_NONE || Settle>0; }
    bool Load(int32 Index,const FParameters& P);
    void Adjust(int32 I,float Value);
    void Play(int32 Index);
    void Pause();
    void Step();
    void Tick(float Seconds);
    void Profile(const FString& Slot,bool Save);
    void Camera(bool Close);
    void ShowCloth();
    void Render(bool Rebuild);
    bool Exercise();
};
TSharedRef<SWidget> Panel(FRoom& Room);
bool Start(UWorld* World,const FString& Path);
void Tick(UWorld* World,float Seconds);
void End();
}
