#include "FitDisplay.h"
#include "ProceduralMeshComponent.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/LightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"

namespace TRPNative
{
// Periodic Catmull-Rom around the limb. Extend the last segment at the hems.
static FVector Interpolate(const FVector& A, const FVector& B, const FVector& C, const FVector& D, double T)
{
    return B + 0.5*T*((C-A) + T*(2*A-5*B+4*C-D + T*(3*(B-C)+D-A)));
}
static FVector Surface(TConstArrayView<FVector3f> X, int32 Rows, double U, double V)
{
    const int32 Cols = X.Num()/Rows;
    const int32 I = FMath::FloorToInt(U), J = FMath::Min(Rows-2, FMath::FloorToInt(V));
    const auto Ring = [&](int32 Row)
    {
        auto P = [&](int32 N) { return FVector(X[Row*Cols + (N + Cols) % Cols]); };
        return Interpolate(P(I-1), P(I), P(I+1), P(I+2), U-I);
    };
    const auto B = Ring(J), C = Ring(J+1);
    return Interpolate(J ? Ring(J-1) : 2*B-C, B, C, J+2 < Rows ? Ring(J+2) : 2*C-B, V-J);
}

constexpr int32 Around = 256;
constexpr int32 Across = 40;
static const FVector CenterOffset(10000,0,0);
static const FLinearColor Colors[] = {
    {0.60f,0.325f,0.20f}, {0.025f,0.042f,0.074f}, {0.025f,0.145f,0.19f}, {0.15f,0.58f,0.56f},
    {0.75f,0.105f,0.028f}, {0.97f,0.52f,0.17f}, {0.29f,0.029f,0.012f}
};

bool FFitDisplay::Rebind(const FSceneModel& M)
{
    Moving.Reset();
    Coordinates.Reset();
    if (!M.Regions.IsEmpty())
    {
        Region=M.Active;
        Target=Base=M.Regions[Region].Length;
    }
    for (int32 I=0; I<BandStart; ++I)
    {
        Points[I]=M.Body[I];
        const FVector D=Points[I]-M.Center;
        const double X=D|M.Axis[0], Y=D|M.Axis[1], Z=D|M.Axis[2];
        if (FMath::Abs(Z)>=6) continue;
        const double U=FMath::Atan2(Y,X)*(M.Pose.Num()/SkinRows)/(2*UE_DOUBLE_PI);
        // Exclude other limbs crossing the same plane.
        if (Region<0 ? X*X+Y*Y>=8.5*8.5 :
            FMath::Abs(Surface(M.Pose,SkinRows,U,Z+6).Size2D()-FMath::Sqrt(X*X+Y*Y))>1.2) continue;
        Moving.Add(I);
        Coordinates.Emplace(U,Z+6,FMath::SmoothStep(0.,1.75,6.-FMath::Abs(Z)));
    }
    Smoothed.SetNumUninitialized(Moving.Num());
    return !Moving.IsEmpty();
}

bool FFitDisplay::Setup(UWorld* World, const FSceneModel& M, const FCuffSimulation& Simulation)
{
    auto* Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    auto* Player = World->GetFirstPlayerController();
    auto* Actor = World->SpawnActor<AActor>();
    Camera = World->SpawnActor<ACameraActor>();
    if (!Actor || !Camera || !Material || !Player) return false;
    Mesh = NewObject<UProceduralMeshComponent>(Actor);
    Actor->SetRootComponent(Mesh);
    Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Mesh->RegisterComponent();
    Actor->SetActorLocation(CenterOffset);
    Points = M.Body;
    BandStart = Points.Num();
    if (!Rebind(M)) return false;
    Neighbors.SetNum(BandStart);
    for (int32 K=0; K<M.Faces[0].Num(); K+=3)
        for (int32 J=0; J<3; ++J)
            Neighbors[M.Faces[0][K+J]].Add(M.Faces[0][K+(J+1)%3]);
    // Turn the band back into the contact gap at both edges. These rounded
    // hems and the narrow ribs are display geometry, outside the solver.
    Points.AddZeroed(Around*(Across+5));
    TArray<int32> Faces[7];
    for (int32 Part=0; Part<4; ++Part) Faces[Part] = M.Faces[Part];
    for (int32 R=-2; R<Across+2; ++R)
    {
        const int32 Side = FMath::Min(R, Across-1-R);
        const int32 Slot = Side < 1 ? 6 : (Side == 3 || Side == 5 ? 5 : 4);
        for (int32 I=0; I<Around; ++I)
        {
            const int32 A = BandStart + (R+2)*Around + I;
            const int32 B = A-I + (I+1)%Around;
            Faces[Slot].Append({A,B,B+Around,A,B+Around,A+Around});
        }
    }
    for (int32 S=0; S<7; ++S)
    {
        FSection& Section = Parts[S];
        TArray<int32> Map;
        Map.Init(INDEX_NONE, Points.Num());
        for (int32 Vertex : Faces[S])
        {
            if (Map[Vertex] == INDEX_NONE) Map[Vertex] = Section.Source.Add(Vertex);
            Section.Indices.Add(Map[Vertex]);
        }
        Section.Vertices.SetNumUninitialized(Section.Source.Num());
        Section.Normals.SetNumUninitialized(Section.Source.Num());
        auto* Instance = UMaterialInstanceDynamic::Create(Material, Mesh);
        Instance->SetVectorParameterValue(TEXT("Color"), Colors[S]);
        Mesh->SetMaterial(S, Instance);
    }
    UpdateMesh(M, Simulation, true);
    auto* Floor = World->SpawnActor<AStaticMeshActor>();
    if (!Floor) return false;
    auto* Plane = Floor->GetStaticMeshComponent();
    Plane->SetMobility(EComponentMobility::Movable);
    Plane->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Plane->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder")));
    Floor->SetActorLocation(CenterOffset-FVector(0,0,2.1));
    Floor->SetActorScale3D(FVector(1.85,1.85,0.04));
    auto* FloorMaterial = Plane->CreateDynamicMaterialInstance(0,Material);
    if (!FloorMaterial) return false;
    FloorMaterial->SetVectorParameterValue(TEXT("Color"),FLinearColor(.034f,.048f,.072f));
    auto* Backdrop = World->SpawnActor<AExponentialHeightFog>();
    if (!Backdrop) return false;
    auto* Fog = Backdrop->GetComponent();
    Fog->SetStartDistance(1400);
    Fog->SetFogInscatteringColor(FLinearColor(.023f,.035f,.055f));
    Fog->SetFogHeightFalloff(.01f);
    Fog->SetFogDensity(.03f);

    auto Light = [&](FRotator Rot, float Power, FLinearColor Color, bool Shadows)
    {
        auto* L = World->SpawnActor<ADirectionalLight>(CenterOffset, Rot);
        if (!L) return false;
        auto* C = L->GetLightComponent();
        C->SetMobility(EComponentMobility::Movable);
        C->SetLightColor(Color);
        C->SetIntensity(Power);
        C->SetCastShadows(Shadows);
        return true;
    };
    if (!Light({-35,53,0},4.4f,{1.f,.92f,.84f},true)
        || !Light({5,133,0},2.6f,{.70f,.85f,1.f},false)
        || !Light({-20,-98,0},3.3f,{.75f,.89f,1.f},false)) return false;
    if (!Light({-9,86,0},1.7f,{.87f,.94f,1.f},false)) return false;
    auto* Lens = Camera->GetCameraComponent();
    Lens->SetFieldOfView(42);
    Lens->bConstrainAspectRatio = false;
    Lens->bOverrideAspectRatioAxisConstraint = true;
    Lens->SetAspectRatioAxisConstraint(AspectRatio_MaintainXFOV);
    auto& PP = Lens->PostProcessSettings;
    PP.bOverride_AutoExposureMinBrightness = PP.bOverride_AutoExposureMaxBrightness = true;
    PP.AutoExposureMinBrightness = PP.AutoExposureMaxBrightness = 1;
    PP.bOverride_AutoExposureBias = PP.bOverride_MotionBlurAmount = PP.bOverride_VignetteIntensity = true;
    PP.AutoExposureBias = PP.MotionBlurAmount = PP.VignetteIntensity = 0;
    UpdateCamera(World,M);
    Player->SetViewTarget(Camera);
    UE_LOG(LogTemp,Display,TEXT("TRP_FIT_MESH moving=%d display=%d"),Moving.Num(), Points.Num());
    return true;
}

void FFitDisplay::UpdateMesh(const FSceneModel& M, const FCuffSimulation& Simulation, bool First)
{
    Measured = Simulation.PerimeterCm();
    const auto P = Simulation.Positions();
    for (int32 K=0; K<Moving.Num(); ++K)
    {
        const auto T = Coordinates[K];
        const int32 I = Moving[K];
        const FVector New = M.World(Surface(P.Slice(0,M.Pose.Num()),SkinRows,T.X,T.Y));
        Points[I] = FMath::Lerp(M.Body[I],New,T.Z);
    }
    const int32 Cols = M.Pose.Num()/SkinRows;
    const auto Band = P.Slice(M.Pose.Num(),BandRows*Cols);
    for (int32 R=-2; R<=Across+2; ++R)
    {
        const int32 Side = FMath::Min(R,Across-R);
        const double V = FMath::Clamp(R,0,Across)*(BandRows-1.)/Across;
        for (int32 I=0; I<Around; ++I)
        {
            FVector Q = Surface(Band,BandRows,I*double(Cols)/Around,V);
            const double Rib = Side > 0 ? 0.009*FMath::Cos(UE_DOUBLE_PI*I/2) : 0.;
            Q += Q.GetSafeNormal2D() * (Side == -2 ? -.175 : Side == -1 ? -.075 : .025 + Rib);
            if (Side == -1) Q.Z += R<0 ? -.032 : .032;
            Points[BandStart+(R+2)*Around+I] = M.World(Q);
        }
    }
    Normals.SetNumUninitialized(Points.Num());
    FMemory::Memzero(Normals.GetData(),Normals.Num()*sizeof(FVector));
    for (const auto& Part : Parts)
    {
        for (int32 K=0; K<Part.Indices.Num(); K+=3)
        {
            const int32 A=Part.Source[Part.Indices[K]], B=Part.Source[Part.Indices[K+1]], C=Part.Source[Part.Indices[K+2]];
            const FVector N=(Points[C]-Points[A]) ^ (Points[B]-Points[A]);
            Normals[A]+=N; Normals[B]+=N; Normals[C]+=N;
        }
    }
    // Subdivision preserves the original triangle planes. Filter only the
    // display normals to soften those edges, leaving measured positions intact.
    for (int32 I : Moving) Normals[I].Normalize();
    for (int32 Pass=0; Pass<5; ++Pass)
    {
        for (int32 K=0; K<Moving.Num(); ++K)
        {
            const int32 I = Moving[K];
            FVector N = Normals[I]*2;
            for (int32 J : Neighbors[I]) N += Normals[J].GetSafeNormal();
            Smoothed[K] = N.GetSafeNormal();
        }
        for (int32 K=0; K<Moving.Num(); ++K) Normals[Moving[K]] = Smoothed[K];
    }
    for (int32 S=0; S<7; ++S)
    {
        if (!First && S>0 && S<4 && Region<0) continue;
        auto& Part = Parts[S];
        for (int32 I=0; I<Part.Source.Num(); ++I)
        {
            Part.Vertices[I]=Points[Part.Source[I]];
            Part.Normals[I]=Normals[Part.Source[I]].GetSafeNormal();
        }
        if (First) Mesh->CreateMeshSection(S,Part.Vertices,Part.Indices,Part.Normals,{}, {}, {},false);
        else Mesh->UpdateMeshSection(S,Part.Vertices,Part.Normals,{}, {}, {});
    }
}

void FFitDisplay::UpdateCamera(UWorld* World, const FSceneModel& M)
{
    int32 W=0,H=0;
    World->GetFirstPlayerController()->GetViewportSize(W,H);
    const double Aspect = H>0 ? double(W)/H : 16./9.;
    const FVector Up = Arm ? M.Axis[2] : FVector::UpVector;
    const FVector Front = Arm ? M.Axis[0] : FVector(0,-1,0);
    const FVector Focus = Arm ? M.Center : FVector(0,0,Region<0 ? 94 : 84);
    const FVector Radial = Front.RotateAngleAxis(Angle,Up);
    const FVector Direction = Radial.RotateAngleAxis(Elevation,Radial ^ Up);
    const auto Rotation = FRotationMatrix::MakeFromXZ(-Direction, Up).Rotator();
    const double Detail = Region<0 ? 26. : FMath::Max(24.,Base*.58);
    const double Height = (Arm ? Detail : (Region<0 ? 272. : 250.))*Zoom;
    const double Distance = FMath::Max(Arm ? 20. : 125.,Height*Aspect/(2*FMath::Tan(FMath::DegreesToRadians(21.))));
    Camera->SetActorLocationAndRotation(CenterOffset+Focus-Up*(Height*.049)+Direction*Distance,Rotation);
}
}
