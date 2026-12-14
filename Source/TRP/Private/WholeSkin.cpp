#include "ClothMesh.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
// Static feasibility probe. Same waist-local frame as the 64-column patch.
static bool WholeTrial(const FString& Dir, bool Contact)
{
    constexpr int32 Cols=64, Belt=Cols*BandRows;
    TArray<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes,*(Dir/TEXT("whole.bin")))) return false;
    FMemoryReader R(Bytes);
    int32 N=0, Faces=0;
    R << N << Faces;
    if (N<1 || Faces<1 || R.TotalSize()!=8+16LL*N+12LL*(Faces+Belt)) return false;
    FMesh Mesh;
    auto Vertex=[&](FVector3f V,float Limit,float Weight)
    {
        Mesh.Points.Add(V);
        Mesh.Limits.Add(Limit);
        Mesh.Drive.Add(Weight);
        auto& B=Mesh.Bones.AddDefaulted_GetRef();
        B.NumInfluences=1; B.BoneIndices[0]=0; B.BoneWeights[0]=1;
    };
    for (int32 I=0; I<N; ++I)
    {
        FVector3f V;
        float Mobile;
        R << V.X << V.Y << V.Z << Mobile;
        Vertex(V,Mobile*3.f,1.f);
    }
    for (int32 I=0; I<3*Faces; ++I)
    {
        int32 Id;
        R << Id;
        if (Id<0 || Id>=N) return false;
        Mesh.Indices.Add(Id);
    }
    TArray<FVector3f> Start;
    const FVector3f Offset(0,80,0);
    for (int32 I=0; I<Belt; ++I)
    {
        FVector3f V;
        R << V.X << V.Y << V.Z;
        Start.Add(V);
        Vertex(V+Offset,100.f,0.f);
        Mesh.MorphIndices.Add(N+I);
        if (I<Belt-Cols)
        {
            const uint32 A=N+I, B=I%Cols==Cols-1 ? A+1-Cols : A+1;
            Mesh.Indices.Append({A,B,B+Cols,A,B+Cols,A+Cols});
        }
    }
    Mesh.NormalDeltas.SetNumZeroed(Belt);
    Mesh.Deltas.SetNumZeroed(Belt);
    Mesh.Normals.Init(FVector3f::ZeroVector,N+Belt);
    for (int32 I=0; I<Mesh.Indices.Num(); I+=3)
    {
        const auto* T=Mesh.Indices.GetData()+I;
        const auto Normal=(Mesh.Points[T[1]]-Mesh.Points[T[0]])^(Mesh.Points[T[2]]-Mesh.Points[T[0]]);
        for (int32 J=0; J<3; ++J) Mesh.Normals[T[J]]+=Normal;
    }
    for (auto& V:Mesh.Normals) V.Normalize();
    auto* Settings=NewObject<UChaosClothConfig>();
    Settings->bUseSelfCollisions=Contact;
    Settings->SelfCollisionThickness=.15f;
    Settings->SelfCollisionFriction=.5f;
    Settings->AnimDriveStiffness={0.f,.74f};
    Settings->AnimDriveDamping={0.f,0.f};
    Settings->bUseBendingElements=true;
    Settings->BendingStiffnessWeighted={.8f,.8f};
    Settings->EdgeStiffnessWeighted={1.f,.55f};
    Settings->AreaStiffnessWeighted={1.f,.55f};
    Settings->DampingCoefficient=.5f;
    Settings->GravityScale=0;
    auto* Shared=NewObject<UChaosClothSharedSimConfig>();
    Shared->IterationCount=5;
    Shared->SubdivisionCount=2;
    Chaos::FClothingSimulationConfig Config;
    Config.Initialize(Settings,Shared,true);
    Chaos::FClothingSimulationCloth Cloth(&Config,&Mesh,{},0);
    Chaos::FClothingSimulationSolver Solver(&Config,false);
    Solver.SetGravity(Chaos::TVec3<float>(0.f));
    Solver.AddCloth(&Cloth);
    Solver.Update(0.f);
    const int32 Id=Cloth.GetParticleRangeId(&Solver);
    if (Id==INDEX_NONE) return false;
    auto X=Solver.GetParticleXsView(Id);
    auto P=Solver.GetParticlePandInvMsView(Id);
    if (X.Num()!=N+Belt) return false;
    for (int32 I=0; I<Belt; ++I) P[N+I].P=X[N+I]=Start[I];
    const float Radius=64.5f/(2*Cols*FMath::Sin(UE_PI/Cols));
    TArray<uint8> Frames;
    const double Begin=FPlatformTime::Seconds();
    for (int32 Step=0; Step<=180; ++Step)
    {
        if (Step>0)
        {
            if (Step<=60 || (Step>90 && Step<=150))
            {
                const float T=Step<=60 ? Step/60.f : (150-Step)/60.f;
                for (int32 I=0; I<Belt; ++I)
                    Mesh.Deltas[I]=T*(Point(I,BandRows,Radius,Cols)-Start[I]);
                Cloth.ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
            }
            Solver.Update(Dt);
        }
        if (Step%5==0)
        {
            const auto Positions=Cloth.GetParticlePositions(&Solver);
            for (const auto& V:Positions)
            {
                const FVector3f Q(V);
                if (Q.ContainsNaN()) return false;
                Frames.Append(reinterpret_cast<const uint8*>(&Q),12);
            }
        }
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE contact=%d time=%.3f"),int(Contact),FPlatformTime::Seconds()-Begin);
    Solver.RemoveCloth(&Cloth);
    return FFileHelper::SaveArrayToFile(Frames,*(Dir/(Contact?TEXT("belt.raw"):TEXT("control.raw"))));
}

bool RunWholeSkin(const FString& Dir)
{
    return WholeTrial(Dir,false) && WholeTrial(Dir,true);
}
}
