#include "CuffScene.h"
#include "FitDisplay.h"
#include "Engine/GameViewportClient.h"
#include "UnrealClient.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"
#include "Engine/World.h"

namespace TRPNative
{
bool FSceneModel::Load(const FString& Path)
{
    TArray<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes, *Path)) return false;
    FMemoryReader R(Bytes);
    int32 Magic = 0, Count = 0, Tris = 0;
    R << Magic << Count << Tris;
    if (Magic != 0x41525031 || Count <= 0 || Tris <= 0 ||
        R.TotalSize() != 12 + 12LL*(4 + SkinCount + Count) + 16LL*Tris) return false;
    auto Read = [&] {
        FVector3f P;
        R << P.X << P.Y << P.Z;
        return P;
    };
    Center = FVector(Read());
    for (auto& V : Axis) V = FVector(Read());
    for (int32 I = 0; I < SkinCount; ++I) Pose.Add(Read());
    for (int32 I = 0; I < Count; ++I) Body.Emplace(Read());
    for (int32 I = 0; I < Tris; ++I)
    {
        int32 A, B, C, Part;
        R << A << B << C << Part;
        if (!Body.IsValidIndex(A) || !Body.IsValidIndex(B) || !Body.IsValidIndex(C) || uint32(Part) >= 4) return false;
        Faces[Part].Append({A, B, C});
    }
    UE_LOG(LogTemp, Display, TEXT("TRP_FIT_BODY vertices=%d triangles=%d"), Count, Tris);
    return !R.IsError();
}

static bool CheckCycle(const FSceneModel& Model, FCuffSimulation& Sim, const FString& Dir)
{
    FString Rows(TEXT("step,target_cm,rest_cm,perimeter_cm,indent_mm,drift_mm\n"));
    TArray<uint8> Frames;
    for (int32 Step = 0; Step <= 600; ++Step)
    {
        const float Target = Step <= 120 ? 30 : Step <= 240 ? 27 : Step <= 360 ? 30 :
            Step <= 420 ? 32 : Step <= 480 ? 26 : Step <= 490 ? 31 : Step <= 505 ? 27 : 30;
        if (Step) Sim.Step(NextSize(Sim.SizeCm(), Target));
        const auto P = Sim.Positions();
        double Depth = 0, Z = 0;
        for (int32 I = 0; I < P.Num(); ++I)
        {
            if (P[I].ContainsNaN()) return false;
            if (I >= SkinCount) Z += P[I].Z;
            else if (I / Sides == SkinRows / 2)
                Depth += Model.Pose[I].Size2D() - P[I].Size2D();
        }
        Frames.Append(reinterpret_cast<const uint8*>(P.GetData()), P.Num() * sizeof(FVector3f));
        Rows.Appendf(TEXT("%d,%.2f,%.2f,%.5f,%.5f,%.5f\n"), Step, Target, Sim.SizeCm(),
            Sim.PerimeterCm(), Depth*10 / Sides, Z*10 / BandCount);
    }
    return FFileHelper::SaveStringToFile(Rows, *(Dir / TEXT("cycle.csv")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
        && FFileHelper::SaveArrayToFile(Frames, *(Dir / TEXT("positions.bin")));
}

TSharedPtr<SWidget> AddFitPanel(UWorld*, FFitDisplay*);
namespace CuffSceneState
{
static TSharedPtr<SWidget> Panel;
static TWeakObjectPtr<UGameViewportClient> Viewport;
static TUniquePtr<FFitDisplay> Display;
static TUniquePtr<FSceneModel> Model;
static TUniquePtr<FCuffSimulation> Sim;
}

bool RunWholeSkin(const FString& Dir);
static bool CreateBand()
{
    using namespace CuffSceneState;
    const bool Zones=!Model->Regions.IsEmpty();
    const float Size=Zones ? Model->Regions[Model->Active].Length : 30.f;
    FString Unused;
    Sim=MakeUnique<FCuffSimulation>(FTrial{TEXT("cloth"), Size, true, Unused, Model->Pose, Zones});
    if (!Sim->IsReady()) return false;
    if (Zones) Sim->SetDrive(Display ? Display->Drive : .74f);
    return true;
}

bool CheckRegions(FSceneModel& M,const FString& Dir);

bool StartScene(UWorld* World, const FString& File)
{
    using namespace CuffSceneState;
    Model = MakeUnique<FSceneModel>();
    if (!Model->Load(File)) return false;
    FString FileZones, CheckDir;
    if (FParse::Value(FCommandLine::Get(), TEXT("TRPWhole="), CheckDir))
    {
        if (!RunWholeSkin(CheckDir)) return false;
        UE_LOG(LogTemp, Display, TEXT("TRP_WHOLE_COMPLETE"));
        FPlatformMisc::RequestExit(false);
        return true;
    }
    if (FParse::Value(FCommandLine::Get(), TEXT("TRPZones="), FileZones))
    {
        if (!Model->LoadZones(FileZones)) return false;
        if (FParse::Value(FCommandLine::Get(), TEXT("TRPFitCheck="), CheckDir))
        {
            if (!CheckRegions(*Model,CheckDir)) return false;
            UE_LOG(LogTemp, Display, TEXT("TRP_ZONES_COMPLETE"));
            FPlatformMisc::RequestExit(false);
            return true;
        }
    }
    Display = MakeUnique<FFitDisplay>();
    FString Motion;
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPTune="),Motion))
    {
        if (!FileZones.IsEmpty() || !Display->LoadTuning(Motion,Model->Body.Num())) return false;
    }
    else if (FParse::Value(FCommandLine::Get(),TEXT("TRPReplay="),Motion))
    {
        if (!FileZones.IsEmpty() || !Display->LoadReplay(Motion,Model->Body.Num())) return false;
    }
    else if (!CreateBand()) return false;
    if (!Display->Setup(World,*Model,Sim.Get())) return false;
    if (Display->Tuning && Display->Tuning->CuffStudy)
    {
        Display->Selected=1;
        Display->View(true);
        Display->Scroll(3);
    }
    FString Dir;
    if (!Display->Replay() && FParse::Value(FCommandLine::Get(), TEXT("TRPFitCheck="), Dir))
    {
        if (!CheckCycle(*Model, *Sim, Dir)) return false;
        Display->UpdateMesh(*Model,*Sim);
        for (const FVector& P : Display->Points) if (P.ContainsNaN()) return false;
        UE_LOG(LogTemp, Display, TEXT("TRP_FIT_CHECK_COMPLETE"));
        FPlatformMisc::RequestExit(false);
    }
    else
    {
        if (!Display->Replay())
        {
            for (int32 I=0; I<60; ++I) Sim->Step(Display->Base);
            Display->UpdateMesh(*Model,*Sim);
        }
        Viewport = World->GetGameViewport();
        Panel = AddFitPanel(World,Display.Get());
        if (!Panel) return false;
        UE_LOG(LogTemp, Display, TEXT("TRP_FIT_READY"));
    }
    return true;
}

void TickScene(UWorld* World, float Seconds)
{
    using namespace CuffSceneState;
    if (!Panel || IsEngineExitRequested()) return;
    if (Display->Tuning)
    {
        auto& Live=*Display->Tuning;
        if (!Live.NextBody.IsEmpty())
        {
            const FString Requested=MoveTemp(Live.NextBody);
            Live.NextBody.Reset();
            Display->Playing=false;
            const bool WasBands=Live.Bands;
            if (!Live.Bands && Live.Material && FPaths::GetCleanFilename(Requested)!=TEXT("Bands") &&
                !FPaths::FileExists(Requested/FPaths::GetCleanFilename(Live.FitPath(Live.Material,Live.Width))))
            {
                Live.Status=TEXT("Нет посадки. Смените ткань");
                return;
            }
            if (!Display->SwitchBody(*Model,Requested))
            {
                Live.Status=TEXT("Не удалось загрузить фигуру");
                UE_LOG(LogTemp,Error,TEXT("TRP_SHIRT_SWITCH_FAILED %s"),*Requested);
            }
            else if (WasBands!=Live.Bands)
            {
                World->GetGameViewport()->RemoveViewportWidgetContent(Panel.ToSharedRef());
                Panel=AddFitPanel(World,Display.Get());
            }
        }
        if (!Live.Advance(Seconds,Display->Playing,Display->Frames))
        {
            UE_LOG(LogTemp,Error,TEXT("TRP_STIFFNESS_FAILED"));
            FPlatformMisc::RequestExitWithStatus(false,1);
            return;
        }
        if (Live.Blocked && Live.Frame>=Live.History.Num()-1) Display->Playing=false;
        Display->Playhead=Live.Frame;
        Display->UpdateReplay(*Model);
    }
    else if (Display->Replay())
    {
        if (Display->Playing)
            Display->Playhead=FMath::Fmod(Display->Playhead+Seconds*60.,double(Display->Last));
        Display->UpdateReplay(*Model);
    }
    else
    {
        if (Display->Region>=0 && Display->Region!=Model->Active)
        {
            Model->Select(Display->Region);
            if (!CreateBand() || !Display->Rebind(*Model))
            {
                UE_LOG(LogTemp,Error,TEXT("TRP_REGION_SWITCH_FAILED"));
                FPlatformMisc::RequestExitWithStatus(false,1);
                return;
            }
            Display->View(Display->Arm);
            UE_LOG(LogTemp,Display,TEXT("TRP_REGION_ACTIVE %d moving=%d"),Model->Active,Display->Moving.Num());
        }
        static float Accumulator = 0;
        Accumulator = FMath::Min(Accumulator + Seconds, Dt*6);
        if (Accumulator >= Dt)
        {
            if (Display->Region>=0) Sim->SetDrive(Display->Drive);
            while (Accumulator >= Dt)
            {
                Sim->Step(NextSize(Sim->SizeCm(),Display->Target));
                Accumulator -= Dt;
            }
            Display->UpdateMesh(*Model,*Sim);
        }
    }
    Display->UpdateCamera(World,*Model);
    static FString Preview;
    static const bool Capture = FParse::Value(FCommandLine::Get(),TEXT("TRPFitPreview="),Preview);
    if (Capture)
    {
        static int32 Frame = 0;
        ++Frame;
        if (Display->Tuning)
        {
            auto& Live=*Display->Tuning;
            if (Live.Frame!=Live.Target || Live.Dirty) { --Frame; return; }
            if (Live.Combined && FParse::Param(FCommandLine::Get(),TEXT("TRPTissueCheck")))
            {
                bool Ok=!Live.Blocked && Live.Frame==90;
                UE_LOG(LogTemp,Display,TEXT("TRP_TISSUE_VIEW index=%d mesh=%d stop=%d order=%d mass=%d reference=%d bands=%d springs=%d"),
                    Frame,int(Live.Core),int(Live.Backstop),int(Live.Ordered),Live.MassPreset,int(Display->ShowReference),int(Live.Bands),Live.SpringPreset);
                switch (Frame)
                {
                    case 1: Live.CycleSupport(); Live.Preset(false); break;
                    case 2: Ok &= Display->Compare(true); Live.CycleSupport(); Live.Preset(false); break;
                    case 3: Ok &= Live.Backstop && !Live.Core && Display->Compare(false); break;
                    case 4: Ok &= Display->ShowReference && Display->Compare(false); break;
                    case 5: Live.Ordered=true; Live.MassPreset=2; Live.Preset(false); break;
                    case 6: Live.CycleSprings(); Live.Preset(false); break;
                    case 7:
                        Ok &= Live.SpringPreset==1 && Live.Backstop;
                        Live.NextBody=Live.Sizes/TEXT("Bands"); break;
                    case 8:
                        Ok &= Live.Bands && Live.Backstop && Live.Ordered && Live.MassPreset==2 &&
                              Live.SpringPreset==1 && Display->Reference.IsEmpty();
                        Live.CycleSprings(); Live.Preset(false); break;
                    case 9:
                        Ok &= Live.SpringPreset==2 && !Live.Core;
                        Live.CycleSupport(); Live.Preset(false); break;
                    case 10:
                        Ok &= Live.Core && !Live.Backstop && Live.SpringPreset==0;
                        if (Ok) FPlatformMisc::RequestExit(false);
                        break;
                }
                if (!Ok) FPlatformMisc::RequestExitWithStatus(false,1);
                return;
            }
            if (Live.Combined && FParse::Param(FCommandLine::Get(),TEXT("TRPLayerCheck")))
            {
                const int32 I=(Frame-1)/3;
                if (Frame%3==1)
                {
                    UE_LOG(LogTemp,Display,TEXT("TRP_LAYER_VIEW index=%d step=%d body=%s fabric=%d core=%d slide=%d volume=%d gravity=%d heat=%d depth=%d"),
                        I,Live.Frame,*FPaths::GetCleanFilename(Live.Dir),Live.Material,int(Live.Core),Live.SlideMM,
                        Live.Response,int(Live.Gravity),int(Live.ShowMap),Live.Map.Depths[0]);
                    FScreenshotRequest::RequestScreenshot(Preview/FString::Printf(TEXT("layer%d.png"),I),true,false);
                }
                if (Frame%3==0)
                {
                    Display->Rendered=INDEX_NONE;
                    switch (I)
                    {
                        case 0: Live.DepthMode=true; Live.ShowMap=true; Live.Edit(10); break;
                        case 1: Live.ShowMap=false; Live.Core=false; Live.Preset(false); break;
                        case 2: Live.Core=true; Live.Material=1; Live.Preset(false); break;
                        case 3: Live.NextBody=Live.Sizes/TEXT("Bands"); break;
                        case 4: Live.Response=1; Live.Preset(false); Display->Selected=1; Display->View(true); break;
                        case 5: Live.Response=3; Live.Preset(false); break;
                        case 6: Live.Gravity=true; Live.SlideMM=1; Live.Preset(false); break;
                        case 7: Live.NextBody=Live.Sizes/TEXT("B"); Display->View(false); break;
                        case 8: Live.Width=108; Live.Material=2; Live.Preset(false); break;
                        case 9: FPlatformMisc::RequestExit(false); break;
                    }
                }
                return;
            }
            if (Live.CuffStudy)
            {
                if (Frame%3==1)
                {
                    UE_LOG(LogTemp,Display,TEXT("TRP_CUFF_VIEW step=%d recovery=%d depth=%d slide=%d loss=%.3f rim=%.3f"),
                        Live.Frame,Live.Recovery,Live.DepthMM,Live.SlideMM,Live.LostML,Live.RimMM);
                    FScreenshotRequest::RequestScreenshot(Preview/FString::Printf(TEXT("forearm%d.png"),Frame/3),true,false);
                }
                if (Frame%3==0)
                {
                    Display->Rendered=INDEX_NONE;
                    switch (Frame/3)
                    {
                        case 1: Live.Recovery=25; break;
                        case 2: Live.Recovery=50; break;
                        case 3: Live.DepthMM=5; Live.Preset(false); break;
                        case 4: Live.SlideMM=1; Live.Preset(false); break;
                        case 5: Live.DepthMM=3; Live.Preset(false); break;
                        case 6:
                            if (!FParse::Param(FCommandLine::Get(),TEXT("TRPCuffCycle"))) { FPlatformMisc::RequestExit(false); break; }
                            Live.DepthMM=Live.SlideMM=0;
                            Live.Preset(false);
                            Live.Target=540;
                            break;
                        case 7: Live.Recovery=0; break;
                        case 8: Live.Target=720; Display->View(false); break;
                        default: FPlatformMisc::RequestExit(false); break;
                    }
                }
                return;
            }
            if (Display->HasShirt())
            {
                // Capture settled poses, not intermediate seek frames.
                const bool Cycle=FParse::Param(FCommandLine::Get(),TEXT("TRPShirtCycle"));
                const bool Sizes=FParse::Param(FCommandLine::Get(),TEXT("TRPSizeCheck"));
                const bool Grid=FParse::Param(FCommandLine::Get(),TEXT("TRPGridCheck"));
                if (Grid)
                {
                    // Visit all fits using the same requests as the UI.
                    const int32 I=(Frame-1)/3;
                    if (Frame%3==1)
                    {
                        UE_LOG(LogTemp,Display,TEXT("TRP_GRID_VIEW body=%s width=%d step=%d"),
                            *FPaths::GetCleanFilename(Live.Dir),Live.Width,Live.Frame);
                        if (I%4==0) FScreenshotRequest::RequestScreenshot(Preview/FString::Printf(TEXT("figure%d.png"),I/4),true,false);
                    }
                    if (Frame%3==0)
                    {
                        if (I==19) { FPlatformMisc::RequestExit(false); return; }
                        static const int32 Order[]={100,94,108,116};
                        Live.Width=Order[(I+1)%4];
                        if (I%4==3)
                            Live.NextBody=Live.Sizes/FString::Chr(TEXT('A')+(I+1)/4);
                        else Live.Preset(false);
                    }
                    return;
                }
                if (Frame==2) { Display->View(true); Display->Angle=24; }
                if (Frame==5) Display->Angle=165;
                if (Frame==8) { Display->View(false); Display->Scroll(3); }
                if (Frame==11 && !Cycle && !Sizes) { FPlatformMisc::RequestExit(false); return; }
                if (Frame>=11 && Frame%3==2)
                {
                    const int32 I=(Frame-11)/3;
                    if (Sizes)
                    {
                        static const int32 Widths[]={94,108,116};
                        if (I==3) { FPlatformMisc::RequestExit(false); return; }
                        Live.Width=Widths[I];
                        Live.Preset(false);
                    }
                    else
                    {
                        static const int32 Poses[]={180,360,540,675,720};
                        if (I==5) { FPlatformMisc::RequestExit(false); return; }
                        Live.Target=Poses[I];
                        Display->Selected=I==2?1:0;
                        Display->View(I!=3);
                        if (I==0) Display->Angle=78;
                        if (I==3) Display->Scroll(3);
                    }
                }
                if (Frame%3==1)
                {
                    for (const auto& P:Display->Points) if (P.ContainsNaN()) UE_LOG(LogTemp,Error,TEXT("Invalid shirt point"));
                    UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_VIEW step=%d width=%d"),Live.Frame,Live.Width);
                    FScreenshotRequest::RequestScreenshot(Preview/FString::Printf(TEXT("shirt%d.png"),Frame/3),true,false);
                }
                return;
            }
            if (Frame==1)
            {
                const FString Profile=FPaths::CreateTempFilename(*Preview,TEXT("tuning"),TEXT(".txt"));
                const auto Initial=Live.Map.Levels;
                const bool Saved=Live.Map.Save(Profile);
                Live.Map.Levels[0]=Initial[0]==9 ? 15 : 9;
                if (!Saved || !Live.Map.Read(Profile) || Initial!=Live.Map.Levels)
                    UE_LOG(LogTemp,Error,TEXT("Failed to round-trip stiffness profile"));
                IFileManager::Get().Delete(*Profile);
            }
            if (Frame==2) Live.ShowMap=true;
            if (Frame==5) Display->Angle=180;
            if (Frame==8) { Live.ShowMap=false; Display->Selected=1; Display->View(true); }
            if (Frame==11) { Display->Angle+=140; Display->Scroll(5); }
            if (Frame==14) { Live.Preset(true); Live.ShowMap=true; Display->View(false); }
            if (Frame==17) { Live.Edit(9); Live.Delay=0; Live.ShowMap=false; Display->Selected=0; Display->View(true); }
            if (Frame==20)
            {
                if (!FParse::Param(FCommandLine::Get(),TEXT("TRPInspectElbow"))) { FPlatformMisc::RequestExit(false); return; }
                Live.Map.Levels=Live.Map.Defaults;
                Live.Preset(false);
                Live.Target=540;
                Display->Selected=1;
                Display->View(true);
            }
            if (Frame==23) { Live.Target=630; Display->Angle+=140; Display->Scroll(5); }
            if (Frame==26) { FPlatformMisc::RequestExit(false); return; }
            if (Frame%3==1)
            {
                for (const FVector& P:Display->Points) if (P.ContainsNaN()) UE_LOG(LogTemp,Error,TEXT("Invalid fitting point"));
                UE_LOG(LogTemp,Display,TEXT("TRP_TUNE step=%d heat=%d baseline=%d abdomen=%d"),
                    Live.Frame,int(Live.ShowMap),int(Live.Baseline),Live.Map.Levels[0]);
                FScreenshotRequest::RequestScreenshot(Preview/FString::Printf(TEXT("tune%d.png"),Frame/3),true,false);
            }
            return;
        }
        if (Display->Replay())
        {
            switch (Frame)
            {
                case 1: Display->Seek(180); Display->Angle=60; break;
                case 5: Display->Seek(360); Display->View(true); break;
                case 9: Display->Seek(540); Display->View(false); break;
                case 13: Display->Selected=1; Display->View(true); break;
                case 17: Display->Scroll(9); break;
                case 18: Display->Pan(125,-80); break;
                case 21: Display->Selected=2; Display->View(true); break;
                case 25: Display->View(false); Display->Scroll(-6); break;
                case 29: Display->View(false); Display->Seek(720); break;
                case 33: FPlatformMisc::RequestExit(false); return;
            }
            if (Frame%4==0)
            {
                for (const FVector& P:Display->Points) if (P.ContainsNaN()) UE_LOG(LogTemp,Error,TEXT("Invalid replay point"));
                UE_LOG(LogTemp,Display,TEXT("TRP_REPLAY step=%d zoom=%.4f pan=%.4f"),Display->Rendered,Display->Zoom,Display->PanOffset.Size());
                FScreenshotRequest::RequestScreenshot(Preview/FString::Printf(TEXT("motion%d.png"),Frame/4),true,false);
            }
            return;
        }
        if (Display->Region>=0)
        {
            if (Frame==7) FScreenshotRequest::RequestScreenshot(Preview/TEXT("body.png"),true,false);
            if (Frame>=9)
            {
                const int32 Phase=(Frame-9)%19, Index=(Frame-9)/19;
                if (Index>=5) { FPlatformMisc::RequestExit(false); return; }
                if (!Phase) { Display->Region=Index; Display->View(true); }
                if (Phase==2) Display->Target=Display->Minimum();
                if (Phase==16) FScreenshotRequest::RequestScreenshot(Preview/FString::Printf(TEXT("zone%d.png"),Index),true,false);
            }
            return;
        }
        if (Frame==10 || Frame==26)
            FScreenshotRequest::RequestScreenshot(Preview/(Frame==10 ? TEXT("body.png") : TEXT("arm.png")),true,false);
        if (Frame==13) { Display->View(true); Display->Target=27; }
        if (Frame==30) FPlatformMisc::RequestExit(false);
    }
}

void EndScene()
{
    using namespace CuffSceneState;
    if (Viewport.IsValid() && Panel) Viewport->RemoveViewportWidgetContent(Panel.ToSharedRef());
    Panel.Reset();
    Display.Reset();
    Sim.Reset();
    Model.Reset();
}
}
