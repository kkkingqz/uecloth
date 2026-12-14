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
static TSharedPtr<SWidget> Panel;
static TWeakObjectPtr<UGameViewportClient> Viewport;
static TUniquePtr<FFitDisplay> Display;
static TUniquePtr<FSceneModel> Model;
static TUniquePtr<FCuffSimulation> Sim;

bool StartScene(UWorld* World, const FString& File)
{
    Model = MakeUnique<FSceneModel>();
    if (!Model->Load(File)) return false;
    FString Unused;
    Sim = MakeUnique<FCuffSimulation>(FTrial{TEXT("cloth"), 30, true, Unused, Model->Pose});
    if (!Sim->IsReady()) return false;
    Display = MakeUnique<FFitDisplay>();
    if (!Display->Setup(World,*Model,*Sim)) return false;
    FString Dir;
    if (FParse::Value(FCommandLine::Get(), TEXT("TRPFitCheck="), Dir))
    {
        if (!CheckCycle(*Model, *Sim, Dir)) return false;
        Display->UpdateMesh(*Model,*Sim);
        for (const FVector& P : Display->Points) if (P.ContainsNaN()) return false;
        UE_LOG(LogTemp, Display, TEXT("TRP_FIT_CHECK_COMPLETE"));
        FPlatformMisc::RequestExit(false);
    }
    else
    {
        for (int32 I=0; I<60; ++I) Sim->Step(30);
        Display->UpdateMesh(*Model,*Sim);
        Viewport = World->GetGameViewport();
        Panel = AddFitPanel(World,Display.Get());
        if (!Panel) return false;
        UE_LOG(LogTemp, Display, TEXT("TRP_FIT_READY"));
    }
    return true;
}

void TickScene(UWorld* World, float Seconds)
{
    if (!Panel || IsEngineExitRequested()) return;
    static float Accumulator = 0;
    Accumulator = FMath::Min(Accumulator + Seconds, Dt*6);
    if (Accumulator >= Dt)
    {
        while (Accumulator >= Dt)
        {
            Sim->Step(NextSize(Sim->SizeCm(),Display->Target));
            Accumulator -= Dt;
        }
        Display->UpdateMesh(*Model,*Sim);
    }
    Display->UpdateCamera(World,*Model);
    static FString Preview;
    static const bool Capture = FParse::Value(FCommandLine::Get(),TEXT("TRPFitPreview="),Preview);
    if (Capture)
    {
        static int32 Frame = 0;
        ++Frame;
        if (Frame==10 || Frame==26)
            FScreenshotRequest::RequestScreenshot(Preview/(Frame==10 ? TEXT("body.png") : TEXT("arm.png")),true,false);
        if (Frame==13) { Display->View(true); Display->Target=27; }
        if (Frame==30) FPlatformMisc::RequestExit(false);
    }
}

void EndScene()
{
    if (Viewport.IsValid() && Panel) Viewport->RemoveViewportWidgetContent(Panel.ToSharedRef());
    Panel.Reset();
    Display.Reset();
    Sim.Reset();
    Model.Reset();
}
}
