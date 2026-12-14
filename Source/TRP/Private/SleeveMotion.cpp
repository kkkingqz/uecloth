#include "SleeveMotion.h"
#include "ClothMesh.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
namespace Sleeve
{
struct FArm
{
    FMesh Mesh;
    FVector3f Gravity;
    TArray<FVector3f> Start;
    int32 Skin = 0, Inner = 0;

    // Opposite reference offsets keep the two garments out of the proximity filter.
    FVector3f Shift(int32 I) const { return FVector3f(0, I < Inner ? -32 : 32, 0); }

    bool Load(const FString& File, bool Separate)
    {
        TArray<uint8> Data;
        if (!FFileHelper::LoadFileToArray(Data, *File)) return false;
        FMemoryReader Reader(Data);
        int32 Columns = 0, Rows = 0, Fabric = 0;
        Reader << Columns << Rows << Fabric << Gravity;
        // Only the skin may be decimated. Keep identical garment topology.
        constexpr int32 GarmentColumns=24;
        if ((Columns != 24 && Columns != 12) || Rows != 29 || (Fabric != 21 && Fabric != 42) ||
            Data.Num() != 24 + 32 * (Columns*Rows + GarmentColumns*Fabric)) return false;
        Skin = Columns * Rows;
        Inner = Skin + 21 * GarmentColumns;
        const int32 Count = Skin + Fabric * GarmentColumns;
        Mesh.Map = {0, 1, 2, 3};
        Mesh.Transforms.Init(FTransform::Identity, 4);
        Mesh.Matrices.Init(FMatrix44f::Identity, 4);
        for (int32 I = 0; I < Count; ++I)
        {
            const bool Arm = I < Skin;
            FVector3f Rest, Placed;
            float W, Limit;
            Reader << Rest << Placed << W << Limit;
            if (Reader.IsError() || Rest.ContainsNaN() || Placed.ContainsNaN() || !(W >= 0 && W <= 1.00001f)) return false;
            Mesh.Points.Add(Rest);
            Start.Add(Placed);
            Mesh.Limits.Add(Limit);
            Mesh.Drive.Add(Arm ? 1.f : 0.f);
            auto& Bone = Mesh.Bones.AddDefaulted_GetRef();
            Bone.NumInfluences = Arm ? 2 : 1;
            // The reference proximity filter uses animation positions. Only
            // bring the pinned ring's target to the arm in the separated test.
            Bone.BoneIndices[0] = Arm || (Separate && Limit > 0.f) ? 0 : (I < Inner ? 2 : 3);
            Bone.BoneWeights[0] = Arm ? 1-W : 1;
            Bone.BoneIndices[1] = 1;
            Bone.BoneWeights[1] = W;
            const int32 End = Arm ? Skin : (I < Inner ? Inner : Count);
            const int32 Width = Arm ? Columns : GarmentColumns;
            if (I + Width < End)
            {
                const uint32 A = I, B = (I - (Arm ? 0 : Skin)) % Width == Width-1 ? I+1-Width : I+1;
                Mesh.Indices.Append({A, B, uint32(B+Width), A, uint32(B+Width), uint32(A+Width)});
            }
        }
        if (Mesh.Indices.Num() != 6 * (Columns*(Rows-1) + GarmentColumns*(Fabric-Fabric/21))) return false;
        Mesh.Normals.Init(FVector3f::ZeroVector, Start.Num());
        for (int32 I = 0; I < Mesh.Indices.Num(); I += 3)
        {
            const uint32* V = &Mesh.Indices[I];
            const FVector3f Normal = FVector3f::CrossProduct(Mesh.Points[V[1]]-Mesh.Points[V[0]], Mesh.Points[V[2]]-Mesh.Points[V[0]]);
            for (int32 J = 0; J < 3; ++J) Mesh.Normals[V[J]] += Normal;
        }
        for (auto& N : Mesh.Normals) N.Normalize();
        return true;
    }
};

// 1 s settling, a slow flex and return, then a quicker repetition.
float Fraction(int32 Frame)
{
    auto Ramp = [Frame](int32 A, int32 B)
    {
        const float T = FMath::Clamp(float(Frame-A)/(B-A), 0.f, 1.f);
        return T*T*(3-2*T);
    };
    return Ramp(60,120)-Ramp(150,210)+Ramp(240,260)-Ramp(275,295);
}

bool Simulate(const FString& Folder, const TArray<FString>& Trial)
{
    FArm Arm;
    const bool Separate = FCString::Atoi(*Trial[12]) != 0;
    if (!Arm.Load(Folder / (Trial[1]+TEXT(".bin")), Separate)) return false;
    auto* Settings = NewObject<UChaosClothConfig>();
    const float Stretch = FCString::Atof(*Trial[2]);
    Settings->bUseBendingElements = true;
    Settings->EdgeStiffnessWeighted = {Stretch, .55f};
    Settings->AreaStiffnessWeighted = {Stretch, .55f};
    Settings->BendingStiffnessWeighted = {FCString::Atof(*Trial[3]), .8f};
    Settings->bUseSelfCollisions = FCString::Atoi(*Trial[8]) != 0;
    Settings->bUseSelfIntersections = FCString::Atoi(*Trial[13]) != 0;
    Settings->SelfCollisionThickness = FCString::Atof(*Trial[11]);
    Settings->SelfCollisionFriction = FCString::Atof(*Trial[4]);
    Settings->AnimDriveStiffness = {0.f, FCString::Atof(*Trial[9])};
    Settings->AnimDriveDamping = {0.f, 0.f};
    Settings->DampingCoefficient = .15f;
    Settings->GravityScale = 1.f;
    auto* Shared = NewObject<UChaosClothSharedSimConfig>();
    Shared->IterationCount = FCString::Atoi(*Trial[5]);
    Shared->SubdivisionCount = FCString::Atoi(*Trial[6]);
    const float Delta = FMath::DegreesToRadians(FCString::Atof(*Trial[7]));
    Chaos::FClothingSimulationConfig Config;
    Config.Initialize(Settings, Shared, true);
    Chaos::FClothingSimulationCloth Cloth(&Config, &Arm.Mesh, {}, 0);
    Chaos::FClothingSimulationSolver Solver(&Config, false);
    Solver.SetGravity(Arm.Gravity);
    Solver.AddCloth(&Cloth);
    Solver.Update(0.f);
    const int32 Id = Cloth.GetParticleRangeId(&Solver);
    if (Id == INDEX_NONE) return false;
    auto X = Solver.GetParticleXsView(Id);
    auto P = Solver.GetParticlePandInvMsView(Id);
    auto Targets = Solver.GetAnimationPositionsView(Id);
    if (X.Num() != Arm.Start.Num()) return false;
    // Bring the rest tube onto the bent arm after constraints were created.
    // Only the top ring follows the fixed yoke. The other cloth vertices have no drive.
    const float Raise = Trial.Num() == 16 ? FMath::DegreesToRadians(FCString::Atof(*Trial[14])) : 0.f;
    const FVector3f Pivot(0, 0, Trial.Num() == 16 ? -FCString::Atof(*Trial[15]) : 0.f);
    for (int32 I = Arm.Skin; I < X.Num(); ++I)
    {
        P[I].P = X[I] = Arm.Start[I];
        if (!Separate || Arm.Mesh.Limits[I] == 0.f) Targets[I] += Arm.Shift(I);
    }
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Folder / (Trial[0]+TEXT(".f32")))));
    if (!File) return false;
    const int32 Mount = FCString::Atoi(*Trial[10]);
    if (Mount)
    {
        Arm.Mesh.NormalDeltas.SetNumZeroed(X.Num()-Arm.Skin);
        Arm.Mesh.Deltas.SetNumZeroed(X.Num()-Arm.Skin);
        for (int32 I = Arm.Skin; I < X.Num(); ++I) Arm.Mesh.MorphIndices.Add(I);
    }
    const double Begin = FPlatformTime::Seconds();
    bool Success = true;
    for (int32 Frame = 0; Frame <= 355; ++Frame)
    {
        const FQuat4f Rotation(FVector3f(0,1,0), Fraction(Frame)*Delta);
        const FQuat4f Lift(FVector3f(1,0,0), Fraction(Frame)*Raise);
        const FVector3f Origin = Pivot-Lift.RotateVector(Pivot);
        Arm.Mesh.Matrices[0] = FTransform3f(Lift, Origin).ToMatrixNoScale();
        Arm.Mesh.Matrices[1] = FTransform3f(Lift*Rotation, Origin).ToMatrixNoScale();
        Arm.Mesh.Matrices[2] = FTransform3f(Lift, Origin+Lift.RotateVector(Arm.Shift(Arm.Skin))).ToMatrixNoScale();
        Arm.Mesh.Matrices[3] = FTransform3f(Lift, Origin+Lift.RotateVector(Arm.Shift(Arm.Inner))).ToMatrixNoScale();
        // Gradually relax from the fitted shape to the specified pattern.
        if (Frame && Frame <= Mount)
        {
            const float T = float(Frame) / Mount;
            for (int32 I = Arm.Skin; I < X.Num(); ++I)
                Arm.Mesh.Deltas[I-Arm.Skin] = (1-T) * (Arm.Start[I]-Arm.Shift(I)-Arm.Mesh.Points[I]);
            Cloth.ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
            Solver.SetGravity(Arm.Gravity * T);
        }
        if (Frame) Solver.Update(Dt);
        const auto Positions = Solver.GetParticleXsView(Id);
        for (const auto& V : Positions)
            if (V.ContainsNaN() || V.SizeSquared() > 10000.f) Success = false;
        if (!Success) break;
        File->Serialize((void*)Positions.GetData(), Positions.Num()*sizeof(FVector3f));
    }
    UE_LOG(LogTemp, Display, TEXT("TRP_SLEEVE_CASE %s %.3fs"), *Trial[0], FPlatformTime::Seconds()-Begin);
    Solver.RemoveCloth(&Cloth);
    return File->Close() && Success;
}
}

bool RunSleeveMotion(const FString& Folder)
{
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines, *(Folder / TEXT("trials.csv"))) || Lines.Num() < 2) return false;
    for (int32 I = 1; I < Lines.Num(); ++I)
    {
        TArray<FString> Trial;
        Lines[I].ParseIntoArray(Trial, TEXT(","));
        if ((Trial.Num() != 14 && Trial.Num() != 16) || Trial[0] != FPaths::GetCleanFilename(Trial[0]) ||
            Trial[1] != FPaths::GetCleanFilename(Trial[1]) ||
            !Sleeve::Simulate(Folder, Trial)) return false;
    }
    return true;
}
}
