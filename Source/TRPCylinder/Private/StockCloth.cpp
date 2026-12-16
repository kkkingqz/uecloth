#include "CoreMinimal.h"
#include "Garment/PatternCloth.h"
#include "ChaosClothAsset/ClothSimulationModel.h"
#include "ChaosClothAsset/CollectionClothFacade.h"
#include "ChaosClothAsset/CollectionClothSimPatternFacade.h"
#include "ChaosClothAsset/CollectionClothSeamFacade.h"
#include "ChaosClothAsset/CopySimulationToRenderMeshNode.h"
#include "Dataflow/DataflowGraph.h"
#include "Dataflow/DataflowNodeFactory.h"
#include "Dataflow/DataflowInputOutput.h"
#include "ChaosCloth/ChaosClothConfig.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationMesh.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Chaos/PBDCollisionSpringConstraints.h"
#include "Chaos/CollectionPropertyFacade.h"
#include "ReferenceSkeleton.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ChaosClothAsset/ClothAsset.h"
#include "Engine/SkeletalMesh.h"

namespace StockCloth
{
#define STOCK_REQUIRE(X) do { if (!(X)) { UE_LOG(LogTemp, Error, TEXT("StockCloth check failed at line %d"), __LINE__); return false; } } while(0)

// Input files are the fixed-format local fixtures produced by prepare.py.
struct FReader
{
    TArray<uint8> Bytes;
    int32 Offset = 0;
    explicit FReader(const FString& Path) { FFileHelper::LoadFileToArray(Bytes, *Path); }
    template<class T> TArray<T> Take(int32 Count)
    {
        TArray<T> V;
        const int64 Size = int64(Count)*sizeof(T);
        checkf(Count>=0 && Size<=Bytes.Num()-Offset, TEXT("Truncated StockCloth fixture"));
        V.SetNumUninitialized(Count);
        FMemory::Memcpy(V.GetData(),Bytes.GetData()+Offset,Size);
        Offset+=Size;
        return V;
    }
};

struct FInput
{
    TArray<int32> Parents, BI, GI, Weld, Owner;
    TArray<float> BW, GW, Length;
    TArray<FMatrix44f> Poses;
    TArray<FVector3f> Body, Cloth;
    TArray<FVector2f> UV;
    TArray<FIntVector2> Panels, Stitches;
    TArray<uint32> BodyFaces, Faces;

    bool Read(const FString& Root, int32 Size)
    {
        FReader R(Root/TEXT("skeleton.bin"));
        STOCK_REQUIRE(R.Bytes.Num()>16);
        const auto S=R.Take<int32>(4);
        STOCK_REQUIRE(S[0]==104 && S[1]==13718 && S[2]==27420 && S[3]==721);
        Parents=R.Take<int32>(S[0]);
        Body=R.Take<FVector3f>(S[1]);
        BodyFaces=R.Take<uint32>(3*S[2]);
        BI=R.Take<int32>(8*S[1]); BW=R.Take<float>(8*S[1]);
        Poses=R.Take<FMatrix44f>(S[3]*S[0]);
        STOCK_REQUIRE(R.Offset==R.Bytes.Num());
        FReader C(Root/FString::Printf(TEXT("%d.bin"),Size));
        STOCK_REQUIRE(C.Bytes.Num()>16);
        const auto D=C.Take<int32>(4);
        STOCK_REQUIRE(D[1]==(Size==32?2584:2788));
        Panels=C.Take<FIntVector2>(4);
        UV=C.Take<FVector2f>(D[0]);
        Cloth=C.Take<FVector3f>(D[1]);
        Weld=C.Take<int32>(D[0]);
        Faces=C.Take<uint32>(3*D[2]);
        Stitches=C.Take<FIntVector2>(D[3]);
        GI=C.Take<int32>(8*D[1]); GW=C.Take<float>(8*D[1]);
        Owner=C.Take<int32>(D[1]); Length=C.Take<float>(D[1]);
        return C.Offset==C.Bytes.Num();
    }
};

struct FMesh final : TRPGarment::TMesh<FChaosClothSimulationLodModel>
{
    TArray<int32> OriginalToSim, RenderToSim;
    TArray<FVector3f> Render;
    TArray<TConstArrayView<TTuple<int32,int32,float>>> GetTethers(int32,bool) const override
    {
        TArray<TConstArrayView<TTuple<int32,int32,float>>> Views;
        for (const auto& Batch : L.TetherData.Tethers) Views.Add(Batch);
        return Views;
    }
    bool Build(const FInput& In)
    {
        using namespace UE::Chaos::ClothAsset;
        const int32 N=In.Cloth.Num();
        auto Collection=MakeShared<FManagedArrayCollection>();
        FCollectionClothFacade Cloth(Collection);
        Cloth.DefineSchema();
        Cloth.SetReferenceBoneName(TEXT("Bone0"));
        int32 V=0,F=0;
        for (const auto& Part : In.Panels)
        {
            TArray<FVector2f> UV;
            TArray<FVector3f> Pos;
            TArray<uint32> Id;
            for (int32 I=0; I<Part.X; ++I,++V)
            {
                UV.Add(In.UV[V]);
                Pos.Add(In.Cloth[In.Weld[V]]);
            }
            for (int32 I=0; I<Part.Y*3; ++I,++F)
            {
                const int32 K=int32(In.Faces[F])-V+Part.X;
                STOCK_REQUIRE(K>=0 && K<Part.X);
                Id.Add(K);
            }
            Cloth.AddGetSimPattern().Initialize(UV,Pos,Id);
        }
        Cloth.AddGetSeam().Initialize(In.Stitches);
        STOCK_REQUIRE(Cloth.GetSimPosition3D().Num()==N);
        OriginalToSim.Init(INDEX_NONE,N);
        for (int32 I=0; I<V; ++I)
        {
            int32& J=OriginalToSim[In.Weld[I]];
            const int32 K=Cloth.GetSimVertex3DLookup()[I];
            STOCK_REQUIRE(J==INDEX_NONE || J==K);
            J=K;
            RenderToSim.Add(K);
        }
        Limits.Init(0,N);
        for (int32 I=0; I<N; ++I)
        {
            const int32 J=OriginalToSim[I];
            STOCK_REQUIRE(J>=0 && (Cloth.GetSimPosition3D()[J]-In.Cloth[I]).Size()<.0001f);
            Cloth.GetSimPosition3D()[J]=In.Cloth[I];
            for (int32 K=8*I; K<8*I+8 && In.GW[K]>0; ++K)
            {
                Cloth.GetSimBoneIndices()[J].Add(In.GI[K]);
                Cloth.GetSimBoneWeights()[J].Add(In.GW[K]);
            }
            if (In.Owner[I]!=I)
            {
                Limits[J]=100.f;
                Cloth.GetTetherKinematicIndex()[J].Add(OriginalToSim[In.Owner[I]]);
                Cloth.GetTetherReferenceLength()[J].Add(In.Length[I]);
            }
        }
        FReferenceSkeleton Skeleton;
        {
            FReferenceSkeletonModifier Mod(Skeleton,nullptr);
            for (int32 I=0; I<In.Parents.Num(); ++I)
            {
                const FString Name=FString::Printf(TEXT("Bone%d"),I);
                Mod.Add(FMeshBoneInfo(FName(*Name),Name,In.Parents[I]),FTransform::Identity);
            }
        }
        STOCK_REQUIRE(FModuleManager::Get().LoadModule(TEXT("ChaosClothAssetDataflowNodes")));
        UE::Dataflow::FGraph Graph;
        UE::Dataflow::FContext Context;
        using FCopy=FChaosClothAssetCopySimulationToRenderMeshNode;
        auto Node=UE::Dataflow::FNodeFactory::GetInstance()->NewNodeFromRegisteredType(
            Graph,{FGuid::NewGuid(),FCopy::StaticType(),TEXT("TeaganRender"),nullptr});
        STOCK_REQUIRE(Node.IsValid());
        static_cast<FCopy*>(Node.Get())->Collection=*Collection;
        const auto* Output=Node->FindOutput(FName(TEXT("Collection")));
        STOCK_REQUIRE(Output);
        auto Built=MakeShared<FManagedArrayCollection>(Output->GetValue<FManagedArrayCollection>(Context,*Collection));
        FCollectionClothFacade Completed(Built);
        STOCK_REQUIRE(Completed.GetRenderPosition().Num()==V);
        Render=Completed.GetRenderPosition();
        if (FParse::Param(FCommandLine::Get(),TEXT("CheckStockAsset")))
        {
            USkeletalMesh* Rig=NewObject<USkeletalMesh>(GetTransientPackage(),NAME_None,RF_Transient);
            Rig->SetRefSkeleton(Skeleton);
            Completed.SetSkeletalMeshSoftObjectPathName(FSoftObjectPath(Rig));
            UChaosClothAsset* Asset=NewObject<UChaosClothAsset>(GetTransientPackage(),NAME_None,RF_Transient);
            FText Error,Details;
            Asset->Build({Built},nullptr,&Error,&Details);
            if (!Error.IsEmpty())
            {
                UE_LOG(LogTemp,Error,TEXT("TRP_BUILD %s %s"),*Error.ToString(),*Details.ToString());
                return false;
            }
            const auto Model=Asset->GetClothSimulationModel();
            STOCK_REQUIRE(Model && Model->GetNumLods()==1 && Model->ReferenceBoneIndex==0);
            const auto& Collections=static_cast<const UChaosClothAsset*>(Asset)->GetClothCollections();
            FCollectionClothConstFacade Result(Collections[0]);
            STOCK_REQUIRE(Result.GetRenderPosition().Num()==V);
            Render=Result.GetRenderPosition();
            L=Model->ClothSimulationLodModels[0];
            UE_LOG(LogTemp,Display,TEXT("TRP_UASSET bones=%d lods=%d render=%d"),Model->UsedBoneNames.Num(),Model->GetNumLods(),Render.Num());
        }
        else
        {
            FChaosClothSimulationModel Model({Built},Skeleton);
            L=MoveTemp(Model.ClothSimulationLodModels[0]);
        }
        STOCK_REQUIRE(L.Positions.Num()==N && L.PatternPositions.Num()==V && L.PatternIndices==In.Faces);
        for (int32 I=0; I<V; ++I)
        {
            const int32 J=RenderToSim[I];
            STOCK_REQUIRE(L.PatternPositions[I]==In.UV[I] && int32(L.PatternToWeldedIndices[I])==J);
            STOCK_REQUIRE(Render[I]==L.Positions[J] && L.Positions[J]==In.Cloth[In.Weld[I]]);
            const auto& Bone=L.BoneData[J];
            float Sum=0;
            for (int32 B=0; B<Bone.NumInfluences; ++B)
            {
                const int32 K=8*In.Weld[I]+B;
                STOCK_REQUIRE(Bone.BoneIndices[B]==In.GI[K] && Bone.BoneWeights[B]==In.GW[K]);
                Sum+=Bone.BoneWeights[B];
            }
            STOCK_REQUIRE(FMath::Abs(1.f-Sum)<.00001f);
        }
        for (int32 I=0; I<F; ++I) STOCK_REQUIRE(int32(L.Indices[I])==RenderToSim[In.Faces[I]]);
        UE_LOG(LogTemp,Display,TEXT("TRP_ASSET welded=%d render=%d faces=%d tethers=%d"),N,V,F/3,L.TetherData.Tethers.Num());
        return true;
    }
};

using TRPGarment::AttachBody;
void Pose(FMesh& M,const FInput& In,int32 Frame)
{
    const int32 B=In.Parents.Num();
    FMemory::Memcpy(M.Matrices.GetData(),In.Poses.GetData()+B*Frame,B*sizeof(FMatrix44f));
    for (int32 I=0; I<In.Body.Num(); ++I)
    {
        FVector3f P(0);
        for (int32 K=8*I; K<8*I+8 && In.BW[K]>0; ++K)
            P+=FVector3f(M.Matrices[In.BI[K]].TransformPosition(In.Body[I]))*In.BW[K];
        M.L.Positions[In.Cloth.Num()+I]=P;
    }
}

using TRPGarment::Setup;
struct FTiming
{
    double Body, Physics, Visible, Record;
};

bool Trial(FMesh& Mesh,const FInput& In,const FString& Dir,const FString& Mode,int32 Steps,int32 Repeat,bool Record)
{
    const double Start=FPlatformTime::Seconds();
    const FString Prefix=Dir/FString::Printf(TEXT("%s_%d"),Record?TEXT("trace"):TEXT("profile"),Repeat);
    const int32 N=In.Cloth.Num();
    Pose(Mesh,In,0);
    Chaos::FClothingSimulationConfig Config;
    Setup(Config,Mesh,Mode);
    Chaos::FClothingSimulationCloth Cloth(&Config,&Mesh,{},0);
    Chaos::FClothingSimulationSolver Solver(&Config,false);
    Solver.SetGravity(Chaos::TVec3<float>(0,0,-981));
    Solver.AddCloth(&Cloth);
    Solver.Update(0);
    const int32 Id=Cloth.GetParticleRangeId(&Solver);
    STOCK_REQUIRE(Id!=INDEX_NONE);
    const auto& Rules=Solver.GetClothConstraints(Id);
    const bool Long=Rules.GetLongRangeConstraints().IsValid();
    UE_LOG(LogTemp,Display,TEXT("TRP_RULES id=%d kinetic=%d active=%d aniso=%d maximum=%d long=%d self=%d"),
        Id,Cloth.GetNumActiveKinematicParticles(),Cloth.GetNumActiveDynamicParticles(),
        int(Rules.GetXAnisoSpringConstraints().IsValid()),int(Rules.GetMaximumDistanceConstraints().IsValid()),
        int(Long),int(Rules.GetSelfCollisionConstraints().IsValid()));
    STOCK_REQUIRE(Rules.GetXAnisoSpringConstraints() && Rules.GetSelfCollisionConstraints()
        && Rules.GetMaximumDistanceConstraints() && Long==(Mode==TEXT("tether")));
    STOCK_REQUIRE(Cloth.GetNumActiveDynamicParticles()==N-4);
    TArray<FTiming> Times;
    Times.Reserve(Steps+1);
    TArray<FVector3f> Frame;
    Frame.SetNumUninitialized(N);
    TUniquePtr<FArchive> Writer;
    if (Record) Writer.Reset(IFileManager::Get().CreateFileWriter(*(Prefix+TEXT(".bin"))));
    STOCK_REQUIRE(!Record || Writer);
    const double Prep=1000*(FPlatformTime::Seconds()-Start);
    uint32 Hash=0;
    float MaxDrift=0;
    int32 Count=0;
    const bool B0=Mode==TEXT("skin");
    for (int32 I=0; I<=Steps; ++I)
    {
        const double T0=FPlatformTime::Seconds();
        Pose(Mesh,In,I);
        const double T1=FPlatformTime::Seconds();
        if (B0)
        {
            for (int32 J=0; J<N; ++J)
            {
                FVector3f P(0);
                for (int32 K=8*J; K<8*J+8 && In.GW[K]>0; ++K)
                    P+=FVector3f(Mesh.Matrices[In.GI[K]].TransformPosition(In.Cloth[J]))*In.GW[K];
                Frame[J]=P;
            }
        }
        else if (I) Solver.Update(1.f/60);
        const auto X=Cloth.GetParticlePositions(&Solver);
        const double T2=FPlatformTime::Seconds();
        for (int32 J=0; J<Mesh.Render.Num(); ++J)
            Mesh.Render[J]=B0?Frame[In.Weld[J]]:FVector3f(X[Mesh.RenderToSim[J]]);
        const double T3=FPlatformTime::Seconds();
        if (!B0) for (int32 J=0; J<N; ++J) Frame[J]=FVector3f(X[Mesh.OriginalToSim[J]]);
        for (int32 J=0; J<N; ++J)
        {
            STOCK_REQUIRE(!Frame[J].ContainsNaN());
            if (!I) MaxDrift=FMath::Max(MaxDrift,(Frame[J]-In.Cloth[J]).Size());
        }
        if (!I) STOCK_REQUIRE(MaxDrift<.0001f);
        if (I==1 && !B0)
        {
            UE_LOG(LogTemp,Display,TEXT("TRP_USED iterations=%d substeps=%d"),Solver.GetNumUsedIterations(),Solver.GetNumUsedSubsteps());
            const auto* Tri=Rules.GetSelfCollisionConstraints()->GetKinematicColliderTriangleMesh();
            UE_LOG(LogTemp,Display,TEXT("TRP_CANDIDATES count=%d"),Rules.GetSelfCollisionConstraints()->GetKinematicCollidingParticles().Num());
            UE_LOG(LogTemp,Display,TEXT("TRP_CONTACT faces=%d iterations=%d substeps=%d"),Tri?Tri->GetNumElements():0,Solver.GetNumIterations(),Solver.GetNumSubsteps());
            STOCK_REQUIRE(Tri && Tri->GetNumElements()==In.BodyFaces.Num()/3);
        }
        if (Record)
        {
            Writer->Serialize(Frame.GetData(),N*sizeof(FVector3f));
            STOCK_REQUIRE(!Writer->IsError());
            if (!B0 && Repeat==1 && (I%30==0 || I==435))
            {
                float Error=0;
                for (int32 J=0; J<In.Body.Num(); ++J)
                    Error=FMath::Max(Error,(FVector3f(X[J+N])-Mesh.L.Positions[J+N]).Size());
                STOCK_REQUIRE(Error<.001f);
            }
        }
        Hash=FCrc::MemCrc32(Frame.GetData(),N*sizeof(FVector3f),Hash);
        Count++;
        Times.Add({(T1-T0)*1000,(T2-T1)*1000,(T3-T2)*1000,(FPlatformTime::Seconds()-T3)*1000});
        if (I%120==0) UE_LOG(LogTemp,Display,TEXT("TRP_STEP %s frame=%d physics=%.3f"),*FPaths::GetCleanFilename(Prefix),I,Times.Last().Physics);
    }
    if (Writer) STOCK_REQUIRE(Writer->Close());
    const double Elapsed=FPlatformTime::Seconds()-Start;
    Solver.RemoveCloth(&Cloth);
    FString Log=TEXT("frame,body_ms,solver_ms,render_ms,data_ms\n");
    int32 K=0;
    for (const FTiming& T:Times)
        Log.Appendf(TEXT("%d,%.7f,%.7f,%.7f,%.7f\n"),K++,T.Body,T.Physics,T.Visible,T.Record);
    UE_LOG(LogTemp,Display,TEXT("TRP_RESULT %s frames=%d hash=%08x prep_ms=%.3f start_cm=%.7f elapsed=%.3f"),
           *FPaths::GetCleanFilename(Prefix),Count,Hash,Prep,MaxDrift,Elapsed);
    return FFileHelper::SaveStringToFile(Log,*(Prefix+TEXT(".csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

bool Run(const FString& Dir)
{
    FString Root,Mode;
    int32 Size=32,Steps=720,Repeats=3;
    FParse::Value(FCommandLine::Get(),TEXT("SizeTRP="),Size);
    FParse::Value(FCommandLine::Get(),TEXT("StepsTRP="),Steps);
    FParse::Value(FCommandLine::Get(),TEXT("RepeatsTRP="),Repeats);
    FParse::Value(FCommandLine::Get(),TEXT("ModeTRP="),Mode);
    STOCK_REQUIRE(FParse::Value(FCommandLine::Get(),TEXT("StockInput="),Root));
    STOCK_REQUIRE((Size==32 || Size==34) && Steps>=0 && Steps<=720 && Repeats>0 && Repeats<=3);
    const TArray<FString> Options={TEXT("initial"),TEXT("one"),TEXT("base"),TEXT("warp"),TEXT("distance"),TEXT("tether"),TEXT("thick"),
        TEXT("iterations"),TEXT("substeps"),TEXT("rest3d"),TEXT("skin")};
    STOCK_REQUIRE(Options.Contains(Mode));
    for (bool Record:{true,false})
    {
        const double Begin=FPlatformTime::Seconds();
        for (int32 R=1; R<=Repeats; ++R)
        {
            FInput In;
            FMesh Mesh;
            const double Start=FPlatformTime::Seconds();
            STOCK_REQUIRE(In.Read(Root,Size));
            const double Load=FPlatformTime::Seconds();
            STOCK_REQUIRE(Mesh.Build(In));
            AttachBody(Mesh,In);
            const double Built=FPlatformTime::Seconds();
            UE_LOG(LogTemp,Display,TEXT("TRP_PREP read_ms=%.3f asset_ms=%.3f rss_mb=%.1f"),
                (Load-Start)*1000,(Built-Load)*1000,double(FPlatformMemory::GetStats().UsedPhysical)/1048576.);
            STOCK_REQUIRE(Trial(Mesh,In,Dir,Mode,Steps,R,Record));
            STOCK_REQUIRE(FPlatformTime::Seconds()-Begin<600);
        }
    }
    return true;
}
#undef STOCK_REQUIRE
}
#include "ClothSignal.inl"
#include "GarmentRelease.inl"
