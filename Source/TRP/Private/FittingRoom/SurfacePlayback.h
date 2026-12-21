#pragma once
#include "Room.h"
#include "SurfaceChaos.h"
#include "ProceduralMeshComponent.h"

namespace TRPRoom
{
// One topology per surface. Stream evaluated positions in pairs, never in separate clocks.
struct FRecordedPart
{
    TArray<int32> Weld, Indices;
    TArray<FVector2f> RestUV, Pattern;
    TArray<FVector2D> UV, Marks, Kind;
    TArray<FVector3f> Raw;
    TArray<FVector> V, N, WeldedN;
    TArray<FProcMeshTangent> Tangent;
    TArray<FColor> Colors;
    bool Load(FArchive& In, int32 Id);
    bool Submit(UProceduralMeshComponent& Mesh, int32 Id, bool Check);
};

struct FRecordedClip
{
    FString Key, Label;
    int32 Count, SourceFrame;
    float Angle;
    int64 Offset;
    int32 Block;
};

struct FSurfacePlayback
{
#if WITH_EDITOR
    TSharedPtr<struct FFabricLab> Fabric;
    bool ShoulderLab=false, ShoulderPaused=false, ShoulderStep=false;
    float ShoulderGain=0;
    int32 ShoulderFrame=0;
#endif
    TUniquePtr<FArchive> Stream, TrackOut;
    TUniquePtr<FSurfaceChaos> Hybrid;
    FString ExportDir, WardrobeRoot;
    TArray<FString> Items, Titles, BodyKeys, BodyNames;
    FString MatrixRoot, BodyKey, FitNote;
    TSharedPtr<struct FStudioProfile> Profile;
    FString ProfileDir;
    bool PingPong=false, Reverse=false;
    bool Live=false, Zones=false, ReplaceMesh=false, Pending=false;
    double LastSolveMs=0., Speed=1., LoadMs=0., FrameMs=0., GpuMs=0., LastTick=0.;
    struct FResume
    {
        FString Figure, Garment;
        int32 Motion, Ready;
        TArray<FVector3f> Cache;
        TSharedPtr<FSurfaceSolve> Active;
    };
    TArray<FResume> Recent;
    void SuspendMotion();
    void ResumeMotion();
    void ToggleZones();
    bool PrepareView();
    bool Measure(UWorld* World);
    bool ChangePair(const FString& Figure, const FString& Key);
    bool ChangeItem(const FString& Key) { return ChangePair(BodyKey,Key); }
    FLinearColor Color{.11f,.41f,.91f};
    bool ReadTrack(const FString& Root);
    bool CheckWardrobe();
    int32 PreferredMode=0;
    int32 Mode=0;
    void SetMode(int32 Value)
    {
        if (Hybrid && (Value==3 || Mode==3)) Hybrid->Clip=INDEX_NONE;
        PreferredMode=Value;
        Mode=Hybrid?Value:0;
        Shown=-1;
    }
    FRecordedPart Parts[2];
    TArray<FRecordedClip> Clips;
    FString Body, Item, Title, Size, Capture;
    int64 Stride=0;
    int64 Shown=-1;
    int32 Clip=0, Frame=0, AuditFrame=0, Warm=0, Shot=0;
    double Clock=0;
    bool Playing=false, Loop=false, Grid=false, Audit=false;
    TRPNative::FFitDisplay& Display;
    UMaterialInstanceDynamic* Material=nullptr;
    explicit FSurfacePlayback(TRPNative::FFitDisplay& Studio): Display(Studio) {}
    const FRecordedClip& Current() const { return Clips[Clip]; }
    bool Load(const FString& Root);
    void Select(int32 Index, bool Play);
    void Seek(int32 Position);
    void Toggle();
    void ToggleGrid();
    bool Draw();
    void Advance(double Seconds);
    bool CheckPlayback();
    bool CheckHistory();
    bool Tick(UWorld* World, float Seconds);
    void Camera(UWorld* World, bool Matching);
};
TSharedRef<SWidget> SurfacePanel(FSurfacePlayback& Player);
}
