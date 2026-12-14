#include "CoreMinimal.h"
#include "Engine/World.h"
#include "Modules/ModuleManager.h"

class FTRPModule final : public FDefaultGameModuleImpl
{
public:
    virtual void StartupModule() override
    {
        if (FParse::Param(FCommandLine::Get(), TEXT("TRPSmoke")))
        {
            FWorldDelegates::OnWorldTickStart.AddRaw(this, &FTRPModule::CheckWorld);
        }
    }

    virtual void ShutdownModule() override
    {
        FWorldDelegates::OnWorldTickStart.RemoveAll(this);
    }

private:
    void CheckWorld(UWorld* World, ELevelTick, float)
    {
        if (World && World->IsGameWorld() && World->HasBegunPlay() && !IsEngineExitRequested())
        {
            UE_LOG(LogTemp, Display, TEXT("TRP_SMOKE_READY map=%s"), *World->GetMapName());
            FPlatformMisc::RequestExit(false);
        }
    }
};

IMPLEMENT_PRIMARY_GAME_MODULE(FTRPModule, TRP, "TRP");
