#pragma once
#include "CoreMinimal.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothingSimulationMesh.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "Chaos/CollectionPropertyFacade.h"

namespace TRPGarment
{
template<class Lod> struct TMesh : Chaos::FClothingSimulationMesh
{
    Lod L;
    TArray<FTransform> Transforms;
    TArray<FMatrix44f> Matrices;
    TArray<int32> Map;
    TArray<float> Limits;
    TMesh() : FClothingSimulationMesh(TEXT("TRP Garment")) {}
    int32 GetNumLODs() const override { return 1; }
    int32 GetLODIndex() const override { return 0; }
    int32 GetOwnerLODIndex(int32 I) const override { return I; }
    bool IsValidLODIndex(int32 I) const override { return I==0; }
    int32 GetNumPoints(int32) const override { return L.Positions.Num(); }
    int32 GetNumPatternPoints(int32) const override { return L.PatternPositions.Num(); }
    TConstArrayView<FVector3f> GetPositions(int32) const override { return L.Positions; }
    TConstArrayView<FVector2f> GetPatternPositions(int32) const override { return L.PatternPositions; }
    TConstArrayView<FVector3f> GetNormals(int32) const override { return L.Normals; }
    TConstArrayView<uint32> GetIndices(int32) const override { return L.Indices; }
    TConstArrayView<uint32> GetPatternIndices(int32) const override { return L.PatternIndices; }
    TConstArrayView<uint32> GetPatternToWeldedIndices(int32) const override { return L.PatternToWeldedIndices; }
    TArray<FName> GetWeightMapNames(int32) const override { return {TEXT("MaxDistance")}; }
    TMap<FString,int32> GetWeightMapIndices(int32) const override { return {{TEXT("MaxDistance"),0}}; }
    TArray<TConstArrayView<float>> GetWeightMaps(int32) const override { return {Limits}; }
    TMap<FString,const TSet<int32>*> GetVertexSets(int32) const override { return {}; }
    TMap<FString,const TSet<int32>*> GetFaceSets(int32) const override { return {}; }
    TMap<FString,TConstArrayView<int32>> GetFaceIntMaps(int32) const override { return {}; }
    TArray<TConstArrayView<TTuple<int32,int32,float>>> GetTethers(int32,bool) const override { return {}; }
    int32 GetReferenceBoneIndex() const override { return 0; }
    FTransform GetReferenceBoneTransform() const override { return FTransform::Identity; }
    const TArray<FTransform>& GetBoneTransforms() const override { return Transforms; }
    const FTransform& GetComponentToWorldTransform() const override { return FTransform::Identity; }
    const TArray<FMatrix44f>& GetRefToLocalMatrices() const override { return Matrices; }
    TConstArrayView<int32> GetBoneMap() const override { return Map; }
    TConstArrayView<FClothVertBoneData> GetBoneData(int32) const override { return L.BoneData; }
    TConstArrayView<FMeshToMeshVertData> GetTransitionUpSkinData(int32) const override { return {}; }
    TConstArrayView<FMeshToMeshVertData> GetTransitionDownSkinData(int32) const override { return {}; }
};

// The collider is an independent, disconnected set of kinematic triangles.
// Its local pattern coordinates are only placeholders for trimmed constraints.
template<class FMesh,class FInput>
void AttachBody(FMesh& M,const FInput& In)
{
    const int32 N=In.Cloth.Num(), B=In.Parents.Num();
    M.Transforms.Init(FTransform::Identity,B+1);
    M.Matrices.Init(FMatrix44f::Identity,B+1);
    for (int32 I=0; I<=B; ++I) M.Map.Add(I);
    M.L.Positions.Append(In.Body);
    for (int32 I=0; I<In.Body.Num(); ++I)
    {
        M.L.Normals.Add(FVector3f::ZeroVector);
        M.Limits.Add(0);
        FClothVertBoneData& Bone=M.L.BoneData.AddDefaulted_GetRef();
        Bone.NumInfluences=1;
        Bone.BoneIndices[0]=B;
        Bone.BoneWeights[0]=1;
    }
    for (int32 I=0; I<In.BodyFaces.Num(); I+=3)
    {
        const FVector3f P=In.Body[In.BodyFaces[I]];
        const FVector3f U=In.Body[In.BodyFaces[I+1]]-P;
        const FVector3f V=In.Body[In.BodyFaces[I+2]]-P;
        const FVector3f Normal=FVector3f::CrossProduct(V,U).GetSafeNormal();
        for (int32 K=0; K<3; ++K)
        {
            const int32 J=N+In.BodyFaces[I+K];
            M.L.Normals[J]+=Normal;
            M.L.Indices.Add(J);
            M.L.PatternToWeldedIndices.Add(J);
            M.L.PatternIndices.Add(M.L.PatternPositions.Num());
            const FVector3f D=M.L.Positions[J]-P;
            M.L.PatternPositions.Emplace(D|U.GetSafeNormal(), D|FVector3f::CrossProduct(U.GetSafeNormal(),Normal));
        }
    }
    for (int32 I=N; I<M.L.Normals.Num(); ++I) M.L.Normals[I].Normalize();
}

struct FMaterial
{
    float Density=.17f, Bend=.25f, Damping=.1f, Thickness=.2f, Friction=.3f;
    float Warp=100, Weft=100, Bias=40, SpringDamping=.1f;
};
template<class FMesh>
void Setup(Chaos::FClothingSimulationConfig& Config,FMesh& Mesh,const FString& Mode,float StiffnessScale=1.f,float DensityScale=1.f,const FMaterial& M={})
{
    auto* C=NewObject<UChaosClothConfig>();
    C->Density=M.Density*DensityScale;
    C->MinPerParticleMass=.000001f;
    C->EdgeStiffnessWeighted={0,0};
    C->AreaStiffnessWeighted={0,0};
    C->AnimDriveStiffness={0,0};
    C->bUseBendingElements=true;
    C->BendingStiffnessWeighted={M.Bend,M.Bend};
    C->BucklingStiffnessWeighted={M.Bend,M.Bend};
    C->DampingCoefficient=M.Damping;
    const float Tension=Mode==TEXT("tether")?.9f:0.f;
    C->TetherStiffness={Tension,Tension};
    C->TetherScale={1,1};
    C->bUseSelfCollisions=true;
    C->SelfCollisionThickness=Mode==TEXT("thick")?.35f:M.Thickness;
    C->SelfCollisionFriction=M.Friction;
    C->GravityScale=1;
    auto* Shared=NewObject<UChaosClothSharedSimConfig>();
    Shared->IterationCount=Mode==TEXT("iterations")?8:4;
    Shared->MaxIterationCount=Shared->IterationCount;
    Shared->SubdivisionCount=Mode==TEXT("eight")?8:(Mode==TEXT("one") || Mode==TEXT("initial"))?1:(Mode==TEXT("substeps")?4:2);
    Config.Initialize(C,Shared,false);
    auto Collection=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
    Chaos::Softs::FCollectionPropertyMutableFacade Props(Collection);
    Props.AddValue(FName(TEXT("SelfCollideAgainstAllKinematicVertices")),true);
    Props.AddValue(FName(TEXT("SelfCollisionKinematicColliderThickness")),Mode==TEXT("initial")?0.f:M.Thickness);
    Props.AddValue(FName(TEXT("SelfCollisionKinematicColliderFriction")),M.Friction);
    Props.AddValue(FName(TEXT("XPBDAnisoSpringUse3dRestLengths")),Mode==TEXT("rest3d"));
    Props.AddValue(FName(TEXT("XPBDAnisoSpringStiffnessWarp")),(Mode==TEXT("warp")?400.f:M.Warp)*StiffnessScale);
    Props.AddValue(FName(TEXT("XPBDAnisoSpringStiffnessWeft")),M.Weft*StiffnessScale);
    Props.AddValue(FName(TEXT("XPBDAnisoSpringStiffnessBias")),M.Bias*StiffnessScale);
    Props.AddValue(FName(TEXT("XPBDAnisoSpringDamping")),M.SpringDamping);
    Props.AddValue(FName(TEXT("XPBDAnisoSpringWarpScale")),1.f);
    Props.AddValue(FName(TEXT("XPBDAnisoSpringWeftScale")),1.f);
    Config.Initialize({Collection},true);
    if (Mode==TEXT("distance"))
        for (float& Limit:Mesh.Limits) if (Limit>0) Limit=2.f;
}

}
