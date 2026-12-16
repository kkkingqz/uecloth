#include "FitDisplay.h"
#include "Misc/FileHelper.h"
#include "ProceduralMeshComponent.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/LightComponent.h"
#include "Components/DirectionalLightComponent.h"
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

bool FFitDisplay::Setup(UWorld* World, const FSceneModel& M, const FCuffSimulation* Simulation)
{
    auto* Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    if (!Material || !SetupStudio(World,Replay()) || !BuildSections(M,Simulation,Material)) return false;
    UpdateCamera(World,M);
    UE_LOG(LogTemp,Display,TEXT("TRP_FIT_MESH moving=%d display=%d"),Moving.Num(), Points.Num());
    return true;
}

bool FFitDisplay::SetupStudio(UWorld* World,bool ExtraLights)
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
    Fog = Backdrop->GetComponent();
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
        if (Shadows) CastChecked<UDirectionalLightComponent>(C)->SetForwardShadingPriority(1);
        C->SetLightColor(Color);
        C->SetIntensity(Power);
        C->SetCastShadows(Shadows);
        return true;
    };
    if (!Light({-35,53,0},4.4f,{1.f,.92f,.84f},true)
        || !Light({5,133,0},2.6f,{.70f,.85f,1.f},false)
        || !Light({-20,-98,0},3.3f,{.75f,.89f,1.f},false)) return false;
    if (!Light({-9,86,0},1.7f,{.87f,.94f,1.f},false)) return false;
    // Keep the underside of the forearm and the back visible when orbiting.
    if (ExtraLights && (!Light({38,5,0},1.15f,{.94f,.96f,1.f},false)
        || !Light({-24,-95,0},1.65f,{1.f,.94f,.90f},false))) return false;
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
    Player->SetViewTarget(Camera);
    return true;
}

bool FFitDisplay::SwitchBody(FSceneModel& M,const FString& Path)
{
    FSceneModel Body;
    FFitDisplay Next;
    auto* Material=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    if (!Material || !Body.Load(Path/TEXT("Anny.trp")) ||
        !Next.LoadTuning(Path,Body.Body.Num()) || Next.Tuning->Map.Keys!=Tuning->Map.Keys) return false;

    // Body subdivision and swimwear topology vary by figure. Rebuild the
    // sections but retain the two objects referenced by Slate callbacks.
    auto& Live=*Next.Tuning;
    Live.Width=Tuning->Width;
    Live.Material=(Tuning->Bands || Live.Bands)?0:Tuning->Material;
    if (!Live.Bands && !Live.Available(Live.Material,Live.Width))
    {
        Tuning->Status=TEXT("Для этой фигуры нет посадки");
        return false;
    }
    Live.Gravity=Tuning->Gravity;
    Live.Core=Tuning->Core;
    Live.Backstop=Tuning->Backstop;
    Live.Ordered=Tuning->Ordered;
    Live.MassPreset=Tuning->MassPreset;
    Live.SpringPreset=Tuning->SpringPreset;
    Live.Response=Tuning->Response;
    Live.SlideMM=Tuning->SlideMM;
    Live.Map.Depths=Tuning->Map.Depths;
    Live.DepthMode=Tuning->DepthMode;
    Live.Carry=Tuning->Carry;
    Live.Friction=Tuning->Friction;
    Live.Zone=Tuning->Zone;
    Live.Map.Levels=Tuning->Map.Levels;
    Live.ShowMap=Tuning->ShowMap;
    Live.Target=FMath::Max(90,Tuning->Target);
    Live.Preset(Tuning->Baseline);
    if (!Live.Advance(0,false,Next.Frames)) return false;
    Next.Playhead=Live.Frame;
    Next.Angle=Angle;
    Next.Arm=Arm;
    Next.Selected=Selected;
    Next.Elevation=Elevation;
    Next.Zoom=Zoom;
    Next.PanOffset=PanOffset;
    Next.Mesh=Mesh;
    Next.Camera=Camera;
    Next.Fog=Fog;
    *Tuning=MoveTemp(Live);
    Next.Tuning=MoveTemp(Tuning);
    *this=MoveTemp(Next);
    M=MoveTemp(Body);
    Mesh->ClearAllMeshSections();
    UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_BODY %s width=%d"),*FPaths::GetCleanFilename(Path),Tuning->Width);
    return BuildSections(M,nullptr,Material);
}

bool FFitDisplay::BuildSections(const FSceneModel& M,const FCuffSimulation* Simulation,UMaterialInterface* Material)
{
    Points = M.Body;
    BandStart = Points.Num();
    if (!Replay() && !Rebind(M)) return false;
    Neighbors.SetNum(BandStart);
    for (int32 K=0; K<M.Faces[0].Num(); K+=3)
        for (int32 J=0; J<3; ++J)
            Neighbors[M.Faces[0][K+J]].Add(M.Faces[0][K+(J+1)%3]);
    if (Replay())
    {
        // Soften normal changes across the original faces, away from the head.
        for (int32 I=0; I<BandStart; ++I)
            if (M.Body[I].Z>55 && M.Body[I].Z<138 && !Neighbors[I].IsEmpty()) Moving.Add(I);
        Smoothed.SetNumUninitialized(Moving.Num());
    }
    // Turn the band back into the contact gap at both edges. These rounded
    // hems and the narrow ribs are display geometry, outside the solver.
    const int32 Bands=HasShirt()?0:Replay()?3:1;
    TArray<int32> Faces[7];
    for (int32 Part=0; Part<4; ++Part) Faces[Part] = M.Faces[Part];
    if (HasShirt()) Shirt.BuildDisplay(Points,Faces);
    for (int32 J=0; J<Bands; ++J)
    {
        // Four interpolated intervals per sleeve panel smooth the elbow silhouette.
        const int32 Segments=HasSleeve() && J==1 ? 4*(SleeveRows-1) : Across;
        FabricStart[J]=Points.AddZeroed(Around*(Segments+5));
        FabricSegments[J]=Segments;
        for (int32 R=-2; R<Segments+2; ++R)
        {
            const int32 Side=FMath::Min(R,Segments-1-R);
            const int32 Slot=Side<1 ? 6 : (Side==3 || Side==5 ? 5 : 4);
            for (int32 I=0; I<Around; ++I)
            {
                const int32 A=FabricStart[J]+(R+2)*Around+I;
                const int32 B=A-I+(I+1)%Around;
                Faces[Slot].Append({A,B,B+Around,A,B+Around,A+Around});
            }
        }
    }
    BindSections(Faces,Material);
    if (Replay()) UpdateReplay(M);
    else UpdateMesh(M, *Simulation, true);
    return true;
}

void FFitDisplay::BindSections(const TArray<int32>* Faces,UMaterialInterface* Material,const FLinearColor* Fabric)
{
    for (int32 S=0; S<7; ++S)
    {
        FSection& Section = Parts[S];
        Section = FSection();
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
        static const FLinearColor Knit[]={{.036f,.225f,.28f},{.018f,.07f,.125f},{.38f,.79f,.73f}};
        Instance->SetVectorParameterValue(TEXT("Color"),Fabric && S>=4 ? Fabric[S-4] : HasShirt() && S>=4 ? Knit[S-4] : Colors[S]);
        Mesh->SetMaterial(S, Instance);
    }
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
    Publish(First);
}

bool FFitDisplay::LoadReplay(const FString& Path, int32 Count)
{
    TArray<uint8> Data;
    if (Count<Originals || !FFileHelper::LoadFileToArray(Data,*Path)
        || Data.Num()<12) return false;
    int32 Header[3];
    FMemory::Memcpy(Header,Data.GetData(),12);
    if (Header[0]!=Originals || Header[1]!=Last+1 ||
        (Header[2]!=640 && Header[2]!=480+SleeveRows*Sides)) return false;
    Stride=Originals+Header[2];
    if (Data.Num()!=12+12*Stride*(Last+1)) return false;
    Frames.SetNumUninitialized(Stride*(Last+1));
    FMemory::Memcpy(Frames.GetData(),Data.GetData()+12,Data.Num()-12);
    for (const FVector3f& P:Frames) if (P.ContainsNaN() || P.SizeSquared()>1.e6f) return false;
    return LoadLinks(FPaths::GetPath(Path),Count);
}

bool FFitDisplay::LoadTuning(const FString& Dir,int32 Count)
{
    Tuning=MakeUnique<FBodyTuning>();
    Playing=false;
    if (!Tuning->Load(Dir) || !Tuning->Advance(0,false,Frames)) return false;
    Stride=Frames.Num();
    Playhead=Tuning->Frame;
    if (!Tuning->Bands && FParse::Param(FCommandLine::Get(),TEXT("TRPShirt")))
        return Shirt.Load(Dir) && Stride==Originals+Shirt.Count && LoadLinks(Dir,Count);
    return (Stride==Originals+640 || HasSleeve()) && LoadLinks(Dir,Count);
}

bool FFitDisplay::LoadLinks(const FString& Dir,int32 Count)
{
    TArray<uint8> Data;
    if (Count<Originals || !FFileHelper::LoadFileToArray(Data,*(Dir/TEXT("links.bin")))
        || Data.Num()!=12LL*(Count-Originals)) return false;
    Links.SetNumUninitialized(Count-Originals);
    FMemory::Memcpy(Links.GetData(),Data.GetData(),Data.Num());
    for (int32 I=0; I<Links.Num(); ++I)
    {
        const auto& L=Links[I];
        if (L.ContainsNaN() || L.X<0 || L.Y<0 || L.X>=I+Originals || L.Y>=I+Originals || L.Z<0 || L.Z>1) return false;
    }
    return true;
}

bool FFitDisplay::Compare(bool Capture)
{
    auto& Live=*Tuning;
    if (Live.Dirty || Live.ShowMap || Live.Frame!=Live.Target || !Live.NextBody.IsEmpty())
    {
        Live.Status=TEXT("Дождитесь кадра и закройте карту");
        return false;
    }
    if (Capture)
    {
        if (ShowReference) return false;
        Reference=Frames;
        ReferenceFrame=Live.Frame;
        Live.Status=TEXT("Кадр A сохранён до смены фигуры");
    }
    else
    {
        if (ReferenceFrame!=Live.Frame || Reference.Num()!=Frames.Num())
        {
            Live.Status=ReferenceFrame<0 ? TEXT("Сначала запомните кадр A") :
                FString::Printf(TEXT("Вернитесь на шаг %d"),ReferenceFrame);
            return false;
        }
        ShowReference=!ShowReference;
        Rendered=INDEX_NONE;
    }
    Playing=false;
    return true;
}

void FFitDisplay::UpdateReplay(const FSceneModel& M)
{
    const int32 Frame=FMath::RoundToInt(Playhead);
    if (Frame==Rendered && (!Tuning || (Tuning->ShowMap==MapVisible && (!MapVisible || Tuning->Surface.Num()>Originals)))) return;
    // Preserve B's tracking point in close-up, so the camera stays put.
    const FVector3f* Source=ShowReference?Reference.GetData():Frames.GetData()+(Tuning ? 0 : Frame*Stride);
    for (int32 I=0; I<Originals; ++I) Points[I]=FVector(Source[I]);
    for (int32 I=0; I<Links.Num(); ++I)
    {
        const auto& L=Links[I];
        Points[Originals+I]=FMath::Lerp(Points[int32(L.X)],Points[int32(L.Y)],double(L.Z));
    }
    for (int32 I=0; I<BandStart; ++I) Points[I]+=M.Body[I];
    Source+=Originals;
    if (HasShirt())
    {
        Shirt.UpdateDisplay(Source,Points,BandStart);
        for (int32 J=0; J<3; ++J)
            if (!ShowReference) Follow[J]=(FVector(Source[Shirt.Focus[J][0]])+FVector(Source[Shirt.Focus[J][1]]))*.5;
    }
    else for (int32 J=0; J<3; ++J)
    {
        const int32 Cols=J==0?64:32;
        const int32 Rows=J==1 && HasSleeve()?SleeveRows:BandRows;
        TConstArrayView<FVector3f> Band(Source,Cols*Rows);
        Source+=Band.Num();
        FVector Centers[SleeveRows];
        for (int32 R=0; R<Rows; ++R)
        {
            Centers[R]=FVector::ZeroVector;
            for (int32 I=0; I<Cols; ++I) Centers[R]+=FVector(Band[R*Cols+I])/Cols;
        }
        const int32 Segments=FabricSegments[J];
        if (!ShowReference) Follow[J]=Centers[Rows==SleeveRows ? 21 : 2];
        for (int32 R=-2; R<=Segments+2; ++R)
        {
            const int32 Side=FMath::Min(R,Segments-R);
            const double V=FMath::Clamp(R,0,Segments)*(Rows-1.)/Segments;
            const int32 Row=FMath::Min(Rows-2,FMath::FloorToInt(V));
            const FVector Axis=(Centers[Row+1]-Centers[Row]).GetSafeNormal();
            const FVector Center=FMath::Lerp(Centers[Row],Centers[Row+1],V-Row);
            for (int32 I=0; I<Around; ++I)
            {
                FVector Q=Surface(Band,Rows,I*double(Cols)/Around,V);
                Q+=(Q-Center).GetSafeNormal()*(Side==-2?-.155:Side==-1?-.06:.035);
                if (Side==-1) Q+=Axis*(R<0?-.032:.032);
                Points[FabricStart[J]+(R+2)*Around+I]=Q;
            }
        }
    }
    Publish(Rendered==INDEX_NONE);
    if (Tuning) UpdateHeat(!MapVisible || Tuning->Surface.Num()==Originals);
    Rendered=Frame;
}

void FFitDisplay::Publish(bool First)
{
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
    for (int32 Pass=0; Pass<(Replay()?2:5); ++Pass)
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
        if (!First && S>0 && S<4 && Region<0 && !Replay() && !StudioHeight) continue;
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

// Draw the same deformed surface grouped by quantized drive. Keep the
// swimwear visible, hiding just the three test garments for inspection.
void FFitDisplay::UpdateHeat(bool Rebuild)
{
    MapVisible=Tuning->ShowMap;
    for (int32 S:{0,4,5,6}) Mesh->SetMeshSectionVisible(S,!MapVisible);
    if (!MapVisible)
    {
        for (int32 J=0; J<Heat.Num(); ++J) Mesh->SetMeshSectionVisible(7+J,false);
        return;
    }
    if (Rebuild)
    {
        auto& Level=Tuning->Surface;
        if (Level.Num()==Originals)
            for (const auto& L:Links) Level.Add(FMath::Lerp(Level[int32(L.X)],Level[int32(L.Y)],L.Z));
        static const FLinearColor Palette[]={
            {.22f,.25f,.3f}, {.025f,.12f,.85f}, {.02f,.38f,.9f}, {.02f,.72f,.68f},
            {.42f,.79f,.36f}, {.95f,.7f,.08f}, {1.f,.27f,.035f}, {.82f,.04f,.04f}};
        auto* Material=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
        Heat.Reset();
        Heat.SetNum(UE_ARRAY_COUNT(Palette));
        TArray<TMap<int32,int32>> Indices;
        Indices.SetNum(Heat.Num());
        const auto& Skin=Parts[0];
        for (int32 K=0; K<Skin.Indices.Num(); K+=3)
        {
            int32 Ids[3];
            float Sum=0;
            for (int32 J=0; J<3; ++J)
            {
                Ids[J]=Skin.Source[Skin.Indices[K+J]];
                Sum+=Level[Ids[J]];
            }
            const int32 Bin=FMath::Clamp(FMath::RoundToInt(Sum/3)-8,0,7);
            auto& Part=Heat[Bin];
            for (int32 Id:Ids)
            {
                int32& Index=Indices[Bin].FindOrAdd(Id,INDEX_NONE);
                if (Index==INDEX_NONE) Index=Part.Source.Add(Id);
                Part.Indices.Add(Index);
            }
        }
        for (int32 J=0; J<Heat.Num(); ++J)
        {
            if (!Mesh->GetMaterial(7+J))
            {
                auto* Instance=UMaterialInstanceDynamic::Create(Material,Mesh);
                Instance->SetVectorParameterValue(TEXT("Color"),Palette[J]);
                Mesh->SetMaterial(7+J,Instance);
            }
        }
    }
    for (int32 J=0; J<Heat.Num(); ++J)
    {
        auto& Part=Heat[J];
        if (Part.Source.IsEmpty())
        {
            if (Rebuild) Mesh->ClearMeshSection(7+J);
            continue;
        }
        Part.Vertices.Reset(Part.Source.Num());
        Part.Normals.Reset(Part.Source.Num());
        for (int32 Id:Part.Source)
        {
            Part.Vertices.Add(Points[Id]);
            Part.Normals.Add(Normals[Id].GetSafeNormal());
        }
        if (Rebuild) Mesh->CreateMeshSection(7+J,Part.Vertices,Part.Indices,Part.Normals,{}, {}, {},false);
        else Mesh->UpdateMeshSection(7+J,Part.Vertices,Part.Normals,{}, {}, {});
        Mesh->SetMeshSectionVisible(7+J,true);
    }
}

void FFitDisplay::Pan(double X, double Y)
{
    // Drag the subject with the pointer in the current screen plane.
    PanOffset += (Camera->GetActorUpVector()*Y-Camera->GetActorRightVector()*X)*PixelScale;
}

void FFitDisplay::UpdateCamera(UWorld* World, const FSceneModel& M)
{
    int32 W=0,H=0;
    World->GetFirstPlayerController()->GetViewportSize(W,H);
    const double Aspect = W>0 && H>0 ? double(W)/H : 16./9.;
    if (StudioHeight>0)
    {
        const FVector Up=FVector::UpVector;
        const FVector Radial=FVector(0,-1,0).RotateAngleAxis(Angle,Up);
        const FVector Direction=Radial.RotateAngleAxis(Elevation,Radial ^ Up);
        const double Margin=H>0 ? FMath::Max(1.,.755*H/FMath::Max(250,H-230)) : 1.;
        PositionCamera(M.Center,Up,Direction,FRotationMatrix::MakeFromXZ(-Direction,Up).Rotator(),StudioHeight*Margin*Zoom,Aspect,H);
        return;
    }
    const FVector Up = Arm && !Replay() ? M.Axis[2] : FVector::UpVector;
    const FVector Front = Arm && !Replay() ? M.Axis[0] : FVector(0,-1,0);
    const FVector Focus = Arm ? (Replay()?Follow[Selected]:M.Center) : FVector(0,0,Region<0 && !Replay() ? 94 : 84);
    // Viewed head-on, the palm conceals the cuff at maximum elbow flexion.
    const bool Forearm=Replay() && Arm && Selected==1;
    const FVector Radial = Front.RotateAngleAxis(Angle-(Forearm?98.:0.),Up);
    const FVector Direction = Radial.RotateAngleAxis(Elevation,Radial ^ Up);
    const auto Rotation = FRotationMatrix::MakeFromXZ(-Direction, Up).Rotator();
    const double Detail = HasShirt() ? (Selected==1?49.:68.) : Replay() ? (Selected==1 ? (HasSleeve()?54.:32.) : 50.) : Region<0 ? 26. : FMath::Max(24.,Base*.58);
    const double Height = (Arm ? Detail : (Region<0 && !Replay() ? 272. : 250.))*Zoom;
    PositionCamera(Focus,Up,Direction,Rotation,Height,Aspect,H);
}

void FFitDisplay::PositionCamera(FVector Focus,FVector Up,FVector Direction,FRotator Rotation,double Height,double Aspect,int32 H)
{
    PixelScale = H>0 ? Height/H : 0.;
    // Continue optically when moving the camera closer would enter the body.
    const double Width = Height*Aspect;
    const double Distance = FMath::Max(Arm ? 40. : 85.,Width/(2*FMath::Tan(FMath::DegreesToRadians(21.))));
    Camera->GetCameraComponent()->SetFieldOfView(FMath::RadiansToDegrees(2*FMath::Atan2(Width,2*Distance)));
    const float FogStart=FMath::Max(1400.,Distance+250.);
    if (Fog->StartDistance!=FogStart) Fog->SetStartDistance(FogStart);
    Camera->SetActorLocationAndRotation(CenterOffset+Focus+PanOffset-Up*(Height*.049)+Direction*Distance,Rotation);
}
}
