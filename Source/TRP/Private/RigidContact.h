#pragma once
#include "ClothMesh.h"
#include "Chaos/CollectionPropertyFacade.h"
#include "Chaos/PBDCollisionSpringConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"

namespace TRPNative::RigidContact
{
// Only the explicitly requested R1 tests use the kinematic triangle path.
// Mesh order in TRP has outward cross products. Chaos negates this normal.
inline void Prepare(FMesh& Mesh,int32 N)
{
    for (int32 I=0; I<N; ++I) Mesh.Limits[I]=0;
    for (int32 I=0; I<Mesh.Indices.Num() && Mesh.Indices[I]<uint32(N); I+=3)
        Swap(Mesh.Indices[I+1],Mesh.Indices[I+2]);
}

inline void Enable(Chaos::FClothingSimulationConfig& Config,float Friction)
{
    auto Properties=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
    Chaos::Softs::FCollectionPropertyMutableFacade P(Properties);
    P.AddValue(FName(TEXT("SelfCollideAgainstAllKinematicVertices")),true);
    P.AddValue(FName(TEXT("SelfCollisionKinematicColliderFriction")),Friction);
    // Astra: retain immediate topological neighbors, allow tighter folds to collide.
    const FName NeighborKey(TEXT("SelfCollisionDisableNeighborDistance"));
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPAstraAdjacent")))
        P.AddValue(NeighborKey,1);
    Config.Initialize({Properties},true);
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPAstraInspect")))
    {
        int32 Index=INDEX_NONE;
        const int32 Rings=Config.GetProperties(0).GetValue<int32>(NeighborKey,5,&Index);
        UE_LOG(LogTemp,Display,TEXT("TRP_ASTRA_NEIGHBORS rings=%d explicit=%d"),Rings,int(Index!=INDEX_NONE));
    }
}

inline bool Check(Chaos::FClothingSimulationSolver& Solver,int32 Id,int32 Expected)
{
    const auto* C=Solver.GetClothConstraints(Id).GetSelfCollisionConstraints().Get();
    const auto* Tri=C?C->GetKinematicColliderTriangleMesh():nullptr;
    const int32 Faces=Tri?Tri->GetNumElements():0;
    UE_LOG(LogTemp,Display,TEXT("TRP_KINEMATIC faces=%d expected=%d candidates=%d"),
        Faces,Expected,C?C->GetKinematicCollidingParticles().Num():0);
    return Faces==Expected;
}
}
