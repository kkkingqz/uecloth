#include "Chaos/PBDCollisionSpringConstraints.h"
// Stock Chaos Cloth by default. The explicit Astra belt sampling trial is isolated.
#include "ClothMesh.h"
#include "VirtualContact.h"
#include "Chaos/CollectionEmbeddedSpringConstraintFacade.h"
#include "Chaos/CollectionPropertyFacade.h"
#include "Chaos/XPBDEmbeddedSpringConstraints.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Misc/FileHelper.h"
#include "Misc/ScopeExit.h"

namespace TRPNative
{
namespace Tissue
{
struct FTest
{
    Chaos::FClothingSimulationConfig Config;
    TUniquePtr<Chaos::FClothingSimulationCloth> Cloth;
    TUniquePtr<Chaos::FClothingSimulationSolver> Solver;
    int32 Id=INDEX_NONE;
    ~FTest() { if (Solver) Solver->RemoveCloth(Cloth.Get()); }

    bool Init(FMesh& Mesh,float Density,bool Contact,bool Impact,int32 FPS,float K=0,float Friction=.5f,bool Weight=false,bool SingleStep=false,float KinematicFriction=0)
    {
        auto* Settings=NewObject<UChaosClothConfig>();
        Settings->bUseSelfCollisions=Contact;
        Settings->SelfCollisionThickness=.1f;
        Settings->SelfCollisionFriction=Impact?0.f:Friction;
        Settings->AnimDriveStiffness={0.f,Impact?0.f:.74f};
        Settings->AnimDriveDamping={0,0};
        Settings->bUseBendingElements=true;
        Settings->BendingStiffnessWeighted={.8f,.8f};
        Settings->EdgeStiffnessWeighted={1.f,Impact?1.f:.55f};
        Settings->AreaStiffnessWeighted={1.f,Impact?1.f:.55f};
        Settings->DampingCoefficient=Impact?0.f:.5f;
        Settings->LocalDampingCoefficient=0;
        Settings->GravityScale=Weight?1.f:0.f;
        if (Impact) { Settings->Drag={0,0}; Settings->Lift={0,0}; }
        Settings->MinPerParticleMass=1.e-8f;
        auto* Shared=NewObject<UChaosClothSharedSimConfig>();
        Shared->IterationCount=SingleStep?20:5;
        Shared->MaxIterationCount=5;
        Shared->SubdivisionCount=240/FPS;
        Config.Initialize(Settings,Shared,true);
        auto& Props=Config.GetProperties();
        if (Props.SetWeightedFloatValue(FName(TEXT("MassValue")),{.35f,Density})==INDEX_NONE ||
            Props.SetStringValue(FName(TEXT("MassValue")),TEXT("MassValue"))==INDEX_NONE) return false;
        if (SingleStep && Contact)
        {
            auto Properties=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
            Chaos::Softs::FCollectionPropertyMutableFacade P(Properties);
            P.AddValue(FName(TEXT("SelfCollideAgainstAllKinematicVertices")),true);
            if (KinematicFriction>0) P.AddValue(FName(TEXT("SelfCollisionKinematicColliderFriction")),KinematicFriction);
            Config.Initialize({Properties},true);
        }
        if (K>0)
        {
            auto Properties=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
            Chaos::Softs::FCollectionPropertyMutableFacade P(Properties);
            P.AddValue(FName(TEXT("VertexSpringExtensionStiffness")),K);
            P.AddValue(FName(TEXT("VertexSpringCompressionStiffness")),K);
            P.AddValue(FName(TEXT("VertexSpringDamping")),.1f);
            Config.Initialize({Properties},true);
        }
        Cloth=MakeUnique<Chaos::FClothingSimulationCloth>(&Config,&Mesh,TArray<Chaos::FClothingSimulationCollider*>(),0);
        Solver=MakeUnique<Chaos::FClothingSimulationSolver>(&Config,false);
        Solver->SetGravity(FVector3f::ZeroVector);
        Solver->AddCloth(Cloth.Get());
        Solver->Update(0);
        Id=Cloth->GetParticleRangeId(Solver.Get());
        return Id!=INDEX_NONE;
    }
};

// Two parallel, unconstrained square patches. The incoming patch travels along +Z.
static bool Plates(FString& Output,float Density,bool Contact,int32 Substeps,int32 Split=0)
{
    constexpr int32 W=11,N=W*W;
    FMesh Sheets[2];
    for (int32 J=0; J<2*N; ++J)
    {
        FMesh& Mesh=Sheets[Split ? J/N : 0];
        const int32 I=J%N;
        Mesh.Points.Add(FVector3f(I%W+.23f,I/W+.41f,J<N?.37f:-7.63f));
        Mesh.Normals.Add(FVector3f(0,0,1));
        Mesh.Limits.Add(100);
        Mesh.Drive.Add(J<N?1:0);
        auto& B=Mesh.Bones.AddDefaulted_GetRef();
        B.NumInfluences=1; B.BoneIndices[0]=0; B.BoneWeights[0]=1;
        if (I%W<W-1 && I/W<W-1)
        {
            const uint32 T=Split ? I : J;
            Mesh.Indices.Append({T,T+1,T+1+W,T,T+1+W,T+W});
        }
    }
    FTest Test,Other;
    if (!Test.Init(Sheets[0],Density,Contact,true,240/Substeps)) return false;
    auto& Solver=*Test.Solver;
    // Split 1 shares a solver, split 2 has an independent solver per range.
    if (Split==1)
    {
        Other.Cloth=MakeUnique<Chaos::FClothingSimulationCloth>(&Test.Config,&Sheets[1],
            TArray<Chaos::FClothingSimulationCollider*>(),1);
        Solver.AddCloth(Other.Cloth.Get());
        Solver.Update(0);
        Test.Id=Test.Cloth->GetParticleRangeId(&Solver);
        Other.Id=Other.Cloth->GetParticleRangeId(&Solver);
    }
    if (Split==2 && !Other.Init(Sheets[1],Density,Contact,true,240/Substeps)) return false;
    ON_SCOPE_EXIT { if (Split==1) Solver.RemoveCloths(); };
    auto& Incoming=Split==2 ? *Other.Solver : Solver;
    const int32 Second=Split ? Other.Id : Test.Id;
    if (Second==INDEX_NONE || Test.Id==INDEX_NONE || Incoming.GetParticleXsView(Second).Num()!=(Split?N:2*N)) return false;
    const int32 Offset=Split?0:N;
    for (int32 I=Offset; I<Offset+N; ++I)
    {
        Incoming.GetParticleXsView(Second)[I].Z=-1.63f;
        Incoming.GetParticlePandInvMsView(Second)[I].P.Z=-1.63f;
        Incoming.GetParticleVsView(Second)[I]=FVector3f(0,0,100);
    }
    for (int32 Step=0; Step<=6; ++Step)
    {
        if (Step)
        {
            Solver.Update(Dt);
            if (Split==2) Incoming.Update(Dt);
            if (Solver.GetNumUsedSubsteps()!=Substeps || Incoming.GetNumUsedSubsteps()!=Substeps) return false;
        }
        double M[2]={},P[2]={},Z[2]={};
        for (int32 J=0; J<2; ++J)
        {
            auto& S=J ? Incoming : Solver;
            const int32 Id=J ? Second : Test.Id;
            const auto V=S.GetParticleVsView(Id);
            const auto X=S.GetParticleXsView(Id);
            const auto Inv=S.GetParticleInvMassesView(Id);
            for (int32 I=J*Offset; I<J*Offset+N; ++I)
            {
                if (!(Inv[I]>0) || V[I].ContainsNaN()) return false;
                const double Mass=1./Inv[I];
                M[J]+=Mass;
                P[J]+=V[I].Z*Mass*.01;
                Z[J]+=X[I].Z*Mass;
            }
        }
        Output.Appendf(TEXT("%.3f,%d,%d,%d,%.9f,%.9f,%.9f,%.9f,%.6f,%.6f\n"),Density,int(Contact),Substeps,Step,
            M[0],M[1],P[0],P[1],Z[0]/M[0],Z[1]/M[1]);
    }
    return true;
}

static bool Cylinder(FString& Output,int32 FPS,int32 Scale,float K,bool Diagonal,float Stop,bool Contact,bool Ramp,const FString& Trace=FString(),float Friction=.5f,bool Weight=false)
{
    FString Unused;
    const TArray<FVector3f> Pose;
    const float Rest=Sides*2*ArmRadius*FMath::Sin(UE_PI/Sides)*Scale*.01f;
    const float Expanded=Sides*2*StartRadius*FMath::Sin(UE_PI/Sides);
    const FTrial Trial{TEXT("cloth"),Ramp?Expanded:Rest,Contact,Unused,Pose};
    FMesh Mesh(Trial);
    constexpr int32 Core=SkinCount+BandCount;
    // Move reference cuff clear of the skin for the neighbor filter.
    for (int32 I=SkinCount; I<Core; ++I)
    {
        Mesh.Points[I].Z+=20;
        Mesh.Limits[I]=100; // The contact pose is 26 cm from the separate rest mesh.
    }
    TArray<FIntVector2> Links;
    TArray<float> Lengths;
    if (K!=0)
    {
        Mesh.AddSheet(Trial,SkinRows,true);
        for (int32 I=0; I<SkinCount; ++I)
        {
            Mesh.Points[Core+I]=Point(I,SkinRows,ArmRadius-1);
            Mesh.Limits[Core+I]=0;
        }
    }
    if (K>0)
    {
        for (int32 I=Sides; I<SkinCount-Sides; ++I)
        {
            auto Join=[&](int32 J)
            {
                Links.Emplace(I,Core+J);
                Lengths.Add((Mesh.Points[I]-Mesh.Points[Core+J]).Size());
            };
            Join(I);
            if (Diagonal) { Join(I-Sides); Join(I+Sides); }
        }
        Mesh.SpringData=MakeShared<FManagedArrayCollection>();
        Mesh.SpringData->AddElements(Mesh.Points.Num(),TEXT("SimVertices3D"));
        Chaos::Softs::FEmbeddedSpringFacade Springs(*Mesh.SpringData,TEXT("SimVertices3D"));
        Springs.AddGetSpringConstraint().Initialize(Links,Lengths,{},{},{},TEXT("VertexSpringConstraint"));
    }
    if (Stop>0)
    {
        Mesh.StopRadius.Init(5,SkinCount);
        Mesh.StopDistance.Init(Stop,SkinCount);
        Mesh.StopRadius.AddZeroed(Mesh.Points.Num()-SkinCount);
        Mesh.StopDistance.AddZeroed(Mesh.Points.Num()-SkinCount);
    }
    // Avoid exact integer cell boundaries of the spatial hash in the regular grid.
    const FVector3f Shift(.23f,.41f,.37f);
    Mesh.SolverOffset=Shift;
    Mesh.OffsetZ+=20;
    for (auto& Point3D:Mesh.Points) Point3D+=Shift;
    FTest Test;
    if (!Test.Init(Mesh,.35f,Contact,false,FPS,K,Friction,Weight)) return false;
    auto& Solver=*Test.Solver;
    const auto& Springs=Solver.GetClothConstraints(Test.Id).GetClothVertexSpringConstraints();
    const int32 Actual=Springs?Springs->GetConstraints().Num():0;
    if (Actual!=Links.Num()) { UE_LOG(LogTemp,Error,TEXT("TRP_SPRINGS expected=%d actual=%d"),Links.Num(),Actual); return false; }
    for (int32 I=0; I<BandCount; ++I)
    {
        const auto P=Point(I,BandRows,StartRadius)+Shift;
        Solver.GetParticleXsView(Test.Id)[SkinCount+I]=P;
        Solver.GetParticlePandInvMsView(Test.Id)[SkinCount+I].P=P;
    }
    TUniquePtr<FArchive> File;
    if (!Trace.IsEmpty())
    {
        File.Reset(IFileManager::Get().CreateFileWriter(*Trace));
        if (!File) return false;
    }
    float Peak=0,MinGap=100;
    for (int32 Step=1; Step<=(File?8:5)*FPS; ++Step)
    {
        if (Ramp && Step<=FPS)
        {
            Mesh.Resize(FMath::Lerp(Expanded,Rest,float(Step)/FPS));
            Test.Cloth->ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
        }
        if (Weight) Solver.SetGravity(FVector3f(0,0,-981*FMath::Clamp(float(Step-2*FPS)/FPS,0.f,1.f)));
        Solver.Update(1.f/FPS);
        const auto X=Solver.GetParticleXsView(Test.Id);
        if (File)
        {
            for (const auto& Pos:X) if (Pos.ContainsNaN()) return false;
            File->Serialize(X.GetData(),12*X.Num());
            float Center=0;
            for (int32 I=SkinCount; I<Core; ++I) Center+=X[I].Z/BandCount;
            // Stop once the band has left the 12 cm test cylinder.
            if (Center-Shift.Z < -9.f) break;
        }
        float Mean=0,Slip=0,Gap=100,Perimeter=0,BandZ=0;
        for (int32 I=0; I<Sides; ++I)
        {
            const auto Skin=X[SkinRows/2*Sides+I]-Shift;
            const auto Band=X[SkinCount+BandRows/2*Sides+I]-Shift;
            const auto Next=X[SkinCount+BandRows/2*Sides+(I+1)%Sides]-Shift;
            if (Skin.ContainsNaN() || Band.ContainsNaN()) return false;
            Mean+=10*(ArmRadius-Skin.Size2D())/Sides;
            Slip+=10*FMath::Abs(Skin.Z)/Sides;
            Gap=FMath::Min(Gap,10*(Band.Size2D()-Skin.Size2D()));
            BandZ+=10*Band.Z/Sides;
            Perimeter+=(Band-Next).Size();
        }
        Peak=FMath::Max(Peak,Mean);
        MinGap=FMath::Min(MinGap,Gap);
        if (Step==5*FPS)
            Output.Appendf(TEXT("%d,%d,%.0f,%d,%d,%.2f,%d,%d,%d,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f,%d,%.5f\n"),
                FPS,Scale,K,int(Diagonal),Actual,10*Stop,int(Contact),Solver.GetNumUsedSubsteps(),Solver.GetNumUsedIterations(),
                Mean,Peak,Slip,Gap,100*(Perimeter/Rest-1),MinGap,int(Ramp),BandZ);
    }
    if (File && !File->Close()) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_CYLINDER scale=%d k=%.1f springs=%d peak_mm=%f"),Scale,K,Actual,Peak);
    return true;
}
}

namespace Tissue
{
#include "RigidCylinder.inl"
#include "ForearmLayer.inl"
}

bool RunTissueBench(const FString& Dir)
{
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPWaistLayer"))) return Tissue::WaistSeries(Dir);
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPForearmLayer"))) return Tissue::ForearmSeries(Dir);
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPRigidCylinder"))) return Tissue::RigidSeries(Dir);
    FString Plates=TEXT("density,contact,substeps,step,skin_kg,cloth_kg,skin_p,cloth_p,skin_z,cloth_z\n");
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPHoldBand")))
    {
        FString Rows=TEXT("scale,friction_pct,gravity,file\n");
        for (int32 Size:{95,90})
            for (int32 Mu:{0,5,25,50,85})
                for (int32 G:{0,1})
                {
                    FString Dump;
                    const FString Name=FString::Printf(TEXT("Band%d-Mu%d-G%d.f32"),Size,Mu,G);
                    if (!Tissue::Cylinder(Dump,60,Size,0,false,.3f,true,true,Dir/Name,Mu*.01f,G!=0)) return false;
                    Rows.Appendf(TEXT("%d,%d,%d,%s\n"),Size,Mu,G,*Name);
                }
        return FFileHelper::SaveStringToFile(Rows,*(Dir/TEXT("hold.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPSplitPlates")))
    {
        for (int32 Mode=0; Mode<3; ++Mode)
        {
            FString Rows=Plates;
            for (bool Contact:{false,true})
                for (int32 Divisions:{8,16})
                    if (!Tissue::Plates(Rows,.35f,Contact,Divisions,Mode)) return false;
            if (!FFileHelper::SaveStringToFile(Rows,*(Dir/FString::Printf(TEXT("plates-%d.csv"),Mode)),
                FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        }
        return true;
    }
    for (float Density:{.35f,1.4f})
        for (bool Contact:{false,true})
            for (int32 Substeps:{4,8,16})
                if (!Tissue::Plates(Plates,Density,Contact,Substeps)) return false;
    if (!FFileHelper::SaveStringToFile(Plates,*(Dir/TEXT("plates.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPPlatesOnly"))) return true;
    FString Results=TEXT("fps,scale,k,diagonal,springs,stop_mm,contact,substeps,iterations,mean_mm,peak_mm,axial_mm,ring_gap_mm,strain_pct,min_ring_gap_mm,ramp,band_z_mm\n");
    const bool Ramp=!FParse::Param(FCommandLine::Get(),TEXT("TRPInstant"));
    for (int32 Scale:{95,90,85})
    {
        for (float Stop:{0.f,.3f})
            if (!Tissue::Cylinder(Results,60,Scale,0,false,Stop,true,Ramp)) return false;
        if (!Tissue::Cylinder(Results,60,Scale,-1,false,.3f,true,Ramp)) return false;
        for (float K:{1.f,10.f,100.f})
            for (bool Diagonal:{false,true})
                if (!Tissue::Cylinder(Results,60,Scale,K,Diagonal,.3f,true,Ramp)) return false;
    }
    for (int32 FPS:{30,120})
        if (!Tissue::Cylinder(Results,FPS,90,0,false,.3f,true,Ramp)) return false;
    for (int32 Scale:{95,85})
        if (!Tissue::Cylinder(Results,60,Scale,0,false,.3f,false,Ramp)) return false;
    return FFileHelper::SaveStringToFile(Results,*(Dir/TEXT("cylinder.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
}
