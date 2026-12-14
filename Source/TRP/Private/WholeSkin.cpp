#include "ClothMesh.h"
#include "SkinLiner.h"
#include "ForearmResponse.h"
#include "ShirtMesh.h"
#include "ShirtLimits.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "Chaos/PBDSpringConstraints.h"
#include "Chaos/PBDCollisionSpringConstraints.h"
#include "Chaos/PBDAxialSpringConstraints.h"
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
    FSkinLiner Liner;
    bool MeshHasContact=false,UseCore=false,Gravity=false,Bands=false;
    float UpperScale=1,LowerScale=1;
    FForearmResponse Arm;
    TUniquePtr<FWholeState> Unloaded;
    FForearmResponse* RecordFree=nullptr;
    TArray<FVector3f> SubstepSamples;
    const FMatrix44f& ForearmPose(int32 I) const { return MotionMatrices[I*Bones+FForearmResponse::ForearmBone]; }
    TArray<FVector3f> Start, Tight, Fold;
    TArray<float> Blend;
    TArray<FMatrix44f> MotionMatrices, ToWorld;
    int32 Bones=0, N=0, Last=0;
    bool Shirt=false;
    FShirtLimits Limits;
    int32 StepsPerFrame=1, Iterations=5;
    float Edge=.78f, Bend=.8f, Carry=0, Friction=.5f;
    struct FSleeveWeight { int32 Particle,Upper,Lower; float Mix,Strength; };
    TArray<FSleeveWeight> Sleeves;
    bool LoadSleeves(const FString& Dir);
    void TransferMotion(int32 Index);
    bool RampBend=false, Couple=false;
    Chaos::FClothingSimulationConfig Config;
    TUniquePtr<Chaos::FClothingSimulationCloth> Cloth;
    TUniquePtr<Chaos::FClothingSimulationSolver> Solver;
    ~FWholeState() { if (Solver) Solver->RemoveCloth(Cloth.Get()); }
    bool Init(const FString& Dir,bool Contact,bool Motion,TConstArrayView<uint8> Levels,const FString& SizeFile=FString());
    bool Step(int32 Index,TArray<FVector3f>& Positions);
};

bool FWholeState::LoadSleeves(const FString& Dir)
{
    TArray<uint8> Data;
    if (!FFileHelper::LoadFileToArray(Data,*(Dir/TEXT("sleeves.bin"))) ||
        Data.IsEmpty() || Data.Num()%20 || Data.Num()/20>Start.Num()) return false;
    FMemoryReader Input(Data);
    Sleeves.SetNumUninitialized(Data.Num()/20);
    int32 Previous=-1;
    for (auto& W:Sleeves)
    {
        Input << W.Particle << W.Upper << W.Lower << W.Mix << W.Strength;
        if (W.Particle<=Previous || W.Particle>=Start.Num() ||
            uint32(W.Upper)>=uint32(Bones) || uint32(W.Lower)>=uint32(Bones) ||
            !(W.Mix>=0 && W.Mix<=1 && W.Strength>=0 && W.Strength<=1)) return false;
        Previous=W.Particle;
    }
    return !Input.IsError();
}

void FWholeState::TransferMotion(int32 Index)
{
    // Relax velocity towards the local motion of the arm. No positional
    // targets or pins. The same frame impulse is split across substeps.
    const int32 Id=Cloth->GetParticleRangeId(Solver.Get());
    auto V=Solver->GetParticleVsView(Id);
    const auto* Next=MotionMatrices.GetData()+Index*Bones;
    const float Alpha=1.f-FMath::Pow(1.f-Carry,1.f/StepsPerFrame);
    for (const auto& W:Sleeves)
    {
        const auto& Q=Start[W.Particle];
        auto Velocity=[&](int32 Bone)
        {
            return FVector3f(Next[Bone].TransformPosition(Q)-Next[Bone-Bones].TransformPosition(Q))/Dt;
        };
        const FVector3f Target=FMath::Lerp(UpperScale*Velocity(W.Upper),LowerScale*Velocity(W.Lower),W.Mix);
        auto& Speed=V[N+W.Particle];
        Speed+=(Target-FVector3f(Speed))*(Alpha*W.Strength);
    }
}

bool FWholeState::Init(const FString& Dir,bool Contact,bool Motion,TConstArrayView<uint8> Levels,const FString& SizeFile)
{
    constexpr int32 Cols=64, Belt=Cols*BandRows;
    const bool Sleeve=Motion && FParse::Param(FCommandLine::Get(),TEXT("TRPFullSleeve"));
    Shirt=Motion && !Bands && FParse::Param(FCommandLine::Get(),TEXT("TRPShirt"));
    FShirtMesh Pattern;
    if (SizeFile.IsEmpty() && !Bands)
    {
        UseCore=FParse::Param(FCommandLine::Get(),TEXT("TRPCore"));
        Gravity=FParse::Param(FCommandLine::Get(),TEXT("TRPGravity"));
        FParse::Value(FCommandLine::Get(),TEXT("TRPUpperScale="),UpperScale);
        FParse::Value(FCommandLine::Get(),TEXT("TRPLowerScale="),LowerScale);
        FParse::Value(FCommandLine::Get(),TEXT("TRPReturn="),Liner.Return);
        Liner.Visual=FParse::Param(FCommandLine::Get(),TEXT("TRPVisual"));
        if (UseCore)
        {
            FBodyStiffness Map;
            if (!Map.Load(Dir)) return false;
            Liner.Thickness=Map.BakeThickness();
            Liner.Slide=Arm.Slide;
        }
    }
    if (!(Liner.Return>=0 && Liner.Return<=1 && Liner.Slide>=0 && Liner.Slide<=3)) return false;
    if (Shirt && (Sleeve || !Pattern.Load(Dir))) return false;
    const int32 ArmRows=Sleeve ? 41 : BandRows;
    const int32 ArmEnd=Belt+ArmRows*Sides;
    const int32 Fabric=Shirt ? Pattern.Count : Motion ? ArmEnd+BandCount : Belt;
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
    if (UseCore && (Liner.Thickness.Num()!=N || !Liner.Init(Mesh.Indices,Mesh.Limits))) return false;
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
        int32 Reference=INDEX_NONE;
        if (Shirt && FParse::Value(FCommandLine::Get(),TEXT("TRPShirtReference="),Reference))
        {
            if (Reference<0 || Reference>=Bones) return false;
            // Remove the shared torso motion before LBS. This reduces inertial
            // lag without attaching any shirt particles to the skeleton.
            ToWorld.Reserve(Samples);
            for (int32 I=0; I<Samples; ++I)
            {
                FMatrix44f* Frame=MotionMatrices.GetData()+I*Bones;
                const FMatrix44f& Ref=ToWorld.Add_GetRef(Frame[Reference]);
                if (!FMath::IsNearlyEqual(Ref.Determinant(),1.f,.0001f)) return false;
                const FMatrix44f Local=Ref.InverseFast();
                for (int32 J=0; J<Bones; ++J) Frame[J]=Frame[J]*Local;
            }
            UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_REFERENCE bone=%d"),Reference);
        }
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
    TArray<FVector3f> Former;
    if (Shirt)
    {
        TArray<uint8> Raw;
        if (!FFileHelper::LoadFileToArray(Raw,*(Dir/TEXT("former.bin"))) || Raw.Num()!=12*Fabric) return false;
        if (!SizeFile.IsEmpty())
        {
            TArray<uint8> Size;
            if (!FFileHelper::LoadFileToArray(Size,*SizeFile) || Size.Num()!=Fabric*8) return false;
            FMemoryReader Flat(Size);
            for (auto& V:Tight) Flat << V.X << V.Y;
            if (Flat.IsError()) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_SIZE %s"),*FPaths::GetCleanFilename(SizeFile));
        }
        const FString FitFile=SizeFile.IsEmpty()?Dir/TEXT("fit.bin"):
            Dir/(TEXT("fit-")+FPaths::GetCleanFilename(SizeFile));
        if (!Limits.Load(FitFile,Start,Tight,Pattern.Triangles)) return false;
        Former.SetNumUninitialized(Fabric);
        FMemory::Memcpy(Former.GetData(),Raw.GetData(),Raw.Num());
        for (const auto& V:Former) if (V.ContainsNaN() || V.Size()>150) return false;
    }
    for (int32 I=0; I<Fabric; ++I)
    {
        const uint32 Width=I<Belt ? Cols : Cols/2;
        const uint32 Rows=I>=Belt && I<ArmEnd ? ArmRows : BandRows;
        const uint32 Local=I<Belt ? I : (I<ArmEnd ? I-Belt : I-ArmEnd);
        // Separate reference garments from the rest skin for Chaos' proximity filter.
        Vertex((Shirt ? Former[I] : Start[I])+FVector3f(0,Motion ? 155 : 80,0),Motion ? 300.f : 100.f,0.f);
        Mesh.MorphIndices.Add(N+I);
        if (!Shirt && Local<(Rows-1)*Width)
        {
            const uint32 A=N+I, B=Local%Width==Width-1 ? A+1-Width : A+1;
            Mesh.Indices.Append({A,B,B+Width,A,B+Width,A+Width});
        }
    }
    for (int32 Id:Pattern.Triangles) Mesh.Indices.Add(N+Id);
    const int32 GarmentTriangles=Shirt ? Pattern.Materials.Num() : Motion ? 2*((Cols+Sides)*(BandRows-1)+Sides*(ArmRows-1)) : 2*Cols*(BandRows-1);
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
    MeshHasContact=Contact;
    Settings->bUseSelfCollisions=Contact;
    Settings->SelfCollisionThickness=.15f;
    Settings->SelfCollisionFriction=.5f;
    Settings->AnimDriveStiffness={0.f,Levels.IsEmpty() ? .74f : .925f};
    Settings->AnimDriveDamping={0.f,0.f};
    Settings->bUseBendingElements=true;
    if (Shirt)
    {
        if (SizeFile.IsEmpty())
        {
            FParse::Value(FCommandLine::Get(),TEXT("TRPShirtCarry="),Carry);
            FParse::Value(FCommandLine::Get(),TEXT("TRPShirtFriction="),Friction);
        }
        Settings->SelfCollisionFriction=Friction;
        if (!(Carry>=0 && Carry<=1 && Settings->SelfCollisionFriction>=0 && Settings->SelfCollisionFriction<=1) ||
            (Carry>0 && !LoadSleeves(Dir))) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_SLEEVE_MOTION carry=%.3f friction=%.3f vertices=%d"),
            Carry,Settings->SelfCollisionFriction,Sleeves.Num());
        float SkinDamping=0.f;
        FParse::Value(FCommandLine::Get(),TEXT("TRPShirtSkinDamping="),SkinDamping);
        Settings->AnimDriveDamping={0.f,SkinDamping};
        FParse::Value(FCommandLine::Get(),TEXT("TRPShirtSmooth="),Limits.Smooth);
        if (!(SkinDamping>=0 && SkinDamping<=1 && Limits.Smooth>=0 && Limits.Smooth<=1)) return false;
        if (Limits.Smooth>0)
        {
            Limits.Degree.Init(0,N);
            for (int32 I=0; I<3*Faces; ++I)
            {
                const int32 A=Mesh.Indices[I], B=Mesh.Indices[I%3==2?I-2:I+1];
                Limits.Neighbors.Emplace(A,B);
                ++Limits.Degree[A];
            }
        }
        Couple=Contact && FParse::Param(FCommandLine::Get(),TEXT("TRPShirtCouple"));
        FParse::Value(FCommandLine::Get(),TEXT("TRPGapFraction="),Limits.Margin);
        if (!(Limits.Margin>=0 && Limits.Margin<=1)) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_CONTACT coupled=%d gap=%f skinDamping=%f smooth=%f"),
            int(Couple),Limits.Margin,SkinDamping,Limits.Smooth);
        RampBend=FParse::Param(FCommandLine::Get(),TEXT("TRPShirtSoftStart"));
        FParse::Value(FCommandLine::Get(),TEXT("TRPShirtBend="),Bend);
        FParse::Value(FCommandLine::Get(),TEXT("TRPShirtEdge="),Edge);
        if (!(Edge>0 && Edge<=1)) return false;
        if (!(Bend>=0 && Bend<=1)) return false;
        Settings->bUseSelfIntersections=FParse::Param(FCommandLine::Get(),TEXT("TRPUntangle"));
        UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE shirt bend=%.3f untangle=%d"),Bend,int(Settings->bUseSelfIntersections));
    }
    Settings->BendingStiffnessWeighted={Bend,.8f};
    Settings->EdgeStiffnessWeighted={Shirt ? Edge : 1.f,Shirt ? .78f : .55f};
    Settings->AreaStiffnessWeighted={Shirt ? .70f : 1.f,Shirt ? .82f : .55f};
    Settings->DampingCoefficient=.5f;
    Settings->GravityScale=Gravity?1.f:0.f;
    auto* Shared=NewObject<UChaosClothSharedSimConfig>();
    Shared->IterationCount=5;
    Shared->SubdivisionCount=2;
    if (Sleeve || Shirt || FParse::Param(FCommandLine::Get(),TEXT("TRPCuffStudy")))
    {
        float Thickness=.15f;
        int32 Substeps=2;
        FParse::Value(FCommandLine::Get(),TEXT("TRPThickness="),Thickness);
        FParse::Value(FCommandLine::Get(),TEXT("TRPSubsteps="),Substeps);
        if (!(Thickness>0 && Thickness<=.4f) || Substeps<1 || Substeps>8) return false;
        Settings->SelfCollisionThickness=Thickness;
        Shared->SubdivisionCount=Substeps;
        if ((Shirt && FParse::Param(FCommandLine::Get(),TEXT("TRPShirtSubstep"))) ||
            FParse::Param(FCommandLine::Get(),TEXT("TRPCuffStudy")))
        {
            // Expose each substep through the public solver API. Chaos scales
            // iterations with frame duration, so compensate for the shorter dt.
            StepsPerFrame=Substeps;
            Shared->SubdivisionCount=1;
            FParse::Value(FCommandLine::Get(),TEXT("TRPShirtIterations="),Iterations);
            if (Iterations<1 || Iterations>20) return false;
            Shared->IterationCount=Iterations*Substeps;
            Shared->MaxIterationCount=Iterations;
        }
        if (Shirt) { UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE shirt=%d faces=%d thickness=%.3f substeps=%d"),Fabric,GarmentTriangles,Thickness,Substeps); }
        else UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE sleeve=%d rows thickness=%.3f substeps=%d"),ArmRows,Thickness,Substeps);
    }
    Config.Initialize(Settings,Shared,true);
    Cloth=MakeUnique<Chaos::FClothingSimulationCloth>(&Config,&Mesh,TArray<Chaos::FClothingSimulationCollider*>(),0);
    Solver=MakeUnique<Chaos::FClothingSimulationSolver>(&Config,false);
    Solver->SetGravity(Chaos::TVec3<float>(0.f,0.f,Gravity?-981.f:0.f));
    Solver->AddCloth(Cloth.Get());
    Solver->Update(0.f);
    const int32 Id=Cloth->GetParticleRangeId(Solver.Get());
    if (Id==INDEX_NONE) return false;
    auto X=Solver->GetParticleXsView(Id);
    auto P=Solver->GetParticlePandInvMsView(Id);
    if (X.Num()!=N+Fabric) return false;
    for (int32 I=0; I<Fabric; ++I) P[N+I].P=X[N+I]=Start[I];
    if (Shirt)
    {
        // Matched front/back seam coordinates let both layers share one
        // planar metric. Only replace the membrane constraints. A reset of
        // the dihedrals here would crease the side seams through 180 degrees.
        TArray<Chaos::Softs::FSolverVec3> Rest;
        Rest.Reserve(N+Fabric);
        for (int32 I=0; I<N; ++I) Rest.Emplace(Mesh.Points[I]);
        for (int32 I=0; I<Fabric; ++I)
        {
            if (Tight[I].ContainsNaN() || Tight[I].Z!=0 || Tight[I].Size()>150) return false;
            Rest.Emplace(Tight[I]);
        }
        const auto& Constraints=Solver->GetClothConstraints(Id);
        const auto& Edges=Constraints.GetEdgeSpringConstraints();
        const auto& Area=Constraints.GetAreaSpringConstraints();
        if (!Edges || !Area) return false;
        Edges->ResetRestLengths(Rest);
        Area->ResetRestLengths(Rest);
        UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE planar rest lengths edges=%d axial=%d"),Edges->GetConstraints().Num(),Area->GetConstraints().Num());
    }
    if (Contact && FParse::Param(FCommandLine::Get(),TEXT("TRPCuffStudy")))
    {
        if (!Motion || Sleeve || Shirt || !Arm.Init(Mesh.Points,Mesh.Indices,Start,N)) return false;
        Unloaded=MakeUnique<FWholeState>();
        if (!Unloaded->Init(Dir,false,true,Levels)) return false;
        Unloaded->RecordFree=&Arm;
        UE_LOG(LogTemp,Display,TEXT("TRP_FOREARM sites=%d depth=%.2f slide=%.2f"),Arm.Sites.Num(),Arm.Depth,Arm.Slide);
    }
    if (UseCore) Liner.Pose(X);
    UE_LOG(LogTemp,Display,TEXT("TRP_LAYERS core=%d mobile=%d gravity=%d slide=%f return=%f visual=%d upper=%f lower=%f"),
        int(UseCore),Liner.Mobile.Num(),int(Gravity),Liner.Slide,Liner.Return,int(Liner.Visual),UpperScale,LowerScale);
    Last=Motion ? Samples-1 : 180;
    return true;
}

bool FWholeState::Step(int32 Index,TArray<FVector3f>& Positions)
{
    const int32 Release=Last-90;
    if (Index<0 || Index>Last) return false;
    SubstepSamples.Reset();
    if (Unloaded && !Unloaded->Step(Index,Arm.Free)) return false;
    if (Index>0)
    {
        if (Bones && StepsPerFrame==1) FMemory::Memcpy(Mesh.Matrices.GetData(),MotionMatrices.GetData()+Index*Bones,Bones*sizeof(FMatrix44f));
        if (!Shirt && (Index<=60 || (Index>Release && Index<=Release+60) ||
            (!Blend.IsEmpty() && Blend[Index]!=Blend[Index-1])))
        {
            const float T=Index<=60 ? Index/60.f : FMath::Min(1.f,(Release+60-Index)/60.f);
            for (int32 I=0; I<Start.Num(); ++I) Mesh.Deltas[I]=T*(Tight[I]-Start[I]);
            if (!Blend.IsEmpty() && Blend[Index]>0)
                for (int32 I=0; I<Fold.Num(); ++I) Mesh.Deltas[I]+=T*Blend[Index]*Fold[I];
            Cloth->ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
        }
        if (Shirt && Index<=60)
        {
            // Ramp the restoring force towards the original 2D cut. Expanding
            // slack edges to the material limit would add spurious wrinkles.
            const float T=Index/60.f, W=T*T*(3.f-2.f*T);
            auto& Props=Config.GetProperties();
            if (RampBend && Props.SetWeightedFloatValue(FName(TEXT("BendingElementStiffness")),{Bend*W,.8f})==INDEX_NONE) return false;
            if (Props.SetWeightedFloatValue(FName(TEXT("EdgeSpringStiffness")),{Edge*W,.78f})==INDEX_NONE ||
                Props.SetWeightedFloatValue(FName(TEXT("AreaSpringStiffness")),{.70f*W,.82f})==INDEX_NONE) return false;
        }
        if (Shirt && Index==91)
        {
            float Damping=.025f;
            FParse::Value(FCommandLine::Get(),TEXT("TRPShirtDamping="),Damping);
            if (!(Damping>=0 && Damping<=1) ||
                Config.GetProperties().SetValue(FName(TEXT("DampingCoefficient")),Damping)==INDEX_NONE) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_MOTION damping=%f edge=%f"),Damping,Edge);
        }
        const float StepDt=Dt/StepsPerFrame;
        for (int32 Step=1; Step<=StepsPerFrame; ++Step)
        {
            if (StepsPerFrame>1)
            {
                // LBS is linear in the matrix elements. Match the interpolation
                // of animated vertex positions in Chaos' internal substep loop.
                const float Alpha=float(Step)/StepsPerFrame;
                const FMatrix44f* Next=MotionMatrices.GetData()+Index*Bones;
                for (int32 J=0; J<Bones; ++J)
                    Mesh.Matrices[J]=Next[J-Bones]*(1.f-Alpha)+Next[J]*Alpha;
            }
            if (Index>90 && Carry>0) TransferMotion(Index);
            if (Gravity && !ToWorld.IsEmpty())
                Solver->SetGravity(FVector3f(ToWorld[Index].InverseFast().TransformVector(FVector3f(0,0,-981.f))));
            Solver->Update(StepDt);
            // In the unloaded gravity control the disconnected garment
            // falls out of the scene. Hold only those dummy particles at
            // their initial positions. The skin still sees full gravity.
            if (Gravity && !MeshHasContact)
            {
                const int32 Id=Cloth->GetParticleRangeId(Solver.Get());
                auto X=Solver->GetParticleXsView(Id);
                auto P=Solver->GetParticlePandInvMsView(Id);
                auto V=Solver->GetParticleVsView(Id);
                for (int32 I=0; I<Start.Num(); ++I)
                {
                    X[N+I]=P[N+I].P=Start[I];
                    V[N+I]=FVector3f::ZeroVector;
                }
            }
            if (RecordFree)
            {
                const auto Points=Solver->GetParticleXsView(Cloth->GetParticleRangeId(Solver.Get()));
                for (const auto& Site:RecordFree->Sites) SubstepSamples.Add(Points[Site.Id]);
            }
            if (UseCore || (Unloaded && (Arm.Depth>0 || Arm.Slide>0)))
            {
                const int32 Range=Cloth->GetParticleRangeId(Solver.Get());
                auto Current=Solver->GetParticleXsView(Range);
                auto Predicted=Solver->GetParticlePandInvMsView(Range);
                auto Speed=Solver->GetParticleVsView(Range);
                const int32 Begin=UseCore ? N : N+320;
                const int32 Count=UseCore ? Start.Num() : 160;
                TArray<FVector3f,TInlineAllocator<160>> Before;
                if (UseCore)
                {
                    const auto Rest=Solver->GetAnimationPositionsView(Range);
                    Before.Reserve(Liner.Mobile.Num());
                    for (int32 J:Liner.Mobile) Before.Add(Current[J]);
                    Liner.Solve(Current,Rest,Mesh.Limits);
                    int32 K=0;
                    for (int32 J:Liner.Mobile)
                    {
                        Predicted[J].P=Current[J];
                        Speed[J]+=(Current[J]-Before[K++])/StepDt;
                    }
                }
                else
                {
                    int32 Slot=(Step-1)*Arm.Sites.Num();
                    for (const auto& Site:Arm.Sites)
                    {
                        const int32 J=Site.Id;
                        Arm.Free[J]=Unloaded->SubstepSamples[Slot++];
                        if (Mesh.Limits[J]<=0) continue;
                        const FVector3f DX=Arm.Bound(Site,Mesh.Matrices[FForearmResponse::ForearmBone],Current[J]);
                        Current[J]+=DX;
                        Predicted[J].P=Current[J];
                        Speed[J]+=DX/StepDt;
                    }
                }
                if (MeshHasContact)
                {
                    Before.Reset(Count);
                    for (int32 K=0; K<Count; ++K) Before.Add(Current[Begin+K]);
                    // The displaced skin becomes a contact boundary for the band.
                    // Move only clothing. Reuse the actual particle/triangle
                    // pairs and barycentric coordinates discovered by Chaos.
                    const auto* Contact=Solver->GetClothConstraints(Range).GetSelfCollisionConstraints().Get();
                    if (!Contact) return false;
                    const auto& Pairs=Contact->GetConstraints();
                    for (int32 Pass=0; Pass<(UseCore?1:4); ++Pass)
                    for (int32 K=0; K<Pairs.Num(); ++K)
                    {
                        const auto& Q=Pairs[K];
                        const bool Point=Q[0]>=Begin && Q[0]<Begin+Count;
                        const bool Face=Q[1]>=Begin && Q[1]<Begin+Count;
                        if (!(Point && Q[1]<N) && !(Face && Q[0]<N)) continue;
                        const FVector3f B=Contact->GetBarys()[K];
                        const FVector3f A0=Current[Q[0]], A1=Current[Q[1]], A2=Current[Q[2]], A3=Current[Q[3]];
                        FVector3f Normal=(A2-A1)^(A3-A1);
                        if (!Normal.Normalize()) continue;
                        if (Contact->GetFlipNormals()[K]) Normal=-Normal;
                        const FVector3f D=A0-(A1*B.X+A2*B.Y+A3*B.Z);
                        if ((D|Normal)>0 && D.SizeSquared()>.0001f) Normal=D.GetSafeNormal();
                        const float Correction=.98f*Contact->GetConstraintThickness(K)-(D|Normal);
                        if (Correction<=0) continue;
                        if (Point) Current[Q[0]]+=Normal*Correction;
                        else for (int32 J=0; J<3; ++J)
                            Current[Q[J+1]]-=Normal*(Correction*B[J]/B.SizeSquared());
                    }
                    for (int32 K=0; K<Count; ++K)
                    {
                        const int32 J=Begin+K;
                        Predicted[J].P=Current[J];
                        Speed[J]+=(Current[J]-Before[K])/StepDt;
                    }
                }
            }
            if (!Shirt) continue;
            if (Index==1 && Step==1)
            {
                UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_TIMING calls=%d substeps=%d iterations=%d dt=%f"),
                    StepsPerFrame,Solver->GetNumUsedSubsteps(),Solver->GetNumUsedIterations(),StepDt);
                if (StepsPerFrame>1 && (Solver->GetNumUsedSubsteps()!=1 || Solver->GetNumUsedIterations()!=Iterations)) return false;
            }
            const int32 Id=Cloth->GetParticleRangeId(Solver.Get());
            auto All=Solver->GetParticleXsView(Id);
            const auto* Contacts=Couple ? Solver->GetClothConstraints(Id).GetSelfCollisionConstraints().Get() : nullptr;
            if ((Couple && !Contacts) || !Limits.Constrain(All,N,Contacts,Solver->GetParticleInvMassesView(Id),
                Solver->GetAnimationPositionsView(Id),Mesh.Limits))
            {
                UE_LOG(LogTemp,Error,TEXT("TRP_SHIRT_LIMIT unresolved step=%d substep=%d"),Index,Step);
                return false;
            }
            auto P=Solver->GetParticlePandInvMsView(Id);
            auto V=Solver->GetParticleVsView(Id);
            const int32 First=(Couple || Limits.Smooth>0) ? 0 : N;
            for (int32 I=First; I<All.Num(); ++I)
            {
                if (All[I].ContainsNaN()) return false;
                P[I].P=All[I];
                V[I]+=(All[I]-Limits.Before[I])/StepDt;
            }
            if ((Index==Last || Index==90) && Step==StepsPerFrame)
                UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_LIMIT step=%d proposal=%f accepted=%f passes=%d corrections=%lld checks=%d relaxed=%d"),
                    Index,Limits.PeakProposal,Limits.PeakAccepted,Limits.MostPasses,Limits.ContactCorrections,Limits.Checks,Limits.Relaxed);
        }
    }
    const auto X=Cloth->GetParticlePositions(Solver.Get());
    TArray<FSkinLiner::FPoint> DisplayOnly;
    if (UseCore && Liner.Visual && Index>0)
    {
        for (const auto& V:X) DisplayOnly.Add(V);
        Liner.Redistribute(DisplayOnly,Solver->GetAnimationPositionsView(Cloth->GetParticleRangeId(Solver.Get())),Mesh.Limits);
    }
    if (X.Num()!=N+Start.Num()) return false;
    Positions.Reset(X.Num());
    for (const auto& V:X)
    {
        FVector3f Q(DisplayOnly.IsEmpty()?FVector3f(V):FVector3f(DisplayOnly[Positions.Num()]));
        if (!ToWorld.IsEmpty()) Q=FVector3f(ToWorld[Index].TransformPosition(Q));
        if (Q.ContainsNaN() || Q.SizeSquared()>40000.f) return false;
        Positions.Add(Q);
    }
    if (Unloaded) Arm.Measure(Positions,ForearmPose(Index));
    return true;
}

static bool WholeTrial(const FString& Dir,bool Contact,bool Motion,TConstArrayView<uint8> Levels)
{
    FWholeState Sim;
    int32 Depth=0, Slide=0;
    FParse::Value(FCommandLine::Get(),TEXT("TRPDepthMM="),Depth);
    FParse::Value(FCommandLine::Get(),TEXT("TRPSlideMM="),Slide);
    Sim.Arm.Depth=.1f*Depth;
    Sim.Arm.Slide=.1f*Slide;
    if (!Sim.Init(Dir,Contact,Motion,Levels)) return false;
    TArray<uint8> Frames,CoreSamples;
    TArray<FVector3f> X;
    Frames.Reserve(12*(Sim.N+Sim.Start.Num())*(Motion ? Sim.Last+1 : 37));
    const double Begin=FPlatformTime::Seconds();
    for (int32 Step=0; Step<=Sim.Last; ++Step)
    {
        if (!Sim.Step(Step,X)) return false;
        if (Contact && Sim.UseCore && Step%30==0)
        {
            for (auto V:Sim.Liner.Points)
            {
                if (!Sim.ToWorld.IsEmpty()) V=FVector3f(Sim.ToWorld[Step].TransformPosition(V));
                CoreSamples.Append(reinterpret_cast<const uint8*>(&V),12);
            }
        }
        if (Motion || Step%5==0) Frames.Append(reinterpret_cast<const uint8*>(X.GetData()),12*X.Num());
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_WHOLE contact=%d time=%.3f"),int(Contact),FPlatformTime::Seconds()-Begin);
    if (Sim.UseCore)
    {
        UE_LOG(LogTemp,Display,TEXT("TRP_CORE hits=%lld depth_cm=%f slide_cm=%f"),Sim.Liner.Hits,Sim.Liner.MaxDepth,Sim.Liner.MaxSlide);
        if (Contact && !FFileHelper::SaveArrayToFile(CoreSamples,*(Dir/TEXT("core.raw")))) return false;
    }
    if (Sim.Unloaded)
    {
        FString CSV=TEXT("frame,loss_ml,quarter_cm,half_cm\n");
        for (int32 I=0; I<=Sim.Last; ++I)
        {
            const auto& S=Sim.Arm.Samples[I];
            CSV+=FString::Printf(TEXT("%d,%.7f,%.7f,%.7f\n"),I,S.Loss,S.Quarter,S.Half);
        }
        if (!FFileHelper::SaveStringToFile(CSV,*(Dir/TEXT("recovery.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        for (int32 Ratio:{25,50})
        {
            TArray<uint8> Result;
            Result.Reserve(Frames.Num());
            for (int32 I=0; I<=Sim.Last; ++I)
            {
                const auto& S=Sim.Arm.Samples[I];
                const int32 Bytes=12*X.Num();
                FMemory::Memcpy(X.GetData(),Frames.GetData()+I*Bytes,Bytes);
                Sim.Arm.AddRim(X,Sim.ForearmPose(I),Ratio==25?S.Quarter:S.Half);
                Result.Append(reinterpret_cast<const uint8*>(X.GetData()),Bytes);
            }
            if (!FFileHelper::SaveArrayToFile(Result,*(Dir/FString::Printf(TEXT("rim%d.raw"),Ratio)))) return false;
        }
    }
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
FBodyTuning& FBodyTuning::operator=(FBodyTuning&&)=default;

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
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPShirt")))
    {
        FParse::Value(FCommandLine::Get(),TEXT("TRPPatterns="),Sizes);
        if (!Sizes.IsEmpty())
        {
            FString Measures,ChestText,WaistText;
            if (FFileHelper::LoadFileToString(Measures,*(Dir/TEXT("measurements.txt"))) &&
                Measures.Split(TEXT(" "),&ChestText,&WaistText))
            {
                Bust=FCString::Atof(*ChestText);
                Waist=FCString::Atof(*WaistText);
            }
            Carry=0;
            FParse::Value(FCommandLine::Get(),TEXT("TRPShirtCarry="),Carry);
            FParse::Value(FCommandLine::Get(),TEXT("TRPShirtFriction="),Friction);
        }
    }
    Combined=FParse::Param(FCommandLine::Get(),TEXT("TRPCombined"));
    if (Combined)
    {
        if (Sizes.IsEmpty()) return false;
        Bands=FPaths::GetCleanFilename(Dir)==TEXT("Bands");
        SlideMM=2;
        if (FPaths::FileExists(Sizes/TEXT("thickness-mm.txt")))
        {
            DepthMode=true;
            Store(false);
            DepthMode=false;
        }
    }
    CuffStudy=FParse::Param(FCommandLine::Get(),TEXT("TRPCuffStudy"));
    if (FPaths::FileExists(ProfilePath())) Store(false);
    return !R.IsError() && Restart() && State->N==Keep.Num()-Detached;
}

FString FBodyTuning::FitPath(int32 Fabric,int32 Cut) const
{
    const TCHAR* Prefix=Fabric==1?TEXT("stretch-"):Fabric==2?TEXT("cotton-"):Fabric==3?TEXT("woven-"):TEXT("");
    return Dir/FString::Printf(TEXT("fit-%swidth-%d.bin"),Prefix,Cut);
}

bool FBodyTuning::Available(int32 Fabric,int32 Cut) const
{
    return FPaths::FileExists(FitPath(Fabric,Cut));
}

bool FBodyTuning::Restart()
{
    Applied=Map.Bake();
    if (Baseline) Applied.Init(Map.Uniform,Applied.Num());
    State=MakeUnique<FWholeState>();
    State->Arm.Depth=.1f*DepthMM;
    State->Arm.Slide=.1f*SlideMM;
    State->Carry=Carry;
    State->Friction=Friction;
    FString RigDir=Dir;
    FParse::Value(FCommandLine::Get(),TEXT("TRPRig="),RigDir);
    FString SizeFile;
    if (!Sizes.IsEmpty() && !Bands)
    {
        if (!Available(Material,Width)) return false;
        SizeFile=Sizes/FPaths::GetCleanFilename(FitPath(Material,Width)).RightChop(4);
    }
    if (Combined)
    {
        State->Bands=Bands;
        State->UseCore=Core;
        State->Gravity=Gravity;
        State->Liner.Thickness=Map.BakeThickness();
        State->Liner.Slide=.1f*SlideMM;
        State->Liner.Return=Response==0?0.f:Response%2?.25f:.5f;
        State->Liner.Visual=Response==1 || Response==2;
    }
    if (!State->Init(RigDir,true,true,Applied,SizeFile)) return false;
    Dirty=false;
    Frame=0;
    Blocked=false;
    History.Reset();
    Surface.Reset();
    UE_LOG(LogTemp,Display,TEXT("TRP_STIFFNESS restart uniform=%d zone=%s level=%d"),int(Baseline),*Map.Keys[Zone],Applied.IsEmpty()?0:(Baseline?Map.Uniform:Map.Levels[Zone]));
    return true;
}

bool FBodyTuning::Advance(float Seconds,bool Play,TArray<FVector3f>& Output)
{
    if (Dirty && (Delay-=Seconds)>0) return true;
    if (Dirty && !Restart()) return false;
    if (Play) Target=Frame==State->Last?0:Frame+1;
    if (ShownRecovery==Recovery && Frame==Target && !Output.IsEmpty() && !Surface.IsEmpty()) return true;

    // Retain the current fit only. Scrubbing a recorded frame must not
    // resimulate a different fold or advance the live solver twice.
    const double Deadline=FPlatformTime::Seconds()+.055;
    while (!Blocked && History.Num()<=Target)
    {
        const int32 Index=History.Num();
        TArray<FVector3f> Sample;
        if (!State->Step(Index,Sample))
        {
            if (History.IsEmpty() || (!State->Shirt && !Combined)) return false;
            Blocked=true;
            Status=TEXT("Сбой расчёта. Измените параметры");
            break;
        }
        History.Add(MoveTemp(Sample));
        if (FPlatformTime::Seconds()>=Deadline) break;
    }
    if (Blocked) Target=FMath::Min(Target,History.Num()-1);
    Frame=FMath::Min(Target,History.Num()-1);
    ShownRecovery=Recovery;
    TArray<FVector3f> Adjusted;
    if (State->Unloaded)
    {
        const auto& Sample=State->Arm.Samples[Frame];
        LostML=Sample.Loss;
        const float Height=Recovery==25 ? Sample.Quarter : Recovery==50 ? Sample.Half : 0.f;
        RimMM=10.f*Height;
        if (Height>0)
        {
            Adjusted=History[Frame];
            State->Arm.AddRim(Adjusted,State->ForearmPose(Frame),Height);
        }
    }
    const auto& X=Adjusted.IsEmpty()?History[Frame]:Adjusted;
    const int32 N=State->N;
    const int32 Detached=Keep.Num()-N;
    auto Rotate=[&](FVector3f V){ return V.X*Axis[0]+V.Y*Axis[1]+V.Z*Axis[2]; };
    Output.Reset(Keep.Num()+State->Start.Num());
    const bool Rebuild=Surface.IsEmpty();
    int32 I=0, J=Frame*Detached;
    for (uint8 K:Keep)
    {
        if (Rebuild)
        {
            const bool Active=K && State->Mesh.Limits[I]>0;
            Surface.Add(Active ? (DepthMode ? 9.f+6.f*(State->Liner.Thickness[I]*10-1)/14 : Applied[I]) : 0);
        }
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
