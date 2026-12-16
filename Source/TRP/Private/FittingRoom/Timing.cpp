#include "Room.h"
#include "DynamicRHI.h"
#include "RHI.h"
#include "Misc/FileHelper.h"

namespace TRPRoom
{
bool SetupTiming(FRoom& State)
{
    State.Adapter=GRHIAdapterName;
    const FString Api=GDynamicRHI?GDynamicRHI->GetName():TEXT("None");
    // Vulkan rejects CPU adapters unless explicitly allowed. Also check the actual selected vendor.
    State.Hardware=Api.Contains(TEXT("Vulkan")) && (GRHIVendorId==0x10de || GRHIVendorId==0x1002 || GRHIVendorId==0x8086)
        && !State.Adapter.IsEmpty() && !State.Adapter.Contains(TEXT("llvmpipe")) && !State.Adapter.Contains(TEXT("SwiftShader"));
    UE_LOG(LogTemp,Display,TEXT("TRP_RENDER api=%s device=%s vendor=%x id=%x hardware=%d timestamps=%d solver=CPU"),
        *Api,*State.Adapter,GRHIVendorId,GRHIDeviceId,int(State.Hardware),int(GSupportsTimestampRenderQueries));
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPGpuRun")) && (!State.Hardware || !GSupportsTimestampRenderQueries))
    {
        UE_LOG(LogTemp,Error,TEXT("TRP_GPU_REJECTED Hardware Vulkan with timestamps required"));
        return false;
    }
    return true;
}

void UpdateTiming(FRoom& S)
{
    if (!S.Hardware) return;
    S.GpuMs=FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
    if (!FParse::Param(FCommandLine::Get(),TEXT("TRPGpuRun"))) return;
    static int32 Frame=-60;
    static double Last=0;
    static FString Rows=TEXT("tick,pose,frame_ms,gpu_ms_async,simulation_cpu_ms\n");
    static TArray<double> Wall,Gpu,Cpu;
    const double Now=FPlatformTime::Seconds();
    if (Frame==-60)
    {
        if (!S.Sim->Substeps || S.Data.Static() || !S.Data.Clips.Num())
        {
            FPlatformMisc::RequestExitWithStatus(false,1);
            return;
        }
        S.Loop=true;
        S.Play(0);
    }
    if (Frame>=0)
    {
        Wall.Add((Now-Last)*1000);
        Cpu.Add(S.Sim->StepMs);
        if (S.GpuMs>0) Gpu.Add(S.GpuMs);
        Rows+=FString::Printf(TEXT("%d,%d,%.5f,%.5f,%.5f\n"),Frame,S.Frame,Wall.Last(),S.GpuMs,Cpu.Last());
    }
    Last=Now;
    if (++Frame<240 && !S.Failed) return;
    FString Output;
    const bool Success=!S.Failed && Gpu.Num()>=228 && FParse::Value(FCommandLine::Get(),TEXT("TRPGpuOut="),Output) &&
        FFileHelper::SaveStringToFile(Rows,*Output,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    if (Success)
    {
        Wall.Sort(); Gpu.Sort(); Cpu.Sort();
        UE_LOG(LogTemp,Display,TEXT("TRP_GPU_COMPLETE device=%s case=%s frames=%d gpu_samples=%d frame_ms_p50_p95=%.3f/%.3f gpu_ms_p50_p95=%.3f/%.3f cpu_solver_ms_p50_p95=%.3f/%.3f"),
            *S.Adapter,*S.Current().File,Wall.Num(),Gpu.Num(),Wall[119],Wall[227],Gpu[(Gpu.Num()-1)/2],
            Gpu[FMath::CeilToInt(.95*Gpu.Num())-1],Cpu[119],Cpu[227]);
    }
    else { UE_LOG(LogTemp,Error,TEXT("TRP_GPU_INVALID frames=%d gpu_samples=%d"),Wall.Num(),Gpu.Num()); }
    FPlatformMisc::RequestExitWithStatus(false,Success?0:1);
}
}
