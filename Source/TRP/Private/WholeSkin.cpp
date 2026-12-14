#include "ClothMesh.h"
#include "BodyStiffness.h"
#include "FitDisplay.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
// The editor trials and the interactive fitting room use the same time step,
// morph targets, contact settings and weight maps.
struct FWholeState
{
    FMesh Mesh;
    TArray<FVector3f> Start, Tight, Fold;
    TArray<float> Blend;
    TArray<FMatrix44f> MotionMatrices;
    int32 Bones=0, N=0, Last=0;
    Chaos::FClothingSimulationConfig Config;
    TUniquePtr<Chaos::FClothingSimulationCloth> Cloth;
    TUniquePtr<Chaos::FClothingSimulationSolver> Solver;
    ~FWholeState() { if (Solver) Solver->RemoveCloth(Cloth.Get()); }
    bool Init(const FString& Dir,bool Contact,bool Motion,TConstArrayView<uint8> Levels);
    bool Step(int32 Index,TArray<FVector3f>& Positions);
};

bool FWholeState::Init(const FString& Dir,bool Contact,bool Motion,TConstArrayView<uint8> Levels)
{
    constexpr int32 Cols=64, Belt=Cols*BandRows;
    const bool Sleeve=Motion && FParse::Param(FCommandLine::Get(),TEXT("TRPFullSleeve"));
    const int32 ArmRows=Sleeve ? 41 : BandRows;
    const int32 ArmEnd=Belt+ArmRows*Sides;
    const int32 Fabric=Motion ? ArmEnd+BandCount : Belt;
    TArray<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes,*(Dir/TEXT("whole.bin")))) return false;
    FMemoryReader R(Bytes);
    int32 Faces=0;
    R << N << Faces;
    if (N<1 || Faces<1 || R.TotalSize()!=8+16LL*N+12LL*(Faces+Belt)) return false;
    if (!Levels.IsEmpty())
    {
        if (Levels.Num()!=N) return false;
        Mesh.RegionalDrive.Init(0.f,N+Fabric);
        // Chaos truncates weight * 15 when indexing the stiffness table.
        for (int32 I=0; I<N; ++I) Mesh.RegionalDrive[I]=FMath::Min(1.f,(Levels[I]+.25f)/15.f);
    }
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
    TArray<uint8> Rig;
    int32 Influences=0, Samples=0;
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
        if (Sleeve && FParse::Param(FCommandLine::Get(),TEXT("TRPAdaptive")))
        {
            TArray<uint8> BytesFold;
            if (!FFileHelper::LoadFileToArray(BytesFold,*(Dir/TEXT("fold.bin"))) ||
                BytesFold.Num()!=4*Samples+12*ArmRows*Sides) return false;
            Blend.SetNumUninitialized(Samples);
            FMemory::Memcpy(Blend.GetData(),BytesFold.GetData(),4*Samples);
            for (float A:Blend) if (!(A>=0 && A<=1)) return false;
            Fold.SetNumZeroed(Fabric);
            FMemory::Memcpy(Fold.GetData()+Belt,BytesFold.GetData()+4*Samples,12*ArmRows*Sides);
            for (const auto& V:Fold) if (V.ContainsNaN()) return false;
        }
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
    Settings->AnimDriveStiffness={0.f,Levels.IsEmpty() ? .74f : .925f};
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
    Config.Initialize(Settings,Shared,true);
    Cloth=MakeUnique<Chaos::FClothingSimulationCloth>(&Config,&Mesh,TArray<Chaos::FClothingSimulationCollider*>(),0);
    Solver=MakeUnique<Chaos::FClothingSimulationSolver>(&Config,false);
    Solver->SetGravity(Chaos::TVec3<float>(0.f));
    Solver->AddCloth(Cloth.Get());
    Solver->Update(0.f);
    const int32 Id=Cloth->GetParticleRangeId(Solver.Get());
    if (Id==INDEX_NONE) return false;
    auto X=Solver->GetParticleXsView(Id);
    auto P=Solver->GetParticlePandInvMsView(Id);
    if (X.Num()!=N+Fabric) return false;
    for (int32 I=0; I<Fabric; ++I) P[N+I].P=X[N+I]=Start[I];
    Last=Motion ? Samples-1 : 180;
    return true;
}

bool FWholeState::Step(int32 Index,TArray<FVector3f>& Positions)
{
    const int32 Release=Last-90;
    if (Index<0 || Index>Last) return false;
    if (Index>0)
    {
        if (Bones) FMemory::Memcpy(Mesh.Matrices.GetData(),MotionMatrices.GetData()+Index*Bones,Bones*sizeof(FMatrix44f));
        if (Index<=60 || (Index>Release && Index<=Release+60) ||
            (!Blend.IsEmpty() && Blend[Index]!=Blend[Index-1]))
        {
            const float T=Index<=60 ? Index/60.f : FMath::Min(1.f,(Release+60-Index)/60.f);
            for (int32 I=0; I<Start.Num(); ++I) Mesh.Deltas[I]=T*(Tight[I]-Start[I]);
            if (!Blend.IsEmpty() && Blend[Index]>0)
                for (int32 I=0; I<Fold.Num(); ++I) Mesh.Deltas[I]+=T*Blend[Index]*Fold[I];
            Cloth->ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
        }
        Solver->Update(Dt);
    }
    const auto X=Cloth->GetParticlePositions(Solver.Get());
    if (X.Num()!=N+Start.Num()) return false;
    Positions.Reset(X.Num());
    for (const auto& V:X)
    {
        const FVector3f Q(V);
        if (Q.ContainsNaN() || Q.SizeSquared()>40000.f) return false;
        Positions.Add(Q);
    }
    return true;
}

static bool WholeTrial(const FString& Dir,bool Contact,bool Motion,TConstArrayView<uint8> Levels)
{
    FWholeState Sim;
    if (!Sim.Init(Dir,Contact,Motion,Levels)) return false;
    TArray<uint8> Frames;
    TArray<FVector3f> X;
    Frames.Reserve(12*(Sim.N+Sim.Start.Num())*(Motion ? Sim.Last+1 : 37));
    const double Begin=FPlatformTime::Seconds();
    for (int32 Step=0; Step<=Sim.Last; ++Step)
    {
        if (!Sim.Step(Step,X)) return false;
        if (Motion || Step%5==0) Frames.Append(reinterpret_cast<const uint8*>(X.GetData()),12*X.Num());
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE contact=%d time=%.3f"),int(Contact),FPlatformTime::Seconds()-Begin);
    return FFileHelper::SaveArrayToFile(Frames,*(Dir/(Contact?TEXT("belt.raw"):TEXT("control.raw"))));
}

bool RunWholeSkin(const FString& Dir)
{
    const bool Motion=FParse::Param(FCommandLine::Get(),TEXT("TRPMotion"));
    TArray<uint8> Levels;
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPRegionalDrive")))
    {
        FBodyStiffness Map;
        if (!Map.Load(Dir)) return false;
        if (FParse::Param(FCommandLine::Get(),TEXT("TRPUniform"))) Map.Levels.Init(Map.Uniform,Map.Keys.Num());
        if (FParse::Param(FCommandLine::Get(),TEXT("TRPCustom")) && !Map.Read(Dir/TEXT("stiffness.txt"))) return false;
        Levels=Map.Bake();
        if (!Map.Save(Dir/TEXT("applied.txt")) || !FFileHelper::SaveArrayToFile(Levels,*(Dir/TEXT("levels.bin")))) return false;
    }
    return WholeTrial(Dir,false,Motion,Levels) && WholeTrial(Dir,true,Motion,Levels);
}

FBodyTuning::FBodyTuning()=default;
FBodyTuning::~FBodyTuning()=default;

bool FBodyTuning::Load(const FString& Path)
{
    Dir=Path;
    TArray<uint8> Data;
    if (!Map.Load(Dir) || !FFileHelper::LoadFileToArray(Data,*(Dir/TEXT("display.bin"))) ||
        Data.Num()<48+FFitDisplay::Originals) return false;
    FMemoryReader R(Data);
    R << Center << Axis[0] << Axis[1] << Axis[2];
    if (Center.ContainsNaN()) return false;
    for (const auto& A:Axis) if (A.ContainsNaN() || !A.IsNormalized()) return false;
    Keep.SetNumUninitialized(FFitDisplay::Originals);
    R.Serialize(Keep.GetData(),Keep.Num());
    int32 Detached=0;
    for (uint8 K:Keep)
    {
        if (K>1) return false;
        if (!K) ++Detached;
    }
    const int32 Samples=Detached*(FFitDisplay::Last+1);
    if (R.TotalSize()!=R.Tell()+12LL*Samples) return false;
    Other.SetNumUninitialized(Samples);
    R.Serialize(Other.GetData(),Samples*12);
    for (const FVector3f& V:Other) if (V.ContainsNaN()) return false;
    if (FPaths::FileExists(Dir/TEXT("stiffness.txt"))) Store(false);
    return !R.IsError() && Restart() && State->N==Keep.Num()-Detached;
}

bool FBodyTuning::Restart()
{
    Applied=Map.Bake();
    if (Baseline) Applied.Init(Map.Uniform,Applied.Num());
    State=MakeUnique<FWholeState>();
    FString RigDir=Dir;
    FParse::Value(FCommandLine::Get(),TEXT("TRPRig="),RigDir);
    if (!State->Init(RigDir,true,true,Applied)) return false;
    Dirty=false;
    Frame=0;
    Surface.Reset();
    UE_LOG(LogTemp,Display,TEXT("TRP_STIFFNESS restart uniform=%d zone=%s level=%d"),int(Baseline),*Map.Keys[Zone],Applied.IsEmpty()?0:(Baseline?Map.Uniform:Map.Levels[Zone]));
    return true;
}

bool FBodyTuning::Advance(float Seconds,bool Play,TArray<FVector3f>& Output)
{
    if (Dirty && (Delay-=Seconds)>0) return true;
    if ((Dirty || Target<Frame || (Play && Frame==State->Last)) && !Restart()) return false;
    if (Play) Target=FMath::Min(Frame+1,State->Last);
    if (Frame==Target && !Output.IsEmpty() && !Surface.IsEmpty()) return true;

    TArray<FVector3f> X;
    // Seek forward in short batches, keeping input responsive.
    const double Deadline=FPlatformTime::Seconds()+.055;
    do
    {
        if (Frame<Target) ++Frame;
        if (!State->Step(Frame,X)) return false;
    } while (Frame<Target && FPlatformTime::Seconds()<Deadline);
    const int32 N=State->N;
    const int32 Detached=Keep.Num()-N;
    auto Rotate=[&](FVector3f V){ return V.X*Axis[0]+V.Y*Axis[1]+V.Z*Axis[2]; };
    Output.Reset(Keep.Num()+State->Start.Num());
    const bool Rebuild=Surface.IsEmpty();
    int32 I=0, J=Frame*Detached;
    for (uint8 K:Keep)
    {
        if (Rebuild) Surface.Add(K && State->Mesh.Limits[I]>0 ? Applied[I] : 0);
        if (K)
        {
            Output.Add(Rotate(X[I]-State->Mesh.Points[I]));
            ++I;
        }
        else Output.Add(Other[J++]);
    }
    for (; I<X.Num(); ++I) Output.Add(Center+Rotate(X[I]));
    return true;
}
}
