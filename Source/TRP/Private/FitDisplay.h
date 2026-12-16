#pragma once
#include "CuffScene.h"
#include "BodyStiffness.h"
#include "ShirtMesh.h"

class UProceduralMeshComponent;
class UMaterialInterface;
class ACameraActor;
class UExponentialHeightFogComponent;
namespace TRPNative
{
struct FFitDisplay
{
    UProceduralMeshComponent* Mesh = nullptr;
    UExponentialHeightFogComponent* Fog = nullptr;
    ACameraActor* Camera = nullptr;
    TArray<FVector> Points, Normals;
    TArray<FVector> Coordinates;
    TArray<int32> Moving;
    TArray<TArray<int32>> Neighbors;
    TArray<FVector> Smoothed;
    struct FSection
    {
        TArray<int32> Source, Indices;
        TArray<FVector> Vertices, Normals;
    };
    FSection Parts[7];
    // Each display vertex added by subdivision inherits the motion of its edge.
    TArray<FVector3f> Frames, Links;
    static constexpr int32 Originals=13718, Last=720, SleeveRows=41;
    int32 Stride=0;
    FShirtMesh Shirt;
    bool HasShirt() const { return Shirt.Count>0; }
    bool HasSleeve() const { return Stride==Originals+480+SleeveRows*Sides; }
    double Playhead=0;
    int32 Selected=0, Rendered=INDEX_NONE;
    bool Playing=true;
    FVector Follow[3];
    bool Replay() const { return !Frames.IsEmpty(); }
    void Seek(double Frame) { Playhead=Frame; Playing=false; }
    TUniquePtr<FBodyTuning> Tuning;
    TArray<FSection> Heat;
    // A visual reference for one pose on the same figure and garment topology.
    TArray<FVector3f> Reference;
    int32 ReferenceFrame=INDEX_NONE;
    bool ShowReference=false;
    bool Compare(bool Capture);
    bool MapVisible=false;
    bool LoadTuning(const FString& Dir,int32 Count);
    bool LoadLinks(const FString& Dir,int32 Count);
    void UpdateHeat(bool Rebuild);
    bool LoadReplay(const FString& Path, int32 Count);
    void UpdateReplay(const FSceneModel& Model);
    void Publish(bool First);
    int32 FabricStart[3]={}, FabricSegments[3]={};
    int32 BandStart = 0;
    int32 Region = -1;
    float Base = 30, Drive = .74f;
    bool Rebind(const FSceneModel& Model);
    float Minimum() const { return Region<0 ? 26.f : FMath::CeilToFloat(Base*.82f*10)/10; }
    float Maximum() const { return Region<0 ? 32.f : FMath::FloorToFloat(Base*1.06f*10)/10; }
    void ResetFit() { Target=Base; Drive=.74f; View(Arm); }
    bool SwitchBody(FSceneModel& M,const FString& Path);
    bool BuildSections(const FSceneModel& M,const FCuffSimulation* Simulation,UMaterialInterface* Material);
    bool SetupStudio(UWorld* World,bool ExtraLights);
    void BindSections(const TArray<int32>* Faces,UMaterialInterface* Material,const FLinearColor* Fabric=nullptr);
    double StudioHeight=0;
    void PositionCamera(FVector Focus,FVector Up,FVector Direction,FRotator Rotation,double Height,double Aspect,int32 H);
    bool Setup(UWorld* World, const FSceneModel& Model, const FCuffSimulation* Sim);
    void UpdateMesh(const FSceneModel& Model, const FCuffSimulation& Sim, bool First = false);
    void UpdateCamera(UWorld* World, const FSceneModel& Model);
    bool Arm = false;
    float Angle = 0, Elevation = 0;
    double Zoom = 1, PixelScale = 0;
    FVector PanOffset = FVector::ZeroVector;
    void Pan(double X, double Y);
    void Scroll(double WheelDelta)
    {
        const double Next = Zoom*FMath::Pow(.88,WheelDelta);
        if (Next>0 && FMath::IsFinite(Next)) Zoom=Next;
    }
    float Target = 30, Measured = 0;
    void View(bool Close)
    {
        Arm = Close;
        Angle = 0;
        Elevation = Replay() && Arm && Selected==1 ? 29.f : 0.f;
        Zoom = 1;
        PanOffset = FVector::ZeroVector;
    }
};
}
