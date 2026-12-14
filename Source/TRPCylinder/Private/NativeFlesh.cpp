#include "NativeCuff.h"
#include "UObject/Package.h"
#include "ChaosFlesh/FleshCollection.h"
#include "Chaos/Deformable/ChaosDeformableSolver.h"

namespace TRPNative
{
// Split each annular cell along the same body diagonal. The two layers
// share their triangle diagonals with the cloth test at the contact surface.
// Keep axial rings off exact integer boundaries of the collision grid.
static const FVector3f Origin(0.23f, 0.37f, 0.41f);

static TSharedRef<FFleshCollection> Shell(const FTrial& Trial, int32 Rows, float Inner, float Outer, bool bArm)
{
    TArray<FVector> Points;
    TArray<FIntVector4> Tets;
    const int32 Count = Rows * Sides;
    for (float R : {Inner, Outer})
        for (int32 I = 0; I < Count; ++I)
        {
            // Form the relaxed cuff away from the arm. Sphere repulsion
            // excludes pairs that already overlap in the reference pose.
            const FVector3f X = bArm ? Trial.ArmPoint(I) * FVector3f(R / Outer, R / Outer, 1)
                                    : Point(I, Rows, R) + FVector3f(0, 0, 16);
            Points.Emplace(X + Origin);
        }
    for (int32 A = 0; A < Count - Sides; ++A)
    {
        const int32 B = A % Sides == Sides - 1 ? A + 1 - Sides : A + 1;
        const int32 C = A + Sides;
        const int32 D = B + Sides;
        const int32 E = A + Count;
        const int32 F = B + Count;
        const int32 G = C + Count;
        const int32 H = D + Count;
        Tets.Append({{A,B,D,H}, {A,D,C,H}, {A,C,G,H}, {A,G,E,H}, {A,E,F,H}, {A,F,B,H}});
    }
    auto Mesh = MakeShareable(FFleshCollection::NewFleshCollection(Points, Tets, false));
    TSharedRef<FFleshCollection> Collection = Mesh;
    auto& K = Collection->AddAttribute<float>("Stiffness", FGeometryCollection::VerticesGroup);
    auto& Nu = Collection->AddAttribute<float>("Incompressibility", FGeometryCollection::VerticesGroup);
    for (int32 I = 0; I < Count * 2; ++I)
    {
        Collection->Mass[I] = bArm ? (I < Count ? 0.f : 1.f) : 0.2f;
        K[I] = bArm ? 15000.f : 900000.f;
        Nu[I] = bArm ? 0.42f : 0.30f;
    }
    return Collection;
}

bool RunFlesh(const FTrial& Trial)
{
    using namespace Chaos::Softs;
    FDeformableSolverProperties Props;
    Props.bEnableGravity = Props.bUseFloor = false;
    Props.bUseGaussSeidelConstraints = true;
    Props.bEnableCorotatedConstraints = false;
    Props.bUseSOR = false;
    Props.bDoSpringCollision = Trial.Contact && Trial.Name == TEXT("flesh");
    Props.bCollideWithFullMesh = true;
    Props.bAllowSliding = false;
    Props.bDoSphereRepulsion = Trial.Contact && Trial.Name == TEXT("spheres");
    Props.SphereRepulsionRadius = 0.12f;
    Props.SphereRepulsionStiffness = 100000.f;
    Props.NumSolverSubSteps = 4;
    Props.SpringCollisionSearchRadius = 0.2f;
    Props.SpringCollisionStiffness = 100000.f;
    FDeformableSolver Solver(Props);
    FDeformableSolver::FGameThreadAccess Game(&Solver, FGameThreadAccessor());
    FDeformableSolver::FPhysicsThreadAccess Physics(&Solver, FPhysicsThreadAccessor());
    FDeformableDataMap Inputs;
    UClass* ComponentClass = LoadClass<UObject>(nullptr, TEXT("/Script/ChaosFleshEngine.FleshComponent"));
    if (!ComponentClass) return false;
    const auto Add = [&](TSharedRef<FFleshCollection> Mesh)
    {
        UObject* Owner = NewObject<UObject>(GetTransientPackage(), ComponentClass);
        auto* Proxy = new FFleshThreadingProxy(Owner, FTransform::Identity, FTransform::Identity,
            ChaosDeformableSimSpace::World, Mesh, *Mesh);
        Game.AddProxy(Proxy);
        Inputs.Add(Owner, MakeShared<FFleshThreadingProxy::FFleshInputBuffer>(FManagedArrayCollection(),
            FTransform::Identity, FTransform::Identity, INDEX_NONE, false, 1.f, 0.6f, 1.f, 1.f, 1.f, Owner));
        return Proxy;
    };
    const auto* Arm = Add(Shell(Trial, SkinRows, 3.f, ArmRadius, true));
    constexpr float Thickness = 0.25f;
    const auto* Band = Add(Shell(Trial, BandRows, Trial.Radius(), Trial.Radius() + Thickness, false));
    Game.PushInputPackage(0, FDeformableDataMap(Inputs));
    Physics.Simulate(0.f);
    auto& Particles = Physics.GetEvolution()->Particles();
    if (Particles.Size() != 2 * (SkinCount + BandCount)) return false;
    const int32 SkinStart = Arm->GetSolverParticleRange().Start + SkinCount;
    const int32 BandStart = Band->GetSolverParticleRange().Start;
    for (int32 I = 0; I < 2 * BandCount; ++I)
    {
        const FVector3f Inner = Trial.BandPoint(I % BandCount);
        const FVector3f X = Inner + Origin + Inner.GetSafeNormal2D() * ((I / BandCount) * Thickness);
        Particles.SetX(BandStart + I, X);
        Particles.P(BandStart + I) = X;
    }
    for (int32 Step = 0; Step <= Steps; ++Step)
    {
        if (Step)
        {
            Game.PushInputPackage(Step, FDeformableDataMap(Inputs));
            Physics.Simulate(Dt);
            while (Game.PullOutputPackage()) {}
        }
        if (!Trial.Record(Step, [&](int32 I) {
            return FVector3f(Particles.X(I < SkinCount ? SkinStart + I : BandStart + I - SkinCount)) - Origin;
        })) return false;
    }
    return true;
}
}
