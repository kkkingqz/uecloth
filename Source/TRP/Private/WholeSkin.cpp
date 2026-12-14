#include "ClothMesh.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
// Both tests use the waist frame. Motion adds two bands and Anny's skeleton.
static bool WholeTrial(const FString& Dir, bool Contact, bool Motion)
{
    constexpr int32 Cols=64, Belt=Cols*BandRows;
    const bool Sleeve=Motion && FParse::Param(FCommandLine::Get(),TEXT("TRPFullSleeve"));
    const int32 ArmRows=Sleeve ? 41 : BandRows;
    const int32 ArmEnd=Belt+ArmRows*Sides;
    const int32 Fabric=Motion ? ArmEnd+BandCount : Belt;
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
    TArray<FVector3f> Start, Tight;
    TArray<uint8> Rig;
    TArray<FMatrix44f> MotionMatrices;
    int32 Bones=0, Influences=0, Samples=0;
    if (Motion)
    {
        if (!FFileHelper::LoadFileToArray(Rig,*(Dir/TEXT("rig.bin")))) return false;
        FMemoryReader Data(Rig);
        Data << Bones << Influences << Samples;
        if (Bones!=104 || Influences!=9 || Samples!=721 ||
            Data.TotalSize()!=12+8LL*N*Influences+24LL*Fabric+64LL*Bones*Samples) return false;
        Mesh.Transforms.Init(FTransform::Identity,Bones);
        Mesh.Matrices.Init(FMatrix44f::Identity,Bones);
        Mesh.Map.Reset();
        for (int32 I=0; I<Bones; ++I) Mesh.Map.Add(I);
        for (auto& B:Mesh.Bones)
        {
            B.NumInfluences=0;
            for (int32 J=0; J<Influences; ++J)
            {
                float Bone,W;
                Data << Bone << W;
                if (!(Bone>=0 && Bone<Bones && W>=0 && W<=1.00001f)) return false;
                if (W==0) continue;
                B.BoneIndices[B.NumInfluences]=int32(Bone);
                B.BoneWeights[B.NumInfluences++]=W;
            }
            if (!B.NumInfluences) return false;
        }
        Start.SetNumUninitialized(Fabric);
        Tight.SetNumUninitialized(Fabric);
        for (int32 I=0; I<Fabric; ++I) Data << Start[I] << Tight[I];
        MotionMatrices.SetNumUninitialized(Samples*Bones);
        Data.Serialize(MotionMatrices.GetData(),MotionMatrices.Num()*sizeof(FMatrix44f));
        if (Data.IsError()) return false;
    }
    else
    {
        const float Radius=64.5f/(2*Cols*FMath::Sin(UE_PI/Cols));
        for (int32 I=0; I<Belt; ++I)
        {
            FVector3f V;
            R << V.X << V.Y << V.Z;
            Start.Add(V);
            Tight.Add(Point(I,BandRows,Radius,Cols));
        }
    }
    for (int32 I=0; I<Fabric; ++I)
    {
        const uint32 Width=I<Belt ? Cols : Cols/2;
        const uint32 Rows=I>=Belt && I<ArmEnd ? ArmRows : BandRows;
        const uint32 Local=I<Belt ? I : (I<ArmEnd ? I-Belt : I-ArmEnd);
        // Separate reference garments from the rest skin for Chaos' proximity filter.
        Vertex(Start[I]+FVector3f(0,Motion ? 155 : 80,0),Motion ? 300.f : 100.f,0.f);
        Mesh.MorphIndices.Add(N+I);
        if (Local<(Rows-1)*Width)
        {
            const uint32 A=N+I, B=Local%Width==Width-1 ? A+1-Width : A+1;
            Mesh.Indices.Append({A,B,B+Width,A,B+Width,A+Width});
        }
    }
    const int32 GarmentTriangles=Motion ? 2*((Cols+Sides)*(BandRows-1)+Sides*(ArmRows-1)) : 2*Cols*(BandRows-1);
    if (Mesh.Indices.Num()!=3*(Faces+GarmentTriangles)) return false;
    Mesh.NormalDeltas.SetNumZeroed(Fabric);
    Mesh.Deltas.SetNumZeroed(Fabric);
    Mesh.Normals.Init(FVector3f::ZeroVector,N+Fabric);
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
    if (Sleeve)
    {
        float Thickness=.15f;
        int32 Substeps=2;
        FParse::Value(FCommandLine::Get(),TEXT("TRPThickness="),Thickness);
        FParse::Value(FCommandLine::Get(),TEXT("TRPSubsteps="),Substeps);
        if (!(Thickness>0 && Thickness<=.4f) || Substeps<1 || Substeps>8) return false;
        Settings->SelfCollisionThickness=Thickness;
        Shared->SubdivisionCount=Substeps;
        UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE sleeve=%d rows thickness=%.3f substeps=%d"),ArmRows,Thickness,Substeps);
    }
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
    if (X.Num()!=N+Fabric) return false;
    for (int32 I=0; I<Fabric; ++I) P[N+I].P=X[N+I]=Start[I];
    TArray<uint8> Frames;
    const int32 Last=Motion ? Samples-1 : 180;
    const int32 Release=Last-90;
    Frames.Reserve(12*(N+Fabric)*(Motion ? Samples : 37));
    const double Begin=FPlatformTime::Seconds();
    for (int32 Step=0; Step<=Last; ++Step)
    {
        if (Step>0)
        {
            if (Motion) FMemory::Memcpy(Mesh.Matrices.GetData(),MotionMatrices.GetData()+Step*Bones,Bones*sizeof(FMatrix44f));
            if (Step<=60 || (Step>Release && Step<=Release+60))
            {
                const float T=Step<=60 ? Step/60.f : (Release+60-Step)/60.f;
                for (int32 I=0; I<Fabric; ++I) Mesh.Deltas[I]=T*(Tight[I]-Start[I]);
                Cloth.ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
            }
            Solver.Update(Dt);
        }
        if (Motion || Step%5==0)
        {
            const auto Positions=Cloth.GetParticlePositions(&Solver);
            for (const auto& V:Positions)
            {
                const FVector3f Q(V);
                if (Q.ContainsNaN() || Q.SizeSquared()>40000.f) return false;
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
    const bool Motion=FParse::Param(FCommandLine::Get(),TEXT("TRPMotion"));
    return WholeTrial(Dir,false,Motion) && WholeTrial(Dir,true,Motion);
}
}
