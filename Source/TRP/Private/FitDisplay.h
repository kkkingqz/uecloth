#pragma once
#include "CuffScene.h"

class UProceduralMeshComponent;
class UMaterialInterface;
class ACameraActor;
namespace TRPNative
{
struct FFitDisplay
{
    UProceduralMeshComponent* Mesh = nullptr;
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
    int32 BandStart = 0;
    int32 Region = -1;
    float Base = 30, Drive = .74f;
    bool Rebind(const FSceneModel& Model);
    float Minimum() const { return Region<0 ? 26.f : FMath::CeilToFloat(Base*.82f*10)/10; }
    float Maximum() const { return Region<0 ? 32.f : FMath::FloorToFloat(Base*1.06f*10)/10; }
    void ResetFit() { Target=Base; Drive=.74f; View(Arm); }
    bool Setup(UWorld* World, const FSceneModel& Model, const FCuffSimulation& Sim);
    void UpdateMesh(const FSceneModel& Model, const FCuffSimulation& Sim, bool First = false);
    void UpdateCamera(UWorld* World, const FSceneModel& Model);
    bool Arm = false;
    float Angle = 0, Elevation = 0, Zoom = 1;
    float Target = 30, Measured = 0;
    void View(bool Close) { Arm = Close; Angle = Elevation = 0; Zoom = 1; }
};
}
