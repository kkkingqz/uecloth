#include "SurfacePlayback.h"
#include "Misc/FileHelper.h"
#include "RHI.h"
#include "UnrealClient.h"
#include "HAL/PlatformMemory.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#endif

namespace TRPRoom
{
// One submitted pose per viewport tick. Keep control tests, file writes and clip changes
// outside the measured intervals. GPU queries arrive asynchronously.
struct FStudioProfile
{
    enum EPhase { Warmup, LoadPair, StartPass, Samples, EndPass, Done } Phase=Warmup;
    int32 Warm=0, Pair=0, Pass=0, Index=0, Submitted=0;
    bool Short=FParse::Param(FCommandLine::Get(),TEXT("TRPStudioSmoke"));
    FString Rows;
    TArray<uint32> Hash;
    TArray<FVector3f> MidSkin,MidCloth;
    double Last=0.,Cpu=0.,Solve=0.,LoadMs=0.;
    int32 ValidGpu=0;
    const TCHAR* Name() const { return Pass==0?TEXT("reference"):Pass==1?TEXT("live"):TEXT("replay"); }
};

bool FSurfacePlayback::CheckHistory()
{
    // Re-enter a moving clip with a different active solver and compare a direct seek
    // against sequential playback. Report numerical differences after cold restarts.
    const int32 Target=FMath::Min(24,Current().Count-2);
    const FString Figure=BodyKey, Code=Item;
    SetMode(2);
    Select(Clip,true);
    for (int32 I=0;I<=Target;++I)
    {
        Frame=I;
        if (!Draw()) return false;
    }
    const auto Skin=Parts[0].Raw, Cloth=Parts[1].Raw;
    SetMode(0);
    const int32 Alt=(BodyKeys.IndexOfByKey(Figure)+1)%BodyKeys.Num();
    if (!ChangePair(BodyKeys[Alt],Code) || !ChangePair(Figure,Code)) return false;
    if (Playing || Frame!=Target || Skin!=Parts[0].Raw) return false;
    SetMode(2);
    if (!PrepareView() || Pending || Skin!=Parts[0].Raw || Cloth!=Parts[1].Raw) return false;
    // Recover the same clip again after selecting a second movement on this pair.
    Select((Clip+1)%Clips.Num(),false);
    if (!Draw()) return false;
    Select((Clip+Clips.Num()-1)%Clips.Num(),false);
    Seek(Target);
    if (!PrepareView() || Pending || Skin!=Parts[0].Raw || Cloth!=Parts[1].Raw) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_STUDIO_RESTORED %s %s clip=%s frame=%d"),*Figure,*Code,*Current().Key,Frame);
    // Separately measure the result if a history is evicted.
    SetMode(0);
    if (!ChangePair(BodyKeys[Alt],Code)) return false;
    Recent.Reset();
    if (!ChangePair(Figure,Code)) return false;
    SetMode(2);
    int32 Wait=0;
    do
    {
        if (!PrepareView() || ++Wait>Target+2) return false;
    } while (Pending);
    if (Skin!=Parts[0].Raw || (Hybrid && Wait!=Target+1)) return false;
    double Delta=0;
    for (int32 I=0;I<Cloth.Num();++I)
        Delta=FMath::Max(Delta,1000.*(Cloth[I]-Parts[1].Raw[I]).Size());
    const auto Cached=Parts[1].Raw;
    // Repeated seeks must reuse exactly the same cloth, even after reversing.
    for (int32 I=0;I<3;++I)
    {
        Seek(0);
        if (!Draw()) return false;
        Seek(Target);
        if (!Draw() || Cached!=Parts[1].Raw || Skin!=Parts[0].Raw) return false;
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_STUDIO_SEEK %s %s clip=%s frame=%d ticks=%d cold_max_mm=%.6f"),
        *BodyKey,*Item,*Current().Key,Frame,Wait,Delta);
    return true;
}

bool FSurfacePlayback::Measure(UWorld* World)
{
    if (!Profile)
    {
        if (BodyKeys.IsEmpty() || Items.IsEmpty() || !GSupportsTimestampRenderQueries ||
            !IFileManager::Get().DirectoryExists(*ProfileDir)) return false;
        Profile=MakeShared<FStudioProfile>();
        int32 X=0,Y=0;
        World->GetFirstPlayerController()->GetViewportSize(X,Y);
        UE_LOG(LogTemp,Display,TEXT("TRP_STUDIO_BEGIN resolution=%dx%d initial_ms=%.3f"),X,Y,LoadMs);
    }
    FStudioProfile& S=*Profile;
    using F=FStudioProfile;
    const double Now=FPlatformTime::Seconds();
    if (S.Phase==F::Samples || S.Phase==F::EndPass)
    {
        const double Gpu=FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
        if (Gpu>0) ++S.ValidGpu;
        S.Rows+=FString::Printf(TEXT("%d,%.5f,%.5f,%.5f,%.5f\n"),S.Submitted-1,(Now-S.Last)*1000.,Gpu,S.Cpu,S.Solve);
    }
    Camera(World,false);
    if (S.Phase==F::Warmup)
    {
#if WITH_EDITOR
        if (GShaderCompilingManager && GShaderCompilingManager->IsCompiling()) return true;
#endif
        if (++S.Warm==45 && S.Short)
            FScreenshotRequest::RequestScreenshot(ProfileDir/TEXT("start.png"),true,false);
        if (S.Warm==65 && S.Short && Hybrid) ToggleZones();
        if (S.Warm==78 && S.Short)
            FScreenshotRequest::RequestScreenshot(ProfileDir/TEXT("zones.png"),true,false);
        if (S.Warm>=96)
        {
            if (Zones) ToggleZones();
            if (Playing || Frame || !CheckWardrobe()) return false;
            Recent.Reset();
            S.Phase=F::LoadPair;
        }
        return true;
    }
    if (S.Phase==F::LoadPair)
    {
        if (S.Pair>=(S.Short?1:BodyKeys.Num()*Items.Num()))
        {
            S.Phase=F::Done;
            return true;
        }
        const FString Figure=S.Short?BodyKey:BodyKeys[S.Pair/Items.Num()];
        const FString Code=S.Short?Item:Items[S.Pair%Items.Num()];
        SetMode(0);
        Select(0,false);
        const double T=FPlatformTime::Seconds();
        if (!ChangePair(Figure,Code)) return false;
        S.LoadMs=(FPlatformTime::Seconds()-T)*1000.;
        UE_LOG(LogTemp,Display,TEXT("TRP_STUDIO_PAIR %s %s load_ms=%.3f hybrid=%d"),*BodyKey,*Item,S.LoadMs,int(Hybrid.IsValid()));
        S.Index=S.Pass=0;
        S.Phase=F::StartPass;
        return true;
    }
    if (S.Phase==F::StartPass)
    {
        Select(S.Index,false);
        SetMode(S.Pass?2:0);
        S.Submitted=S.ValidGpu=0;
        if (S.Pass!=2) S.Hash.Reset();
        S.Rows=TEXT("frame,interval_ms,gpu_async_ms,draw_cpu_ms,chaos_cpu_ms\n");
        S.Phase=F::Samples;
    }
    if (S.Phase==F::Samples)
    {
        Frame=S.Submitted;
        const double Begin=FPlatformTime::Seconds();
        if (!Draw()) return false;
        S.Cpu=(FPlatformTime::Seconds()-Begin)*1000.;
        S.Solve=LastSolveMs;
        S.Last=Now;
        const auto& Cloth=Parts[1].Raw;
        const uint32 Hash=FCrc::MemCrc32(Cloth.GetData(),Cloth.Num()*sizeof(FVector3f));
        if (S.Pass==2)
        {
            if (Hash!=S.Hash[Frame]) return false;
        }
        else S.Hash.Add(Hash);
        if (Frame==Current().Count/2)
        {
            S.MidSkin=Parts[0].Raw;
            S.MidCloth=Cloth;
        }
        if (++S.Submitted==Current().Count) S.Phase=F::EndPass;
        return true;
    }
    if (S.Phase==F::EndPass)
    {
        const auto Memory=FPlatformMemory::GetStats();
        const FString Id=BodyKey+TEXT("_")+Item+TEXT("_")+Current().Key+TEXT("_")+S.Name();
        if (!FFileHelper::SaveStringToFile(S.Rows,*(ProfileDir/(Id+TEXT(".csv"))),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        if (S.ValidGpu<1)
        {
            UE_LOG(LogTemp,Error,TEXT("TRP_STUDIO_NO_GPU %s"),*Id);
            return false;
        }
        // Wrap, rewind, compare at fixed camera, and replay the identical cached pose.
        Loop=true;
        Playing=true;
        Advance(1./60.);
        Loop=false;
        if (!Playing || Frame || !Draw() || FCrc::MemCrc32(Parts[1].Raw.GetData(),Parts[1].Raw.Num()*sizeof(FVector3f))!=S.Hash[0]) return false;
        Seek(Current().Count/2);
        if (!Draw() || Playing || S.MidSkin!=Parts[0].Raw || S.MidCloth!=Parts[1].Raw) return false;
        if (Mode)
        {
            SetMode(0);
            if (!Draw() || S.MidSkin!=Parts[0].Raw) return false;
            SetMode(2);
            if (!Draw() || S.MidCloth!=Parts[1].Raw) return false;
        }
        PingPong=true;
        Seek(Current().Count-1);
        Playing=true;
        for (int32 I=0; I<3; ++I)
        {
            Advance(1./60.);
            if (!Reverse || Frame!=Current().Count-2 || !Draw() ||
                FCrc::MemCrc32(Parts[1].Raw.GetData(),Parts[1].Raw.Num()*sizeof(FVector3f))!=S.Hash[Frame]) return false;
            Advance(double(2*(Current().Count-1)-1)/60.);
            if (Frame!=Current().Count-1 || !Draw() ||
                FCrc::MemCrc32(Parts[1].Raw.GetData(),Parts[1].Raw.Num()*sizeof(FVector3f))!=S.Hash.Last()) return false;
        }
        PingPong=Reverse=Playing=false;
        UE_LOG(LogTemp,Display,TEXT("TRP_STUDIO_PASS %s frames=%d valid_gpu=%d rss=%llu peak=%llu cache=%lld"),
            *Id,S.Submitted,S.ValidGpu,Memory.UsedPhysical,Memory.PeakUsedPhysical,
            Hybrid?int64(Hybrid->Cache.GetAllocatedSize()):int64(0));
        if (!Hybrid || ++S.Pass>2)
        {
            S.Pass=0;
            if (++S.Index>=(S.Short?1:Clips.Num()))
            {
                if (!CheckHistory()) return false;
                ++S.Pair;
                S.Phase=F::LoadPair;
                return true;
            }
        }
        S.Phase=F::StartPass;
        return true;
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_STUDIO_COMPLETE pairs=%d"),S.Pair);
    FPlatformMisc::RequestExit(false);
    return true;
}
}
