#include "Room.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInterface.h"
#include "ProceduralMeshComponent.h"
#include "Widgets/SWidget.h"
#include "UnrealClient.h"

namespace TRPRoom
{
void FRoom::Camera(bool Close)
{
    Display.View(Close);
    Display.StudioHeight=Close ? 104 : 247;
    Model.Center=FVector(0,0,Sim->Ground+(Close ? -6 : 1));
}

void FRoom::ShowCloth()
{
    for (int32 I=4;I<=6;++I) Display.Mesh->SetMeshSectionVisible(I,!HideCloth);
}

void FRoom::Render(bool Rebuild)
{
    const int32 Base=Sim->Body.Num()+Sim->Links.Num(), N=Sim->Cloth.Num();
    auto& X=Display.Points;
    X.SetNumUninitialized(Base+2*N);
    if (Rebuild)
    {
        // The display has two sides, the solver has one. The trim follows open borders.
        Display.Mesh->ClearAllMeshSections();
        TArray<int32> Faces[7];
        for (int32 I=0;I<4;++I) Faces[I]=Sim->Surface[I];
        TSet<uint64> Boundary;
        auto Edge=[](uint32 A,uint32 B){ return (uint64(FMath::Min(A,B))<<32)|FMath::Max(A,B); };
        const auto& Tri=Sim->Outer;
        for (int32 I=0;I<Tri.Num();I+=3)
            for (int32 J=0;J<3;++J)
            {
                const uint64 K=Edge(Tri[I+J],Tri[I+(J+1)%3]);
                if (!Boundary.Remove(K)) Boundary.Add(K);
            }
        TSet<int32> Rim;
        for (uint64 K:Boundary) { Rim.Add(int32(K>>32)); Rim.Add(int32(K)); }
        for (int32 I=0;I<Tri.Num();I+=3)
        {
            const int32 A=Tri[I],B=Tri[I+1],C=Tri[I+2];
            const bool Trim=Rim.Contains(A) || Rim.Contains(B) || Rim.Contains(C);
            Faces[Trim?5:4].Append({Base+A,Base+B,Base+C});
            Faces[6].Append({Base+N+A,Base+N+C,Base+N+B});
        }
        auto* Material=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
        const FLinearColor Palette[]={{.035f,.245f,.31f},{.065f,.40f,.44f},{.023f,.095f,.145f}};
        Display.BindSections(Faces,Material,Palette);
    }
    auto Convert=[&](FVector3f P){return FVector(-P.X,P.Y,P.Z+Sim->Ground);};
    int32 J=0;
    for (auto P:Sim->Body) X[J++]=Convert(P);
    for (auto L:Sim->Links) X[J++]=FMath::Lerp(X[int32(L.X)],X[int32(L.Y)],double(L.Z));
    for (int32 I=0;I<N;++I) X[Base+I]=X[Base+N+I]=Convert(Sim->Cloth[I]);
    Display.Publish(Rebuild);
    if (Rebuild) ShowCloth();
}

bool FRoom::Load(int32 Index,const FParameters& P)
{
    if (!Data.Pairs.IsValidIndex(Index)) return false;
    auto New=FSimulation::Create(Data,Index,P);
    if (!New)
    {
        Message=TEXT("Ошибка данных. Сохранена прежняя сцена");
        return false;
    }
    const bool Rebind=!Sim || Index!=Pair;
    Sim=MoveTemp(New);
    Pair=Index;
    Active=Edit=P;
    Time=0;
    Paused=Failed=false;
    Frame=0;
    Clip=INDEX_NONE;
    Settle=Active.SameCloth(FParameters()) ? 0 : 60;
    for (int32 I=Pressure;I<FieldCount;++I) if (P.V[I]!=Fields[I].Default) Settle=60;
    Message.Reset();
    if (Rebind) Camera(Display.Arm);
    Render(Rebind);
    UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_FIT %s dynamic=%d pins=%d mass_g=%.3f"),
        *Current().File,Sim->Cloth.Num()-Sim->Pins,Sim->Pins,Sim->Mass);
    return true;
}

void FRoom::Adjust(int32 I,float Value)
{
    if (!FMath::IsFinite(Value)) return;
    Edit.V[I]=FMath::Clamp(Value,Fields[I].Min,Fields[I].Max);
    Message.Reset();
    if (I>=Pressure)
    {
        Active.V[I]=Edit.V[I];
        Sim->Tune(Active);
        if (Clip==INDEX_NONE) Settle=60;
    }
}

void FRoom::Play(int32 Index)
{
    if (!Data.Clips.IsValidIndex(Index)) return;
    // Never teleport a moving collider between two clips.
    if ((Failed || Clip!=INDEX_NONE) && !Load(Pair,Active)) return;
    Clip=Index;
    Frame=Settle=0;
    Time=0;
    Paused=false;
    Message.Reset();
}

void FRoom::Pause()
{
    Paused=!Paused;
    Time=0;
}

void FRoom::Step()
{
    if (Failed) return;
    int32 Sample=2; // neutral, with zero acceleration and no reset of the oscillators
    if (Clip!=INDEX_NONE) Sample=Data.Clips[Clip].Start+Frame+1;
    if (!Sim->Step(Sample))
    {
        Failed=Paused=true;
        Message=TEXT("Расчёт остановлен. Верните базовые настройки");
        return;
    }
    if (Clip!=INDEX_NONE)
    {
        ++Frame;
        if (Sample==Data.Clips[Clip].End)
        {
            Frame=0;
            if (!Loop) { Clip=INDEX_NONE; Settle=60; }
        }
    }
    else if (Settle>0) --Settle;
    Render(false);
}

void FRoom::Tick(float Seconds)
{
    if (Paused || Failed || !Busy()) return;
    // At most one solve per game tick, even after a long frame. Never skip a pose.
    Time=FMath::Min(Time+Seconds*Rate,2./60);
    if (Time>=1./60) { Time-=1./60; Step(); }
}

void FRoom::Profile(const FString& Slot,bool Save)
{
    const FString Path=ProfileDir/(Slot+TEXT(".txt"));
    if (Save)
    {
        const FString Context=FString::Printf(TEXT("# %s clip=%s frame=%d UE=%s 60Hz 4x4"),
            *Current().File,Clip<0?TEXT("idle"):*Data.Clips[Clip].Key,Frame,*FEngineVersion::Current().ToString());
        Message=IFileManager::Get().MakeDirectory(*ProfileDir,true) && Active.Write(Path,Context)
            ? TEXT("Параметры сохранены в ")+Slot : TEXT("Ошибка сохранения ")+Slot;
    }
    else
    {
        FParameters Next;
        if (!Next.Read(Path)) Message=TEXT("Нет подходящего набора ")+Slot;
        else if (Load(Pair,Next)) Message=TEXT("Загружен набор ")+Slot;
    }
}

static TUniquePtr<FRoom> Room;
static TSharedPtr<SWidget> Widget;
static TWeakObjectPtr<UGameViewportClient> Viewport;

bool Start(UWorld* World,const FString& Path)
{
    Room=MakeUnique<FRoom>();
    Viewport=World->GetGameViewport();
    Room->ProfileDir=FPaths::ProjectSavedDir()/TEXT("FittingRoom");
    FParse::Value(FCommandLine::Get(),TEXT("TRPProfiles="),Room->ProfileDir);
    if (!Viewport.IsValid() || !Room->Data.Load(Path) || !Room->Display.SetupStudio(World,true)) return false;
    if (!Room->Load(0,{})) return false;
    Widget=Panel(*Room);
    Viewport->AddViewportWidgetContent(Widget.ToSharedRef(),10);
    auto* Player=World->GetFirstPlayerController();
    Player->SetShowMouseCursor(true);
    Player->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false).SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock));
    Player->SetIgnoreMoveInput(true);
    Player->SetIgnoreLookInput(true);
    UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_READY pairs=%d clips=%d"),Room->Data.Pairs.Num(),Room->Data.Clips.Num());
    return true;
}
bool CheckPanel(TSharedRef<SWidget> Widget);
void Tick(UWorld* World,float Seconds)
{
    Room->Display.UpdateCamera(World,Room->Model);
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPRoomCheck")))
    {
        const bool Ok=CheckPanel(Widget.ToSharedRef()) && Room->Exercise();
        if (Ok) { UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_COMPLETE")); }
        else { UE_LOG(LogTemp,Error,TEXT("TRP_ROOM_CHECK_FAILED")); }
        FPlatformMisc::RequestExitWithStatus(false,Ok ? 0 : 1);
        return;
    }
    FString Preview;
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPRoomPreview="),Preview))
    {
        static int32 Index=0;
        ++Index;
        if (Index==12 || Index==23)
            FScreenshotRequest::RequestScreenshot(Preview/(Index==12?TEXT("full.png"):TEXT("detail.png")),true,false);
        if (Index==16)
        {
            Room->Camera(true);
            Room->Adjust(Weft,250.f);
            Room->Loop=true;
        }
        if (Index==27) FPlatformMisc::RequestExit(false);
    }
    Room->Tick(Seconds);
}
void End()
{
    if (Viewport.IsValid() && Widget) Viewport->RemoveViewportWidgetContent(Widget.ToSharedRef());
    Widget.Reset();
    Room.Reset();
}
}
