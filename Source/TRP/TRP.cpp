#include "Private/CuffScene.h"
#include "Private/FittingRoom/Room.h"
#include "Private/SleeveMotion.h"
#include "CoreMinimal.h"
#include "Private/TissueLab/TissueModel.h"
#include "Engine/World.h"
#include "Modules/ModuleManager.h"

#if WITH_EDITOR
namespace TRPHeadCheck { bool Run(UWorld* World, const FString& Argument); }
namespace TRPPoseStudy { bool Run(UWorld* World, const FString& Path); }
namespace TRPWaist { bool Check(const FString& Path); }
namespace TRPSecondaryMotion { bool Run(UWorld* World, const FString& Path); }
namespace TRPBodyVariants { bool Run(const FString& Path); }
namespace TRPBakedTee { bool Run(UWorld* World, const FString& Path); }
namespace TRPFabric { bool Run(const FString& Path); }
#endif

class FTRPModule final : public FDefaultGameModuleImpl
{
    FString RoomPath, FitPath, SleevePath;
    FString FabricPath, BakedTeePath, BodyVariantsPath, SecondaryMotionPath, TissuePath, WaistPath, PoseStudyPath, HeadCheckArgument;
    bool bActive = false;
public:
    virtual void StartupModule() override
    {
        if (FParse::Value(FCommandLine::Get(), TEXT("TRPFittingRoom="), RoomPath) ||
#if WITH_EDITOR
            FParse::Value(FCommandLine::Get(), TEXT("TRPHeadCheck="), HeadCheckArgument, false) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPPoseStudy="), PoseStudyPath) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPWaistState="), WaistPath) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPTissueLab="), TissuePath) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPSecondaryMotion="), SecondaryMotionPath) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPBodyVariants="), BodyVariantsPath) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPBakedTee="), BakedTeePath) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPFabricMechanics="), FabricPath) ||
#endif
            FParse::Value(FCommandLine::Get(), TEXT("TRPSleeve="), SleevePath) ||
            FParse::Value(FCommandLine::Get(), TEXT("TRPFit="), FitPath) || FParse::Param(FCommandLine::Get(), TEXT("TRPSmoke")))
        {
            FWorldDelegates::OnWorldTickStart.AddRaw(this, &FTRPModule::CheckWorld);
        }
    }

    virtual void ShutdownModule() override
    {
        FWorldDelegates::OnWorldTickStart.RemoveAll(this);
#if WITH_EDITOR
        TRPTissue::End();
#endif
        TRPRoom::End();
        TRPNative::EndScene();
    }

private:
    void CheckWorld(UWorld* World, ELevelTick, float)
    {
        if (World && World->IsGameWorld() && World->HasBegunPlay() && !IsEngineExitRequested())
        {
#if WITH_EDITOR
            if (!PoseStudyPath.IsEmpty())
            {
                const bool Success = TRPPoseStudy::Run(World,PoseStudyPath);
                if (!Success) { UE_LOG(LogTemp, Error, TEXT("TRP_POSE_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
            if (!WaistPath.IsEmpty())
            {
                const bool Success = TRPWaist::Check(WaistPath);
                if (!Success) { UE_LOG(LogTemp, Error, TEXT("TRP_WAIST_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
            if (!TissuePath.IsEmpty())
            {
                if (!TRPTissue::Tick(World,TissuePath,World->GetDeltaSeconds()))
                {
                    UE_LOG(LogTemp,Error,TEXT("TRP_TISSUE_FAILED"));
                    FPlatformMisc::RequestExitWithStatus(false,1);
                }
                return;
            }
            if (!SecondaryMotionPath.IsEmpty())
            {
                const bool Success = TRPSecondaryMotion::Run(World, SecondaryMotionPath);
                if (Success) { UE_LOG(LogTemp, Display, TEXT("TRP_SECONDARY_COMPLETE")); }
                else { UE_LOG(LogTemp, Error, TEXT("TRP_SECONDARY_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
            if (!BodyVariantsPath.IsEmpty())
            {
                const bool Success = TRPBodyVariants::Run(BodyVariantsPath);
                if (Success) { UE_LOG(LogTemp, Display, TEXT("TRP_BODY_VARIANTS_COMPLETE")); }
                else { UE_LOG(LogTemp, Error, TEXT("TRP_BODY_VARIANTS_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
            if (!BakedTeePath.IsEmpty())
            {
                const bool Success = TRPBakedTee::Run(World, BakedTeePath);
                if (Success) { UE_LOG(LogTemp, Display, TEXT("TRP_TEE_COMPLETE")); }
                else { UE_LOG(LogTemp, Error, TEXT("TRP_TEE_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
            if (!FabricPath.IsEmpty())
            {
                const bool Success=TRPFabric::Run(FabricPath);
                if (Success) { UE_LOG(LogTemp, Display, TEXT("TRP_FABRIC_COMPLETE")); }
                else { UE_LOG(LogTemp, Error, TEXT("TRP_FABRIC_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
            if (!HeadCheckArgument.IsEmpty())
            {
                const bool Success = TRPHeadCheck::Run(World, HeadCheckArgument);
                if (Success) { UE_LOG(LogTemp, Display, TEXT("TRP_HEAD_CHECK_COMPLETE")); }
                else { UE_LOG(LogTemp, Error, TEXT("TRP_HEAD_CHECK_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
#endif
            if (!RoomPath.IsEmpty())
            {
                if (!bActive && !TRPRoom::Start(World,RoomPath))
                {
                    UE_LOG(LogTemp,Error,TEXT("TRP_ROOM_FAILED %s"),*RoomPath);
                    FPlatformMisc::RequestExitWithStatus(false,1);
                    return;
                }
                bActive=true;
                TRPRoom::Tick(World,World->GetDeltaSeconds());
                return;
            }
            if (!SleevePath.IsEmpty())
            {
                const bool Success = TRPNative::RunSleeveMotion(SleevePath);
                if (Success) { UE_LOG(LogTemp, Display, TEXT("TRP_SLEEVE_COMPLETE")); }
                else { UE_LOG(LogTemp, Error, TEXT("TRP_SLEEVE_FAILED")); }
                FPlatformMisc::RequestExitWithStatus(false, Success ? 0 : 1);
                return;
            }
            if (!FitPath.IsEmpty())
            {
                if (!bActive && !TRPNative::StartScene(World, FitPath))
                {
                    UE_LOG(LogTemp, Error, TEXT("TRP_FIT_FAILED %s"), *FitPath);
                    FPlatformMisc::RequestExitWithStatus(false, 1);
                    return;
                }
                bActive = true;
                TRPNative::TickScene(World, World->GetDeltaSeconds());
                return;
            }
            UE_LOG(LogTemp, Display, TEXT("TRP_SMOKE_READY map=%s"), *World->GetMapName());
            FPlatformMisc::RequestExit(false);
        }
    }
};

IMPLEMENT_PRIMARY_GAME_MODULE(FTRPModule, TRP, "TRP");
