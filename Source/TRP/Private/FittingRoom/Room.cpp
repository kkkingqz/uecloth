#include "Room.h"
#include "WardrobeStudio.h"
#include "SurfacePlayback.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInterface.h"
#include "ProceduralMeshComponent.h"
#include "Widgets/SWidget.h"
#include "UnrealClient.h"
#include "Misc/FileHelper.h"

namespace TRPRoom
{
// Отдельная проверка обмена скелетными данными без захвата и измерений GPU.
bool CheckDressedRig()
{
#if WITH_EDITOR
    const TCHAR* Cmd=FCommandLine::Get();
    return FParse::Param(Cmd,TEXT("TRPCheckDressedRig")) && FParse::Param(Cmd,TEXT("nullrhi")) &&
        FParse::Param(Cmd,TEXT("TRPDressedMotion")) && FParse::Param(Cmd,TEXT("TRPFreeStudy"));
#else
    return false;
#endif
}

void FRoom::Camera(bool Close)
{
    Display.View(Close);
    Display.StudioHeight=Close ? 104 : Sim->Height*1.68;
    Model.Center=FVector(0,0,Close ? Sim->Ground-6 : Sim->Height*.5);
}

void FRoom::ShowCloth()
{
    if (!Sim->Cloth.Num()) return;
    for (int32 I=4;I<=6;++I) Display.Mesh->SetMeshSectionVisible(I,!HideCloth && !Sim->Removed);
}

// Split the outside display triangles only. Shared edge points follow the
// same two particles during motion. No extra particles or contact geometry.
void FRoom::TrimEdges(TArray<int32>* Faces,int32 Base,const TSet<int32>& Rim)
{
    const auto& Tri=Sim->Outer;
    const int32 N=Sim->Cloth.Num();
    TArray<float> Distance;
    Distance.Init(MAX_flt,N);
    for (int32 I:Rim) Distance[I]=0;
    for (int32 I=0;I<Tri.Num();I+=3)
        for (int32 J=0;J<3;++J)
        {
            const int32 A=Tri[I+J];
            if (Rim.Contains(A)) continue;
            for (int32 K=0;K<3;++K)
            {
                const int32 B=Tri[I+K];
                if (Rim.Contains(B)) Distance[A]=FMath::Min(Distance[A],(Sim->Cloth[A]-Sim->Cloth[B]).Size());
            }
        }
    TMap<FIntPoint,int32> Cuts;
    for (int32 I=0;I<Tri.Num();I+=3)
    {
        TArray<int32,TInlineAllocator<4>> Piece[2];
        for (int32 J=0;J<3;++J)
        {
            int32 A=Tri[I+J],B=Tri[I+(J+1)%3];
            Piece[Rim.Contains(A)].Add(Base+A);
            if (Rim.Contains(A)==Rim.Contains(B)) continue;
            if (Rim.Contains(B)) Swap(A,B);
            int32& Point=Cuts.FindOrAdd(FIntPoint(A,B));
            if (!Point)
            {
                const float U=FMath::Clamp(.38f/FMath::Max(.01f,Distance[B]),.07f,.6f);
                Point=Base+2*N+TrimLinks.Emplace(float(A),float(B),U);
            }
            for (auto& P:Piece) P.Add(Point);
        }
        for (int32 J=0;J<2;++J)
            for (int32 K=2;K<Piece[J].Num();++K)
                Faces[4+J].Append({Piece[J][0],Piece[J][K-1],Piece[J][K]});
    }
}

void FRoom::Render(bool Rebuild)
{
    const int32 Base=Sim->Body.Num()+Sim->Links.Num(), N=Sim->Cloth.Num();
    auto& X=Display.Points;
    if (Rebuild) TrimLinks.Reset();
    X.SetNumUninitialized(Base+2*N+TrimLinks.Num());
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
        const bool Fitted=Current().File.StartsWith(TEXT("basic_"));
        if (Fitted) TrimEdges(Faces,Base,Rim);
        for (int32 I=0;I<Tri.Num();I+=3)
        {
            const int32 A=Tri[I],B=Tri[I+1],C=Tri[I+2];
            if (!Fitted)
            {
                const bool Trim=Rim.Contains(A) || Rim.Contains(B) || Rim.Contains(C);
                Faces[Trim?5:4].Append({Base+A,Base+B,Base+C});
            }
            Faces[6].Append({Base+N+A,Base+N+C,Base+N+B});
        }
        X.SetNumUninitialized(Base+2*N+TrimLinks.Num());
        auto* Material=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
        FLinearColor Palette[]={{.035f,.245f,.31f},{.065f,.40f,.44f},{.023f,.095f,.145f}};
        if (Fitted)
        {
            Palette[0]=FLinearColor(.095f,.112f,.295f);
            Palette[1]=FLinearColor(.38f,.55f,.87f);
        }
        Display.BindSections(Faces,Material,Palette);
    }
    auto Convert=[&](FVector3f P){return FVector(-P.X,P.Y,P.Z+Sim->Ground);};
    int32 J=0;
    for (auto P:Sim->Body) X[J++]=Convert(P);
    for (auto L:Sim->Links) X[J++]=FMath::Lerp(X[int32(L.X)],X[int32(L.Y)],double(L.Z));
    for (int32 I=0;I<N;++I) X[Base+I]=X[Base+N+I]=Convert(Sim->Cloth[I]);
    for (int32 I=0;I<TrimLinks.Num();++I)
    {
        const auto L=TrimLinks[I];
        X[Base+2*N+I]=FMath::Lerp(X[Base+int32(L.X)],X[Base+int32(L.Y)],double(L.Z));
    }
    Display.Publish(Rebuild);
    if (Rebuild || Data.Static()) ShowCloth();
}

bool FRoom::Load(int32 Index,const FParameters& P,int32 Pull)
{
    if (!Data.Pairs.IsValidIndex(Index)) return false;
    auto Use=Options;
    Use.PullBack=Pull>=0;
    if (!Data.Pairs[Index].File.EndsWith(TEXT("_teagan32_L")) || Track()!=TEXT("combo")) Use.Straight=false;
    auto New=FSimulation::Create(Data,Index,P,Use);
    if (!New)
    {
        Message=TEXT("Ошибка данных. Сохранена прежняя сцена");
        return false;
    }
    Options=Use;
    Options.PullBack=false;
    New->Drive=Pull==1;
    const bool Reframe=!Sim || !FMath::IsNearlyEqual(Sim->Height,New->Height,.01f);
    Sim=MoveTemp(New);
    Pair=Index;
    Active=Edit=P;
    Time=0;
    Ended=Paused=Failed=false;
    Frame=0;
    Clip=INDEX_NONE;
    Settle=Active.SameCloth(FParameters()) ? 0 : 60;
    for (int32 I=Pressure;I<Gain;++I) if (P.V[I]!=Fields[I].Default) Settle=60;
    if (Data.Static() || Data.Still() || Sim->Kind==TEXT("slide")) Settle=0;
    Warmup=(Data.FreshOnly() || Options.Fresh) && Data.Upper() && Sim->Cloth.Num()?300:0;
    if (Warmup) Settle=0;
    if (Use.PullBack) Settle=420;
    Message.Reset();
    if (Reframe) Camera(false);
    Render(true);
    UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_FIT %s dynamic=%d pins=%d mass_g=%.3f"),
        *Current().File,Sim->Cloth.Num()-Sim->Pins,Sim->Pins,Sim->Mass);
    return true;
}

void FRoom::Adjust(int32 I,float Value)
{
    if (Data.Still() || !FMath::IsFinite(Value)) return;
    Edit.V[I]=FMath::Clamp(Value,Fields[I].Min,Fields[I].Max);
    Message.Reset();
    if (I>=Pressure)
    {
        Active.V[I]=Edit.V[I];
        Sim->Tune(Active);
        if (I<Gain && Clip==INDEX_NONE && !Data.Static() && !Ended && Sim->Kind!=TEXT("slide")) Settle=60;
    }
}

void FRoom::Strength(int32 Level)
{
    // A single comparison changes only the displacement scale.
    if (Level>=0 && Level<4) Adjust(Gain,Levels[Level]);
}

void FRoom::Kick(bool Side)
{
    if (Sim->Options.PullBack || !Data.Animated() || Options.Kinematics==3 || Failed || Ended || Warmup) return;
    Sim->Kick(Side?FVector3d(1,0,0):FVector3d(0,0,1));
    if (Clip<0) Settle=60;
    if (Paused) Step();
}

void FRoom::Play(int32 Index)
{
    if (!Data.Clips.IsValidIndex(Index)) return;
    // Never teleport a moving collider between two clips.
    if ((Sim->Options.PullBack || Failed || Ended || Clip!=INDEX_NONE || Data.Static()) && !Load(Pair,Active)) return;
    if (Sim->Kind==TEXT("slide") && !Warmup) Warmup=300;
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
    if (Failed || Ended || Data.Still()) return;
    if (Data.Static() && Clip==INDEX_NONE) Clip=0;
    const bool Warming=Warmup>0;
    const bool AtStop=Clip>=0 && Data.Animated() && Data.Clips[Clip].Start+Frame==1260;
    const int32 Sample=Warming?301-Warmup:Clip<0?300:AtStop?1260:Data.Clips[Clip].Start+Frame+1;
    if (!Sim->Step(Sample))
    {
        Failed=Paused=true;
        Message=TEXT("Расчёт остановлен. Верните базовые настройки");
        return;
    }
    if (Sim->Options.PullBack)
    {
        Settle=420-Sim->PullStep;
        if (!Settle)
        {
            if (Loop)
            {
                if (!Load(Pair,Active,Sim->Drive?1:0)) Failed=true;
                return;
            }
            Ended=Paused=true;
        }
    }
    else if (Warming) --Warmup;
    else if (Clip!=INDEX_NONE)
    {
        if (!AtStop) ++Frame;
        if (Sample==Data.Clips[Clip].End && !(Sample==1260 && Sim->Moving && Sim->Kind!=TEXT("slide")))
        {
            // A translated pose or an unloaded garment cannot wrap in place.
            if (Data.Static() || Sample==1260)
            {
                if (Loop)
                {
                    const int32 Repeat=Clip;
                    if (!Load(Pair,Active)) { Failed=true; return; }
                    if (Sim->Kind==TEXT("slide")) Warmup=300;
                    Clip=Repeat;
                    Settle=0;
                    return;
                }
                Ended=true;
                Paused=true;
            }
            else
            {
                Frame=0;
                if (!Loop) { Clip=INDEX_NONE; Settle=60; }
            }
        }
    }
    else if (Settle>0)
    {
        --Settle;
        if (!Settle && Sim->Moving) Settle=1;
    }
    Render(false);
}

void FRoom::Tick(float Seconds)
{
    if (Paused || Ended || Failed || !Busy()) return;
    // At most one solve per game tick, even after a long frame. Never skip a pose.
    Time=FMath::Min(Time+Seconds*Rate,2./60);
    if (Time>=1./60) { Time-=1./60; Step(); }
}

void FRoom::Profile(const FString& Slot,bool Save)
{
    const FString Path=ProfileDir/(Slot+TEXT(".txt"));
    if (Save)
    {
        const FString Context=FString::Printf(
            TEXT("# %s body=%s garment=%s mode=%s track=%s clip=%s frame=%d UE=%s 60Hz substeps=%d ")
            TEXT("kinematics=%d response=%d coupled=%d deep=%d fresh=%d straight=%d"),
            *Current().File,*BodyKey(),*GarmentKey(),*Data.Mode,*Track(),
            Clip<0?TEXT("idle"):*Data.Clips[Clip].Key,Frame,*FEngineVersion::Current().ToString(),Sim->Substeps,
            Options.Kinematics,Options.Response,int(Options.Coupled),int(Options.Deep),
            int(Options.Fresh || Data.FreshOnly()),int(Options.Straight));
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

bool SetupTiming(FRoom& State);
void UpdateTiming(FRoom& State);
static TUniquePtr<FRoom> Room;
static TUniquePtr<Studio::FStudio> Studio12;
static TUniquePtr<FSurfacePlayback> Playback;
static TSharedPtr<SWidget> Widget;
static TWeakObjectPtr<UGameViewportClient> Viewport;

static bool StartCatalog(const FString& Path)
{
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines,*(Path/TEXT("labs.txt")))) return false;
    Room->Data.Root=Path;
    FString Mode=TEXT("catalog"), Requested;
    FParse::Value(FCommandLine::Get(),TEXT("TRPStudy="),Mode);
    bool Found=false;
    for (auto& Line:Lines)
    {
        FString Key,Title;
        if (!Line.Split(TEXT("|"),&Key,&Title) || Key.Contains(TEXT("/")) || Key.Contains(TEXT(".."))) return false;
        Room->Labs.Add({Key,Title,{}});
        Found|=Key==Mode;
    }
    if (!Found || !Room->IndexResources() || !Room->Switch(Mode)) return false;
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPPair="),Requested))
    {
        const int32 I=Room->Data.Pairs.IndexOfByPredicate([&](const FPair& P){return P.File==Requested;});
        if (!Room->Load(I,Room->Active)) return false;
    }
    FString Figure=Room->BodyKey(),Item=Room->GarmentKey(),Motion;
    const bool HasFigure=FParse::Value(FCommandLine::Get(),TEXT("TRPBody="),Figure);
    const bool HasItem=FParse::Value(FCommandLine::Get(),TEXT("TRPGarment="),Item);
    if ((HasFigure || HasItem) && !Room->Choose(Figure,Item)) return false;
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPAnimation="),Motion))
    {
        bool Started=false;
        for (const auto& Move:Room->Moves())
        {
            if (Move.Track+TEXT(".")+Room->Source(Move.Track)->Clips[Move.Index].Key!=Motion) continue;
            Room->PlayFrom(Move);
            Started=Room->Track()==Move.Track && Room->Clip==Move.Index;
            break;
        }
        if (!Started) return false;
    }
    Room->ReadResults();
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPCompare"))) Room->Comparisons=true;
    Room->Refresh=false;
    Widget=Panel(*Room);
    return true;
}
bool Start(UWorld* World,const FString& Path)
{
    Room=MakeUnique<FRoom>();
    Viewport=World->GetGameViewport();
    Room->ProfileDir=FPaths::ProjectSavedDir()/TEXT("FittingRoom");
    FParse::Value(FCommandLine::Get(),TEXT("TRPProfiles="),Room->ProfileDir);
    if (!Viewport.IsValid() || !SetupTiming(*Room) || !Room->Display.SetupStudio(World,true)) return false;
    if (IFileManager::Get().FileExists(*(Path/TEXT("V12.txt"))))
    {
        Viewport->EngineShowFlags.SetStaticMeshes(false);
        Viewport->EngineShowFlags.SetFog(false);
        Viewport->EngineShowFlags.SetTonemapper(false);
        Studio12=MakeUnique<Studio::FStudio>(Room->Display);
        if (!Studio12->Init(World,Path)) return false;
        Widget=Studio::Panel(*Studio12);
    }
    else if (IFileManager::Get().FileExists(*(Path/TEXT("sf7.bin"))) ||
        IFileManager::Get().FileExists(*(Path/TEXT("wardrobe.txt"))) ||
        IFileManager::Get().FileExists(*(Path/TEXT("bodies.txt"))))
    {
        Viewport->EngineShowFlags.SetStaticMeshes(false);
        Viewport->EngineShowFlags.SetFog(false);
        Viewport->EngineShowFlags.SetTonemapper(false);
        Playback=MakeUnique<FSurfacePlayback>(Room->Display);
        if (!Playback->Load(Path)) return false;
        if (!Room->Hardware && (!Playback->Capture.IsEmpty() ||
            (!Playback->ProfileDir.IsEmpty() && !CheckDressedRig()))) return false;
        Widget=SurfacePanel(*Playback);
    }
    else
    {
        if (!StartCatalog(Path)) return false;
    }
    Viewport->AddViewportWidgetContent(Widget.ToSharedRef(),10);
    auto* Player=World->GetFirstPlayerController();
    Player->SetShowMouseCursor(true);
    Player->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false).SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock));
    Player->SetIgnoreMoveInput(true);
    Player->SetIgnoreLookInput(true);
    UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_READY pairs=%d clips=%d"),
        Playback?FMath::Max(1,Playback->Items.Num())*FMath::Max(1,Playback->BodyKeys.Num()):Room->Data.Pairs.Num(),Playback?Playback->Clips.Num():Room->Data.Clips.Num());
    return true;
}
bool CheckPanel(TSharedRef<SWidget> Widget);
void Tick(UWorld* World,float Seconds)
{
    if (Studio12)
    {
        if (!Studio12->Tick(World,Seconds))
        {
            UE_LOG(LogTemp,Error,TEXT("TRP_V12_DRAW_FAILED %s"),*Studio12->Status());
            FPlatformMisc::RequestExitWithStatus(false,1);
        }
#if WITH_EDITOR
        FString Path;
        if (FParse::Value(FCommandLine::Get(),TEXT("TRPRoomPreview="),Path))
        {
            static int32 TickIndex=0;
            if (++TickIndex==80) FScreenshotRequest::RequestScreenshot(Path/TEXT("full.png"),true,false);
            if (TickIndex==85) Studio12->View.Zoom=.50;
            if (TickIndex==98) FScreenshotRequest::RequestScreenshot(Path/TEXT("detail.png"),true,false);
            if (TickIndex==105) FPlatformMisc::RequestExit(false);
        }
#endif
        return;
    }
    if (Playback)
    {
        if (!Playback->Tick(World,Seconds))
        {
            UE_LOG(LogTemp,Error,TEXT("TRP_SURFACE_FAILED clip=%d frame=%d"),Playback->Clip,Playback->Frame);
            FPlatformMisc::RequestExitWithStatus(false,1);
        }
        return;
    }
    if (Room->Refresh)
    {
        Room->Refresh=false;
        Viewport->RemoveViewportWidgetContent(Widget.ToSharedRef());
        Widget=Panel(*Room);
        Viewport->AddViewportWidgetContent(Widget.ToSharedRef(),10);
    }
    Room->Display.UpdateCamera(World,Room->Model);
    UpdateTiming(*Room);
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPHemCheck")) || FParse::Param(FCommandLine::Get(),TEXT("TRPBasicsCheck")))
    {
        const bool Ok=FParse::Param(FCommandLine::Get(),TEXT("TRPHemCheck"))?Room->CheckHem():Room->CheckBasics();
        FPlatformMisc::RequestExitWithStatus(false,Ok?0:1);
        return;
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPOscillationCheck")))
    {
        const bool Ok=Room->CheckOscillation();
        FPlatformMisc::RequestExitWithStatus(false,Ok?0:1);
        return;
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPDrapeCheck")))
    {
        const bool Ok=Room->CheckDrape();
        FPlatformMisc::RequestExitWithStatus(false,Ok?0:1);
        return;
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPWardrobeCheck")))
    {
        const bool Ok=Room->CheckWardrobe();
        FPlatformMisc::RequestExitWithStatus(false,Ok?0:1);
        return;
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPStageCheck")))
    {
        const bool Ok=Room->CheckStage8();
        FPlatformMisc::RequestExitWithStatus(false,Ok?0:1);
        return;
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPComparisonCheck")))
    {
        const bool Ok=CheckPanel(Widget.ToSharedRef());
        FPlatformMisc::RequestExitWithStatus(false,Ok?0:1);
        return;
    }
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
        int32 ToFrame=0;
        if (FParse::Value(FCommandLine::Get(),TEXT("TRPPreviewFrame="),ToFrame))
        {
            if (!Room->Data.Clips.IsValidIndex(Room->Clip) || ToFrame<0 ||
                ToFrame>=Room->Data.Clips[Room->Clip].End-Room->Data.Clips[Room->Clip].Start || Room->Failed)
            {
                UE_LOG(LogTemp,Error,TEXT("TRP_PREVIEW_BAD_FRAME"));
                FPlatformMisc::RequestExitWithStatus(false,1);
                return;
            }
            if (Room->Warmup || Room->Frame<ToFrame) {Room->Step(); return;}
            Room->Paused=true;
        }
        ++Index;
        if (Index==12 || Index==23)
            FScreenshotRequest::RequestScreenshot(Preview/(Index==12?TEXT("full.png"):TEXT("detail.png")),true,false);
        if (Index==16 && ToFrame>0) Room->Aim(0);
        else if (Index==16 && Room->Data.Mode==TEXT("catalog"))
        {
            Room->Camera(true);
            Room->Adjust(Weft,250.f);
            Room->Loop=true;
        }
        if (Index==27) FPlatformMisc::RequestExit(false);
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPGpuRun"))) Room->Step();
    else Room->Tick(Seconds);
}
void End()
{
    if (Viewport.IsValid() && Widget) Viewport->RemoveViewportWidgetContent(Widget.ToSharedRef());
    Widget.Reset();
    Studio12.Reset();
    Playback.Reset();
    Room.Reset();
}
}
