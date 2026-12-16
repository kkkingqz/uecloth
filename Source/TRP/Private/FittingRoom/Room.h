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
struct FMove { FString Track; int32 Index; FString Title; };
struct FOptions
{
    int32 Response=2, Material=1;
    bool Deep=false, Coupled=true, Fresh=false, Straight=false;
    int32 Kinematics=0;
    bool PullBack=false;
    FString Track;
};
struct FCatalog
{
    FString Root, Mode;
    bool Static() const {return Mode==TEXT("search") || Mode==TEXT("bounded") || Mode==TEXT("volume");}
    bool Grid() const {return Mode==TEXT("map");}
    bool Still() const {return Grid() || Mode==TEXT("pose");}
    bool Animated() const {return !Still() && !Static();}
    bool FreshOnly() const {return Mode==TEXT("drape");}
    bool Upper() const {return FreshOnly() || Mode==TEXT("motion") || Mode==TEXT("combo");}
    TArray<FChoice> Bodies, Garments;
    TArray<FPair> Pairs;
    TArray<FClip> Clips;
    bool Load(const FString& Path,const FString& Lab=TEXT("catalog"));
    int32 Find(int32 Body,int32 Garment) const;
};

enum EField : int32
{
    Warp, Weft, Bias, Bend, Density, Damping, SpringDamping, Friction, Thickness,
    Pressure, Cap, Volume, Attack, Recovery, Gain, Frequency, Drag, Travel,
    InertiaScale, Chest, Abdomen, UpperArm, Thigh, FieldCount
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
    int32 Pins=0, Substeps=4, Hits=0, Rings=0;
    float Ratio=0, TravelMm=0, Height=0;
    bool Removed=false, Placed=true, Moving=false;
    FVector3d ZoneCm[7]{};
    virtual void Kick(FVector3d Axis)=0;
    FString Kind;
    FOptions Options;
    double StepMs=0;
    bool Drive=false;
    int32 PullStep=0;
    float GripMm=0,RearMm=0;
    virtual ~FSimulation()=default;
    virtual bool Step(int32 Sample)=0;
    virtual void Tune(const FParameters& P)=0;
    static TUniquePtr<FSimulation> Create(const FCatalog& Data,int32 Index,const FParameters& P,FOptions Options={});
};

struct FRoom
{
    FCatalog Data;
    TArray<FVector3f> TrimLinks;
    void TrimEdges(TArray<int32>* Faces,int32 Base,const TSet<int32>& Rim);
    FOptions Options;
    TArray<FChoice> Labs, Figures, Wardrobe;
    TArray<FCatalog> Library;
    FString PreferredMethod;
    FString BodyKey() const {return Data.Bodies[Current().Body].Key;}
    FString GarmentKey() const {return Data.Garments[Current().Garment].Key;}
    FString Track() const {return Options.Track.IsEmpty()?Data.Mode:Options.Track;}
    bool IndexResources();
    const FCatalog* Source(const FString& Mode) const;
    int32 Lookup(const FString& Mode,const FString& Body,const FString& Garment) const;
    FString Resolve(const FString& Body,const FString& Garment,const FString& Mode={}) const;
    bool Choose(FString Body,FString Garment,FString Mode={});
    TArray<FMove> Moves() const;
    void PlayFrom(const FMove& Move);
    bool CheckWardrobe();
    bool CheckDrape();
    bool Refresh=false, Ended=false;
    int32 Warmup=0;
    FString Adapter;
    double GpuMs=0;
    bool Hardware=false;
    bool Switch(const FString& Mode);
    void Configure(FOptions New);
    void Aim(int32 Part);
    bool CheckStage8();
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
    bool Busy() const { return !Ended && (Clip!=INDEX_NONE || Settle>0 || Warmup>0); }
    bool Load(int32 Index,const FParameters& P,int32 Pull=-1);
    bool Comparisons=false;
    int32 ArchiveOsc=0,TrialK=100,TrialMu=5,TrialResponse=2;
    TMap<FString,FString> Results;
    void ReadResults();
    bool RunPull(bool Drive);
    bool OscillationPreset(int32 Id);
    void Adjust(int32 I,float Value);
    void Kick(bool Side);
    static constexpr float Levels[]={.035f,1.f,2.5f,5.f};
    void Strength(int32 Level);
    bool CheckOscillation();
    bool CheckHem();
    bool CheckBasics();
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
