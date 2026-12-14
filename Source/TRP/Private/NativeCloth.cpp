#include "CuffSimulation.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothingSimulationMesh.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"

namespace TRPNative
{
// Two disconnected surfaces in one cloth. A single static bone supplies the
// animation target for the arm, with no animation drive on the band.
struct FMesh final : Chaos::FClothingSimulationMesh
{
    TArray<FVector3f> Points, Normals;
    TArray<uint32> Indices;
    TArray<FVector3f> Deltas, NormalDeltas;
    TArray<int32> MorphIndices;
    TArray<FString> Names{TEXT("CuffSize")};

    void Resize(float Cm)
    {
        const float Radius = Cm / (2 * Sides * FMath::Sin(UE_PI / Sides));
        for (int32 I = 0; I < BandCount; ++I)
            Deltas[I] = Point(I, BandRows, Radius) + FVector3f(0, 0, 6) - Points[SkinCount + I];
    }
    int32 FindMorphTargetByName(int32, const FString& Name) const override { return Names.IndexOfByKey(Name); }
    TConstArrayView<FString> GetAllMorphTargetNames(int32) const override { return Names; }
    TConstArrayView<int32> GetMorphTargetIndices(int32, int32) const override { return MorphIndices; }
    TConstArrayView<FVector3f> GetMorphTargetPositionDeltas(int32, int32) const override { return Deltas; }
    TConstArrayView<FVector3f> GetMorphTargetTangentZDeltas(int32, int32) const override { return NormalDeltas; }
    TArray<float> Limits, Drive;
    TArray<FClothVertBoneData> Bones;
    TArray<int32> Map{0};
    TArray<FTransform> Transforms{FTransform::Identity};
    TArray<FMatrix44f> Matrices{FMatrix44f::Identity};

    explicit FMesh(const FTrial& Trial) : FClothingSimulationMesh(TEXT("TRP Cuff"))
    {
        AddSheet(Trial, SkinRows, true);
        AddSheet(Trial, BandRows, false);
        Deltas.SetNumZeroed(BandCount);
        NormalDeltas.SetNumZeroed(BandCount);
        for (int32 I = 0; I < BandCount; ++I) MorphIndices.Add(SkinCount + I);
    }
    void AddSheet(const FTrial& Trial, int32 Rows, bool bArm)
    {
        const int32 Offset = Points.Num();
        for (int32 I = 0; I < Rows * Sides; ++I)
        {
            // Keep the two relaxed surfaces apart for the reference collision filter.
            Points.Add(bArm ? Trial.ArmPoint(I) : Point(I, Rows, Trial.Radius()) + FVector3f(0, 0, 6));
            Normals.Add(Point(I % Sides, 1, 1));
            const bool Fixed = bArm && (I / Sides == 0 || I / Sides == Rows - 1);
            Limits.Add(Fixed ? 0.f : 10.f);
            Drive.Add(bArm ? 1.f : 0.f);
            auto& Bone = Bones.AddDefaulted_GetRef();
            Bone.NumInfluences = 1;
            Bone.BoneIndices[0] = 0;
            Bone.BoneWeights[0] = 1;
            if (I / Sides < Rows - 1)
            {
                const uint32 A = Offset + I;
                const uint32 B = (I % Sides == Sides - 1) ? A + 1 - Sides : A + 1;
                Indices.Append({A, B, B + Sides, A, B + Sides, A + Sides});
            }
        }
    }
    int32 GetNumLODs() const override { return 1; }
    int32 GetLODIndex() const override { return 0; }
    int32 GetOwnerLODIndex(int32 LODIndex) const override { return 0; }
    bool IsValidLODIndex(int32 LODIndex) const override { return LODIndex == 0; }
    int32 GetNumPoints(int32 LODIndex) const override { return Points.Num(); }
    int32 GetNumPatternPoints(int32 LODIndex) const override { return 0; }
    TConstArrayView<FVector3f> GetPositions(int32 LODIndex) const override { return Points; }
    TConstArrayView<FVector2f> GetPatternPositions(int32 LODIndex) const override { return {}; }
    TConstArrayView<FVector3f> GetNormals(int32 LODIndex) const override { return Normals; }
    TConstArrayView<uint32> GetIndices(int32 LODIndex) const override { return Indices; }
    TConstArrayView<uint32> GetPatternIndices(int32 LODIndex) const override { return {}; }
    TConstArrayView<uint32> GetPatternToWeldedIndices(int32 LODIndex) const override { return {}; }
    TArray<FName> GetWeightMapNames(int32 LODIndex) const override { return {TEXT("MaxDistance"), TEXT("AnimDriveStiffness"), TEXT("EdgeStiffness"), TEXT("AreaStiffness")}; }
    TMap<FString, int32> GetWeightMapIndices(int32 LODIndex) const override { return {{TEXT("MaxDistance"), 0}, {TEXT("AnimDriveStiffness"), 1}, {TEXT("EdgeStiffness"), 2}, {TEXT("AreaStiffness"), 3}}; }
    TArray<TConstArrayView<float>> GetWeightMaps(int32 LODIndex) const override { return {Limits, Drive, Drive, Drive}; }
    TMap<FString, const TSet<int32>*> GetVertexSets(int32 LODIndex) const override { return {}; }
    TMap<FString, const TSet<int32>*> GetFaceSets(int32 LODIndex) const override { return {}; }
    TMap<FString, TConstArrayView<int32>> GetFaceIntMaps(int32 LODIndex) const override { return {}; }
    TArray<TConstArrayView<TTuple<int32, int32, float>>> GetTethers(int32 LODIndex, bool bUseGeodesicTethers) const override { return {}; }
    int32 GetReferenceBoneIndex() const override { return 0; }
    FTransform GetReferenceBoneTransform() const override { return FTransform::Identity; }
    const TArray<FTransform>& GetBoneTransforms() const override { return Transforms; }
    const FTransform& GetComponentToWorldTransform() const override { return FTransform::Identity; }
    const TArray<FMatrix44f>& GetRefToLocalMatrices() const override { return Matrices; }
    TConstArrayView<int32> GetBoneMap() const override { return Map; }
    TConstArrayView<FClothVertBoneData> GetBoneData(int32 LODIndex) const override { return Bones; }
    TConstArrayView<FMeshToMeshVertData> GetTransitionUpSkinData(int32 LODIndex) const override { return {}; }
    TConstArrayView<FMeshToMeshVertData> GetTransitionDownSkinData(int32 LODIndex) const override { return {}; }
};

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
