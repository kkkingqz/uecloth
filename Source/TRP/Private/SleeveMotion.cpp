#include "SleeveMotion.h"
#include "SleeveTissue.h"
#include "RigidContact.h"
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
float Fraction(float Frame)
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
    const bool Rigid=FParse::Param(FCommandLine::Get(),TEXT("TRPRigidBody"));
    if (Rigid) RigidContact::Prepare(Arm.Mesh,Arm.Skin);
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
    if (Rigid) RigidContact::Enable(Config,Settings->SelfCollisionFriction);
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
    const bool Timed=Trial.Num()==19;
    const int32 Hz=Timed ? FCString::Atoi(*Trial[16]) : 60;
    const int32 Hitch=Timed ? FCString::Atoi(*Trial[17]) : 0;
    if (Timed && ((Hz!=30 && Hz!=60 && Hz!=120) || (Hitch!=0 && Hitch!=50 && Hitch!=100))) return false;
    if (Timed && FCString::Atoi(*Trial[18])==0) Arm.Gravity=FVector3f::ZeroVector;
    const bool FixedClock=Timed && FParse::Param(FCommandLine::Get(),TEXT("TRPFixedClock"));
    if (FixedClock && Shared->SubdivisionCount!=4) return false;
    FSleeveTissue Tissue;
    const bool DisplayOnly=FParse::Param(FCommandLine::Get(),TEXT("TRPSleeveDisplay"));
    if (DisplayOnly && !FParse::Param(FCommandLine::Get(),TEXT("TRPSleeveTissue"))) return false;
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPSleeveTissue")) &&
        (!Rigid || !FixedClock || FCString::Atoi(*Trial[10])<=0 || !Tissue.Load(Folder,Trial[0],Arm.Mesh))) return false;
    TUniquePtr<FArchive> Replay;
    if (DisplayOnly)
    {
        Replay.Reset(IFileManager::Get().CreateFileReader(*(Folder/(Trial[1]+TEXT("-T0.f32")))));
        if (!Replay || Replay->TotalSize()!=601LL*12*X.Num() || !Tissue.Mode) return false;
    }
    FString Timing=TEXT("tick,dt_ticks,substeps,iterations,angle,display_tick\n");
    const float Raise = Trial.Num() >= 16 ? FMath::DegreesToRadians(FCString::Atof(*Trial[14])) : 0.f;
    const FVector3f Pivot(0, 0, Trial.Num() >= 16 ? -FCString::Atof(*Trial[15]) : 0.f);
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
    // Integer 1/120 s clock. A hitch replaces several updates, without
    // changing the pose curve or the elapsed physical time.
    int32 Advance=0,DisplayTick=0;
    for (int32 Tick=0; Tick<=(Timed?1200:710); )
    {
        // A 120 Hz integer clock represents all test intervals exactly.
        // Consume a 60 Hz physics tick whenever accumulated time permits.
        if (FixedClock)
            while (DisplayTick<Tick)
                DisplayTick+=(Hitch && DisplayTick==492) ? Hitch*120/1000 : 120/Hz;
        else DisplayTick=Tick;
        const float Frame=Tick*.5f;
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
        if (Replay)
        {
            Replay->Serialize(X.GetData(),12*X.Num());
            if (Replay->IsError()) return false;
        }
        else if (Tick) Solver.Update(Advance/120.f);
        if (!Replay && Rigid && Tick==Advance && Tick && !RigidContact::Check(Solver,Id,2*(Arm.Skin-Arm.Skin/29)))
        {
            Success=false;
            break;
        }
        if (Timed) Timing.Appendf(TEXT("%d,%d,%d,%d,%.6f,%d\n"),Tick,Advance,
            Tick&&!Replay?Solver.GetNumUsedSubsteps():0,Tick&&!Replay?Solver.GetNumUsedIterations():0,Fraction(Frame)*Delta,DisplayTick);
        Advance=FixedClock ? 2 : (Hitch && Tick==492) ? Hitch*120/1000 : 120/Hz;
        Tick+=Advance;
        const auto Positions = Solver.GetParticleXsView(Id);
        for (const auto& V : Positions)
            if (V.ContainsNaN() || V.SizeSquared() > 10000.f) Success = false;
        if (!Success) break;
        if (DisplayOnly && Tissue.Mode && Tick>Advance)
        {
            // S2: derive the visible shape from this step without modifying
            // the rigid collider. Retain the same local skinning weights.
            Tissue.Respond(Arm.Mesh,Positions,false);
            TArray<FVector3f> Display;
            Display.Append(Positions.GetData(),Positions.Num());
            for (int32 I=0;I<Arm.Skin;++I)
            {
                const auto Dir=Tissue.Region[I].Direction;
                const float W=Arm.Mesh.Bones[I].BoneWeights[1];
                const auto Local=Dir*(1-W)+Rotation.RotateVector(Dir)*W;
                Display[I]+=Lift.RotateVector(Local)*Tissue.Displacement(I);
            }
            File->Serialize(Display.GetData(),Display.Num()*sizeof(FVector3f));
        }
        else
        {
            File->Serialize((void*)Positions.GetData(),Positions.Num()*sizeof(FVector3f));
            if (Tissue.Mode && Tick>Advance) Tissue.Respond(Arm.Mesh,Positions,true);
        }
    }
    UE_LOG(LogTemp, Display, TEXT("TRP_SLEEVE_CASE %s %.3fs"), *Trial[0], FPlatformTime::Seconds()-Begin);
    Solver.RemoveCloth(&Cloth);
    if (Timed && !FFileHelper::SaveStringToFile(Timing,*(Folder/(Trial[0]+TEXT(".csv"))),
        FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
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
        if ((Trial.Num() != 14 && Trial.Num() != 16 && Trial.Num() != 19) || Trial[0] != FPaths::GetCleanFilename(Trial[0]) ||
            Trial[1] != FPaths::GetCleanFilename(Trial[1]) ||
            !Sleeve::Simulate(Folder, Trial)) return false;
    }
    return true;
}
}
