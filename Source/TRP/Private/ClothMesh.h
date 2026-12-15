#pragma once
#include "NativeCuff.h"
#include "ChaosCloth/ChaosClothingSimulationMesh.h"

namespace TRPNative
{
// Common Chaos adapter for a skin surface and a garment in one cloth.
struct FMesh final : Chaos::FClothingSimulationMesh
{
    TArray<FVector3f> Points, Normals;
    TArray<uint32> Indices;
    TArray<FVector3f> Deltas, NormalDeltas;
    TArray<int32> MorphIndices;
    TArray<FString> Names{TEXT("CuffSize")};

    int32 Cols = Sides;
    float OffsetZ = 6;
    // Keep the 1 cm rings off integer cell boundaries in Chaos' float spatial hash.
    // Translate both layers equally and undo the translation when recording positions.
    FVector3f SolverOffset = FVector3f::ZeroVector;
    void Resize(float Cm)
    {
        const float Radius = Cm / (2 * Cols * FMath::Sin(UE_PI / Cols));
        for (int32 I = 0; I < (BandRows*Cols); ++I)
            Deltas[I] = Point(I, BandRows, Radius, Cols) + FVector3f(0, 0, OffsetZ) + SolverOffset - Points[(SkinRows*Cols) + I];
    }
    int32 FindMorphTargetByName(int32, const FString& Name) const override { return Names.IndexOfByKey(Name); }
    TConstArrayView<FString> GetAllMorphTargetNames(int32) const override { return Names; }
    TConstArrayView<int32> GetMorphTargetIndices(int32, int32) const override { return MorphIndices; }
    TConstArrayView<FVector3f> GetMorphTargetPositionDeltas(int32, int32) const override { return Deltas; }
    TConstArrayView<FVector3f> GetMorphTargetTangentZDeltas(int32, int32) const override { return NormalDeltas; }
    TArray<float> Limits, Drive, RegionalDrive;
    TArray<float> StopDistance, StopRadius, MassWeights, PanelGravity;
    TArray<int32> LayerOrder;
    TSharedPtr<FManagedArrayCollection> SpringData;
    TSharedPtr<const FManagedArrayCollection> GetManagedArrayCollection(int32) const override { return SpringData; }
    TArray<FClothVertBoneData> Bones;
    TArray<int32> Map{0};
    TArray<FTransform> Transforms{FTransform::Identity};
    TArray<FMatrix44f> Matrices{FMatrix44f::Identity};

    FMesh() : FClothingSimulationMesh(TEXT("TRP Sleeve")) {}
    explicit FMesh(const FTrial& Trial) : FClothingSimulationMesh(TEXT("TRP Cuff"))
    {
        Cols = Trial.Columns();
        if (Trial.Region)
        {
            OffsetZ = 18;
            SolverOffset = FVector3f(.23f,.41f,.37f);
        }
        AddSheet(Trial, SkinRows, true);
        AddSheet(Trial, BandRows, false);
        Deltas.SetNumZeroed((BandRows*Cols));
        NormalDeltas.SetNumZeroed((BandRows*Cols));
        for (int32 I = 0; I < (BandRows*Cols); ++I) MorphIndices.Add((SkinRows*Cols) + I);
    }
    void AddSheet(const FTrial& Trial, int32 Rows, bool bArm)
    {
        const int32 Offset = Points.Num();
        for (int32 I = 0; I < Rows * Cols; ++I)
        {
            // Keep the two relaxed surfaces apart for the reference collision filter.
            Points.Add(bArm ? Trial.ArmPoint(I) : Point(I, Rows, Trial.Radius(), Cols) + FVector3f(0, 0, OffsetZ));
            Points.Last() += SolverOffset;
            Normals.Add(Point(I % Cols, 1, 1, Cols));
            const bool Fixed = bArm && (I / Cols == 0 || I / Cols == Rows - 1);
            Limits.Add(Fixed ? 0.f : (Trial.Region && !bArm ? 40.f : 10.f));
            Drive.Add(bArm ? 1.f : 0.f);
            auto& Bone = Bones.AddDefaulted_GetRef();
            Bone.NumInfluences = 1;
            Bone.BoneIndices[0] = 0;
            Bone.BoneWeights[0] = 1;
            if (I / Cols < Rows - 1)
            {
                const uint32 A = Offset + I;
                const uint32 B = (I % Cols == Cols - 1) ? A + 1 - Cols : A + 1;
                Indices.Append({A, B, B + uint32(Cols), A, B + uint32(Cols), A + uint32(Cols)});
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
    TArray<FName> GetWeightMapNames(int32 LODIndex) const override
    {
        TArray<FName> Maps={TEXT("MaxDistance"), TEXT("AnimDriveStiffness"), TEXT("EdgeStiffness"), TEXT("AreaStiffness"), TEXT("BendingStiffness"), TEXT("AnimDriveDamping"), TEXT("BackstopDistance"), TEXT("BackstopRadius"), TEXT("MassValue")};
        if (!PanelGravity.IsEmpty()) Maps.Add(TEXT("TRPPanelGravity"));
        return Maps;
    }
    TMap<FString, int32> GetWeightMapIndices(int32 LODIndex) const override
    {
        TMap<FString, int32> Maps={{TEXT("MaxDistance"), 0}, {TEXT("AnimDriveStiffness"), 1}, {TEXT("EdgeStiffness"), 2}, {TEXT("AreaStiffness"), 3}, {TEXT("BendingStiffness"), 4}, {TEXT("AnimDriveDamping"), 5}, {TEXT("BackstopDistance"), 6}, {TEXT("BackstopRadius"), 7}, {TEXT("MassValue"), 8}};
        if (!PanelGravity.IsEmpty()) Maps.Add(TEXT("TRPPanelGravity"),9);
        return Maps;
    }
    TArray<TConstArrayView<float>> GetWeightMaps(int32 LODIndex) const override
    {
        TArray<TConstArrayView<float>> Maps={Limits, RegionalDrive.IsEmpty() ? Drive : RegionalDrive, Drive, Drive, Drive, Drive, StopDistance, StopRadius, MassWeights.IsEmpty() ? Drive : MassWeights};
        if (!PanelGravity.IsEmpty()) Maps.Add(PanelGravity);
        return Maps;
    }
    TMap<FString, const TSet<int32>*> GetVertexSets(int32 LODIndex) const override { return {}; }
    TSet<int32> DisabledFaces;
    TMap<FString, const TSet<int32>*> GetFaceSets(int32 LODIndex) const override
    {
        if (DisabledFaces.IsEmpty()) return {};
        return {{TEXT("SelfCollisionDisabledFaces"), &DisabledFaces}};
    }
    TMap<FString, TConstArrayView<int32>> GetFaceIntMaps(int32 LODIndex) const override
    {
        if (LayerOrder.IsEmpty()) return {};
        return {{TEXT("SelfCollisionLayers"), LayerOrder}};
    }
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

}
