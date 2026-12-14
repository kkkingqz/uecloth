#include "TRPDropBody.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/BoxComponent.h"
#include "Components/LightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/DirectionalLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Serialization/JsonSerializer.h"

DEFINE_LOG_CATEGORY_STATIC(LogTRPDrop, Log, All);

ATRPDropBody::ATRPDropBody()
{
    Body = CreateDefaultSubobject<UBoxComponent>(TEXT("Body"));
    SetRootComponent(Body);
    Body->InitBoxExtent(FVector(50));
    Body->SetMobility(EComponentMobility::Movable);
    Body->SetCollisionProfileName(TEXT("BlockAllDynamic"));
}

void ATRPDropBody::NotifyHit(UPrimitiveComponent* MyComp, AActor* Other, UPrimitiveComponent* OtherComp,
    bool bSelfMoved, FVector Location, FVector Normal, FVector Impulse, const FHitResult& Hit)
{
    Super::NotifyHit(MyComp, Other, OtherComp, bSelfMoved, Location, Normal, Impulse, Hit);
    if (Other && Other == Floor.Get())
    {
        bHitFloor = true;
    }
}

class FTRPDropModule final : public IModuleInterface
{
    static constexpr double Dt = 1.0 / 60.0;
    const FVector Origin{10000, 0, 0}; // Keep clear of the default player at the map origin.
    FString Output;
    FString Frames;
    TWeakObjectPtr<ATRPDropBody> Cube;
    double Height = 0;
    int32 Steps = 0;
    int32 Step = 0;
    int32 FirstHit = -1;
    int32 FirstSleep = -1;
    bool bStarted = false;

public:
    virtual void StartupModule() override
    {
        UE_LOG(LogTRPDrop, Display, TEXT("TRP_DROP_PLUGIN_READY"));
        if (FParse::Param(FCommandLine::Get(), TEXT("TRPDrop")))
        {
            FApp::SetFixedDeltaTime(Dt);
            FApp::SetUseFixedTimeStep(true);
            FWorldDelegates::OnWorldPostActorTick.AddRaw(this, &FTRPDropModule::AfterPhysics);
        }
    }

    virtual void ShutdownModule() override
    {
        FWorldDelegates::OnWorldPostActorTick.RemoveAll(this);
    }

private:
    void Fail(const TCHAR* Reason)
    {
        UE_LOG(LogTRPDrop, Error, TEXT("TRP_DROP_FAILED %s"), Reason);
        FPlatformMisc::RequestExitWithStatus(false, 1);
    }

    bool ReadConfig()
    {
        FString Json;
        TSharedPtr<FJsonObject> Config;
        double Count = 0;
        return FParse::Value(FCommandLine::Get(), TEXT("TRPOutput="), Output)
            && !Output.IsEmpty()
            && FFileHelper::LoadFileToString(Json, *FPaths::Combine(Output, TEXT("config.json")))
            && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Config)
            && Config.IsValid() && Config->Values.Num() == 2
            && Config->HasTypedField<EJson::Number>(TEXT("drop_height_cm"))
            && Config->HasTypedField<EJson::Number>(TEXT("steps"))
            && Config->TryGetNumberField(TEXT("drop_height_cm"), Height)
            && Height >= 1 && Height <= 1000
            && Config->TryGetNumberField(TEXT("steps"), Count)
            && Count >= 1 && Count <= 3600 && Count == FMath::FloorToDouble(Count)
            && Config->TryGetNumberField(TEXT("steps"), Steps);
    }

    bool Setup(UWorld* World)
    {
        auto* Floor = World->SpawnActor<ATRPDropBody>(Origin - FVector(0, 0, 10), FRotator::ZeroRotator);
        Cube = World->SpawnActor<ATRPDropBody>(Origin + FVector(0, 0, Height + 50), FRotator::ZeroRotator);
        if (!Floor || !Cube.IsValid()) return false;
        Floor->SetActorScale3D(FVector(10, 10, 0.2));
        Cube->Floor = Floor;
        Cube->Body->SetLinearDamping(0);
        Cube->Body->SetNotifyRigidBodyCollision(true);
        Cube->Body->SetSimulatePhysics(true);
        Cube->Body->WakeAllRigidBodies();
        if (!Cube->Body->IsSimulatingPhysics()) return false;

        if (!FParse::Param(FCommandLine::Get(), TEXT("nullrhi")))
        {
            UStaticMesh* Box = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
            UMaterialInterface* Surface = LoadObject<UMaterialInterface>(nullptr,
                TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
            if (!Box || !Surface) return false;
            for (ATRPDropBody* Actor : {Floor, Cube.Get()})
            {
                auto* Visual = NewObject<UStaticMeshComponent>(Actor);
                Visual->SetCollisionEnabled(ECollisionEnabled::NoCollision);
                Visual->SetupAttachment(Actor->Body);
                Visual->SetStaticMesh(Box);
                auto* Material = Visual->CreateDynamicMaterialInstance(0, Surface);
                if (!Material) return false;
                Material->SetVectorParameterValue(TEXT("Color"), Actor == Floor
                    ? FLinearColor(0.12f, 0.19f, 0.26f) : FLinearColor(0.95f, 0.27f, 0.04f));
                Visual->RegisterComponent();
            }
            APlayerController* Player = World->GetFirstPlayerController();
            const FVector Target = Origin + FVector(0, 0, Height * 0.5 + 50);
            const FVector Offset = FVector(-1, -0.65, 0.32) * (Height + 300);
            auto* Camera = World->SpawnActor<ACameraActor>(Target + Offset, (-Offset).Rotation());
            auto* Light = World->SpawnActor<ADirectionalLight>(Origin, FRotator(-55, 25, 0));
            if (!Camera || !Light || !Player) return false;
            Camera->GetCameraComponent()->SetFieldOfView(70);
            auto& Settings = Camera->GetCameraComponent()->PostProcessSettings;
            Settings.bOverride_MotionBlurAmount = true;
            Settings.MotionBlurAmount = 0;
            Light->GetLightComponent()->SetMobility(EComponentMobility::Movable);
            Light->GetLightComponent()->SetIntensity(8);
            Player->SetViewTarget(Camera);
        }
        Frames = TEXT("step,time_s,x_cm,y_cm,z_cm,vx_cm_s,vy_cm_s,vz_cm_s,hit_floor,awake\n");
        return true;
    }

    bool Save(const TCHAR* Name, const FString& Contents) const
    {
        return FFileHelper::SaveStringToFile(Contents, *FPaths::Combine(Output, Name),
            FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }

    void AfterPhysics(UWorld* World, ELevelTick, float DeltaSeconds)
    {
        if (!World || !World->IsGameWorld() || !World->HasBegunPlay() || IsEngineExitRequested()) return;
        if (!bStarted)
        {
            if (!ReadConfig()) return Fail(TEXT("Invalid config.json or -TRPOutput"));
            if (!Setup(World)) return Fail(TEXT("Could not create scene"));
            bStarted = true; // Initial state sampled before the first physics update.
        }
        else
        {
            if (!Cube.IsValid()) return Fail(TEXT("Lost cube"));
            if (World != Cube->GetWorld()) return;
            if (!FMath::IsNearlyEqual(double(DeltaSeconds), Dt, 1e-6)) return Fail(TEXT("Unexpected timestep"));
            ++Step;
        }

        const FVector P = Cube->GetActorLocation() - Origin;
        const FVector V = Cube->Body->GetPhysicsLinearVelocity();
        if (P.ContainsNaN() || V.ContainsNaN()) return Fail(TEXT("Non-finite physics sample"));
        const bool bAwake = Cube->Body->IsAnyRigidBodyAwake();
        const bool bHit = Cube->bHitFloor;
        Cube->bHitFloor = false;
        if (bHit && FirstHit < 0) FirstHit = Step;
        if (!bAwake && FirstHit >= 0 && FirstSleep < 0) FirstSleep = Step;
        Frames.Appendf(TEXT("%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%d,%d\n"),
            Step, Step * Dt, P.X, P.Y, P.Z, V.X, V.Y, V.Z, int32(bHit), int32(bAwake));
        if (Step != Steps) return;

        const FString Summary = FString::Printf(
            TEXT("{\"scenario_id\":\"G0-05\",\"candidate\":\"Chaos\",\"step_s\":%.12f,")
            TEXT("\"gravity_cm_s2\":%.6f,\"samples\":%d,\"first_hit_step\":%s,\"first_sleep_step\":%s,")
            TEXT("\"final_z_cm\":%.9f,\"final_speed_cm_s\":%.9f,\"final_awake\":%s,\"raw_series_uri\":\"frames.csv\"}\n"),
            Dt, World->GetGravityZ(), Step + 1,
            FirstHit < 0 ? TEXT("null") : *FString::FromInt(FirstHit),
            FirstSleep < 0 ? TEXT("null") : *FString::FromInt(FirstSleep),
            P.Z, V.Size(), bAwake ? TEXT("true") : TEXT("false"));
        if (!Save(TEXT("frames.csv"), Frames) || !Save(TEXT("metrics.json"), Summary))
            return Fail(TEXT("Cannot write results"));
        UE_LOG(LogTRPDrop, Display, TEXT("TRP_DROP_COMPLETE steps=%d first_hit=%d first_sleep=%d"), Step, FirstHit, FirstSleep);
        FPlatformMisc::RequestExit(false);
    }
};

IMPLEMENT_MODULE(FTRPDropModule, TRPDrop)
