#include "CuffSimulation.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ClothMesh.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"

namespace TRPNative
{
struct FCuffSimulation::FImpl
{
    FMesh Mesh;
    Chaos::FClothingSimulationConfig Config;
    TUniquePtr<Chaos::FClothingSimulationCloth> Cloth;
    TUniquePtr<Chaos::FClothingSimulationSolver> Solver;
    TArray<FVector3f> Snapshot;
    bool Ready = false;

    explicit FImpl(const FTrial& Trial) : Mesh(Trial)
    {
        auto* Settings = NewObject<UChaosClothConfig>();
        Settings->bUseSelfCollisions = Trial.Contact;
        Settings->SelfCollisionThickness = 0.1f;
        Settings->SelfCollisionFriction = 0.5f;
        Settings->AnimDriveStiffness = {0.f, 0.74f};
        Settings->AnimDriveDamping = {0.f, 0.f};
        Settings->BendingStiffnessWeighted = {0.8f, 0.8f};
        if (Trial.Name == TEXT("cloth"))
        {
            // Resist sharp folds but let the arm shorten under compression.
            // Drive weights are one on the arm and zero on the band.
            Settings->bUseBendingElements = true;
            Settings->EdgeStiffnessWeighted = {1.f, 0.55f};
            Settings->AreaStiffnessWeighted = {1.f, 0.55f};
        }
        Settings->DampingCoefficient = 0.5f;
        Settings->GravityScale = 0.f;
        auto* Shared = NewObject<UChaosClothSharedSimConfig>();
        Shared->IterationCount = 5;
        Shared->SubdivisionCount = 2;
        Config.Initialize(Settings, Shared, true);
        Cloth = MakeUnique<Chaos::FClothingSimulationCloth>(&Config, &Mesh, TArray<Chaos::FClothingSimulationCollider*>(), 0);
        Solver = MakeUnique<Chaos::FClothingSimulationSolver>(&Config, false);
        Solver->SetGravity(Chaos::TVec3<float>(0.f));
        Solver->AddCloth(Cloth.Get());
        Solver->Update(0.f);
        const int32 Id = Cloth->GetParticleRangeId(Solver.Get());
        if (Id == INDEX_NONE) return;
        auto X = Solver->GetParticleXsView(Id);
        auto P = Solver->GetParticlePandInvMsView(Id);
        if (X.Num() != SkinCount + BandCount) return;
        // Stretch the relaxed band over the arm just once, after rest shape setup.
        for (int32 I = 0; I < BandCount; ++I)
        {
            const auto Surface = Trial.ArmPoint(I + (SkinCount - BandCount) / 2);
            const FVector3f X0 = Surface + Surface.GetSafeNormal2D() * (StartRadius - ArmRadius);
            P[SkinCount + I].P = X[SkinCount + I] = X0;
        }
        Ready = true;
    }

    ~FImpl() { Solver->RemoveCloth(Cloth.Get()); }
};

FCuffSimulation::FCuffSimulation(const FTrial& Trial) : Impl(MakeUnique<FImpl>(Trial)), Size(Trial.RestCm) {}
FCuffSimulation::~FCuffSimulation() = default;
bool FCuffSimulation::IsReady() const { return Impl->Ready; }

TConstArrayView<FVector3f> FCuffSimulation::Positions() const
{
    const auto X = Impl->Cloth->GetParticlePositions(Impl->Solver.Get());
    Impl->Snapshot.SetNumUninitialized(X.Num());
    for (int32 I = 0; I < X.Num(); ++I) Impl->Snapshot[I] = FVector3f(X[I]);
    return Impl->Snapshot;
}

void FCuffSimulation::Step(float RequestedCm)
{
    if (RequestedCm != Size)
    {
        Size = RequestedCm;
        Impl->Mesh.Resize(Size);
        Impl->Cloth->ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
    }
    Impl->Solver->Update(Dt);
}

float FCuffSimulation::PerimeterCm() const
{
    const auto X = Positions();
    const int32 Base = SkinCount + BandRows / 2 * Sides;
    float Length = 0;
    for (int32 I = 0; I < Sides; ++I)
        Length += FVector3f::Distance(X[Base + I], X[Base + (I + 1) % Sides]);
    return Length;
}

bool RunCloth(const FTrial& Trial)
{
    FCuffSimulation Sim(Trial);
    if (!Sim.IsReady()) return false;
    for (int32 Step = 0; Step <= Steps; ++Step)
    {
        if (Step) Sim.Step(Trial.RestCm);
        const auto X = Sim.Positions();
        if (!Trial.Record(Step, [&](int32 I) { return X[I]; })) return false;
    }
    return true;
}
}
