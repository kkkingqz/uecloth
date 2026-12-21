#include "SurfaceChaos.h"
#include "Serialization/MemoryReader.h"
#include "SurfacePlayback.h"
#include "Misc/FileHelper.h"
#include "Garment/PatternCloth.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#if WITH_EDITOR
#include "Chaos/XPBDAnisotropicSpringConstraints.h"
#include "Misc/DefinePrivateMemberPtr.h"
// Same read-only editor diagnostic as FabricSolverAudit. The player never edits constraints.
UE_DEFINE_PRIVATE_MEMBER_PTR(TArray<float>,GTRPSkirtRest,Chaos::Softs::FPBDSpringConstraintsBase,Dists);
#endif

namespace TRPRoom
{
bool FSurfaceChaos::Load(const FString& Root,int32 N,int32 B)
{
    const FString Fabric=Root/TEXT("fabric.txt");
    if (IFileManager::Get().FileExists(*Fabric))
    {
        FString Text;
        TArray<FString> Parameters;
        if (!FFileHelper::LoadFileToString(Text,*Fabric) ||
            Text.TrimStartAndEnd().ParseIntoArray(Parameters,TEXT("|"),false)!=5) return false;
        float* Values[]={&Density,&Bend,&Warp,&Weft,&Bias};
        for (int32 I=0; I<5; ++I)
            if (!LexTryParseString(*Values[I],*Parameters[I]) || !FMath::IsFinite(*Values[I]) || *Values[I]<=0) return false;
        if (Bend>1.f) return false;
    }
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(Root/TEXT("support.bin"))));
    if (!In) return false;
    int32 H[4]={};
    In->Serialize(H,sizeof(H));
    if (In->IsError() || H[0]!=0x314b5357 || H[1]!=N || H[2]<3 || H[2]>B ||
        H[3]<3 || H[3]>1500000 || H[3]%3 || In->TotalSize()!=16+5*N+4*(H[2]+H[3])) return false;
    Pinned.SetNumUninitialized(N);
    Weight.SetNumUninitialized(N);
    SkinIds.SetNumUninitialized(H[2]);
    Faces.SetNumUninitialized(H[3]);
    In->Serialize(Pinned.GetData(),N);
    In->Serialize(Weight.GetData(),4*N);
    In->Serialize(SkinIds.GetData(),4*H[2]);
    In->Serialize(Faces.GetData(),4*H[3]);
    if (In->IsError() || !In->AtEnd()) return false;
    for (int32 I:SkinIds) if (I<0 || I>=B) return false;
    for (uint32 I:Faces) if (I>=uint32(SkinIds.Num())) return false;
    for (int32 I=0;I<N;++I)
        if (Pinned[I]>1 || !(Weight[I]>=0 && Weight[I]<=1) || (Pinned[I] && Weight[I]!=0)) return false;
    return Pinned.Contains(1) && Pinned.Contains(0);
}

struct FSurfaceSolve
{
    struct FLayout
    {
        TArray<FVector3f> Positions,Normals;
        TArray<uint32> Indices,PatternIndices,PatternToWeldedIndices;
        TArray<FVector2f> PatternPositions;
        TArray<FClothVertBoneData> BoneData;
    };
#include "FabricWeights.inl"
    FFabricMesh Mesh;
    Chaos::FClothingSimulationConfig Config;
    TUniquePtr<Chaos::FClothingSimulationCloth> Cloth;
    TUniquePtr<Chaos::FClothingSimulationSolver> Solver;
    int32 Range=INDEX_NONE;
    const bool Eight=FParse::Param(FCommandLine::Get(),TEXT("TRPSkirtEight"));
    float AnchorError=0, ColliderError=0, PreviousError=0;
    double Milliseconds=0;
    TArray<FVector3f> Pose;
    ~FSurfaceSolve()
    {
        if (Solver) Solver->RemoveCloth(Cloth.Get());
    }

    static FVector3f Cm(const FVector3f& P) { return FVector3f(P.Y,P.X,P.Z)*100.f; }
    static FVector3f Metres(const FVector3f& P) { return FVector3f(P.Y,P.X,P.Z)*.01f; }

    bool Init(const FSurfaceChaos& Map,const FRecordedPart& G,const FString& Output)
    {
        const int32 N=Map.Pinned.Num(),B=Pose.Num()-N;
        auto& L=Mesh.L;
        struct FInput
        {
            TArray<FVector3f> Cloth,Body;
            TArray<uint32> BodyFaces;
            TArray<int32> Parents;
        } Input;
        int32 Dynamic=0;
        for (int32 I=0;I<N;++I)
        {
            Input.Cloth.Add(Cm(Pose[B+I]));
            Mesh.Limits.Add(Map.Pinned[I]?0.f:250.f);
            Dynamic+=!Map.Pinned[I];
            auto& Bone=L.BoneData.AddDefaulted_GetRef();
            Bone.NumInfluences=1;
            Bone.BoneIndices[0]=0;
            Bone.BoneWeights[0]=1;
        }
        L.Positions=Input.Cloth;
        L.Normals.Init(FVector3f::ZeroVector,N);
        double Area=0,Spatial=0;
        for (int32 I=0;I<G.Indices.Num();I+=3)
        {
            for (int32 J=I;J<I+3;++J)
            {
                const int32 K=G.Indices[J];
                L.Indices.Add(G.Weld[K]);
                L.PatternToWeldedIndices.Add(G.Weld[K]);
                L.PatternIndices.Add(J);
                L.PatternPositions.Add(G.RestUV[K]*100.f);
            }
            const auto* Id=L.Indices.GetData()+I;
            const auto* UV=L.PatternPositions.GetData()+I;
            const auto U=UV[1]-UV[0],V=UV[2]-UV[0];
            Area+=FMath::Abs(U.X*V.Y-U.Y*V.X);
            const auto Normal=(L.Positions[Id[2]]-L.Positions[Id[0]])^(L.Positions[Id[1]]-L.Positions[Id[0]]);
            Spatial+=Normal.Size();
            for (int32 K=0;K<3;++K) L.Normals[Id[K]]+=Normal;
        }
        if (!(Spatial>0 && Area>0)) return false;
        for (auto& Normal:L.Normals) Normal.Normalize();
        Input.BodyFaces=Map.Faces;
        for (int32 I:Map.SkinIds) Input.Body.Add(Cm(Pose[I]));
        TRPGarment::AttachBody(Mesh,Input);
        // The pattern supplies the density. Chaos stiffness is a per-fabric approximation.
        TRPGarment::FMaterial Fabric{Map.Density,Map.Bend,Map.Damping,Map.Thickness,Map.Friction,Map.Warp,Map.Weft,Map.Bias,.1f};
        if (FParse::Param(FCommandLine::Get(),TEXT("TRPSkirtSoft"))) Fabric.Bend=.35f;
        TRPGarment::Setup(Config,Mesh,Eight?TEXT("eight"):TEXT("substeps"),1.f,Area/Spatial,Fabric);
        if (!Map.FabricData.IsEmpty())
        {
            auto Collection=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
            Chaos::Softs::FCollectionPropertyMutableFacade Props(Collection);
            FMemoryReader Reader(Map.FabricData);
            if (!Mesh.ReadFabric(&Reader,Props,Area/Spatial)) return false;
            Config.Initialize({Collection},true);
        }
        Cloth=MakeUnique<Chaos::FClothingSimulationCloth>(&Config,&Mesh,TArray<Chaos::FClothingSimulationCollider*>(),0);
        Solver=MakeUnique<Chaos::FClothingSimulationSolver>(&Config,false);
        Solver->SetGravity(Chaos::TVec3<float>(0,0,-981));
        Solver->AddCloth(Cloth.Get());
        Solver->Update(0);
        Range=Cloth->GetParticleRangeId(Solver.Get());
        if (Range==INDEX_NONE || Cloth->GetNumActiveDynamicParticles()!=Dynamic) return false;
        const auto& Rules=Solver->GetClothConstraints(Range);
        if (!Rules.GetXAnisoSpringConstraints() || !Rules.GetSelfCollisionConstraints()) return false;
        auto Inv=Solver->GetParticleInvMassesView(Range);
        if (Inv.Num()!=N+Map.SkinIds.Num()) return false;
        for (int32 I=0;I<Inv.Num();++I)
            if ((Inv[I]>0)!=(I<N && !Map.Pinned[I])) return false;
#if WITH_EDITOR
        if (!Output.IsEmpty())
        {
            const auto& Edge=Rules.GetXAnisoSpringConstraints()->GetEdgeConstraints();
            const auto& Rest=Edge.*GTRPSkirtRest;
            const auto& Ids=Edge.GetConstraints();
            FString Csv=TEXT("a,b,rest_cm\n");
            for (int32 I=0;I<Rest.Num();++I)
                Csv+=FString::Printf(TEXT("%d,%d,%.9g\n"),Ids[I][0],Ids[I][1],Rest[I]);
            if (!FFileHelper::SaveStringToFile(Csv,*Output,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        }
#endif
        return true;
    }

    bool Advance(const FSurfaceChaos& Map,int32 BodyCount,FVector3f* Result)
    {
        const double Start=FPlatformTime::Seconds();
        auto& Y=Mesh.L.Positions;
        const int32 N=Map.Pinned.Num();
        auto Before=Solver->GetParticleXsView(Range);
        // Never copy the Vellum free area to the solver after initialization.
        for (int32 I=0;I<N;++I) if (Map.Pinned[I]) Y[I]=Cm(Pose[BodyCount+I]);
        for (int32 I=0;I<Map.SkinIds.Num();++I)
        {
            Y[N+I]=Cm(Pose[Map.SkinIds[I]]);
            PreviousError=FMath::Max(PreviousError,(Before[N+I]-Y[N+I]).Size());
        }
        Solver->Update(1.f/60);
        if (Solver->GetNumUsedSubsteps()!=(Eight?8:4) || Solver->GetNumUsedIterations()!=4) return false;
        auto X=Solver->GetParticleXsView(Range);
        for (int32 I=0;I<X.Num();++I)
        {
            if (X[I].ContainsNaN() || X[I].SizeSquared()>1.e6f) return false;
            if (I>=N) ColliderError=FMath::Max(ColliderError,(X[I]-Y[I]).Size());
            else if (Map.Pinned[I]) AnchorError=FMath::Max(AnchorError,(X[I]-Y[I]).Size());
            if (I<N) Result[I]=Metres(X[I]);
        }
        Milliseconds+=(FPlatformTime::Seconds()-Start)*1.e3;
        return AnchorError<.001f && ColliderError<.001f;
    }
};

// V12 uses the same solver with current anchors instead of a file-backed trajectory.
bool FSurfaceChaos::Step(const FRecordedPart& Pattern,const TArray<FVector3f>& Skin,TArray<FVector3f>& Guide,float Blend)
{
    if (Pinned.Num()!=Guide.Num() || Pinned.IsEmpty()) return false;
    const bool First=!Active;
    if (First) Active=MakeShared<FSurfaceSolve>();
    Active->Pose.Reset();
    Active->Pose.Append(Skin);
    Active->Pose.Append(Guide);
    if (First && !Active->Init(*this,Pattern,FString())) return false;
    Cache.SetNumUninitialized(Guide.Num());
    if (!Active->Advance(*this,Skin.Num(),Cache.GetData())) return false;
    for (int32 I=0;I<Guide.Num();++I)
        if (!Pinned[I]) Guide[I]=FMath::Lerp(Guide[I],Cache[I],Blend*Weight[I]);
    return true;
}

bool FSurfaceChaos::Prepare(FSurfacePlayback& P,int32 Target)
{
    const auto& C=P.Current();
    const int32 B=P.Parts[0].Raw.Num(),N=Pinned.Num();
    if (Clip!=P.Clip)
    {
        Active.Reset();
        Clip=P.Clip;
        Ready=0;
        Cache.Reset();
    }
    if (!Active)
    {
        Active=MakeShared<FSurfaceSolve>();
        Active->Pose.SetNumUninitialized(B+N);
    }
    while (Ready<=Target)
    {
        P.Stream->Seek(C.Offset+P.Stride*Ready);
        P.Stream->Serialize(Active->Pose.GetData(),P.Stride);
        if (P.Stream->IsError()) return false;
        for (const auto& V:Active->Pose) if (V.ContainsNaN()) return false;
        if (Ready==0)
        {
            const FString Path=P.ExportDir.IsEmpty()?FString():P.ExportDir/(C.Key+TEXT("_rest.csv"));
            if (!Active->Init(*this,P.Parts[1],Path)) return false;
            Cache.Append(Active->Pose.GetData()+B,N);
        }
        else
        {
            const int32 Offset=Cache.AddUninitialized(N);
            if (P.Mode==3) FMemory::Memcpy(Cache.GetData()+Offset,Cache.GetData(),N*sizeof(FVector3f));
            else if (!Active->Advance(*this,B,Cache.GetData()+Offset)) return false;
        }
        ++Ready;
    }
    return true;
}

bool FSurfaceChaos::Apply(FSurfacePlayback& P)
{
    if (!Prepare(P,P.Frame)) return false;
    const auto& C=P.Current();
    const int32 N=Pinned.Num();
    auto& Raw=P.Parts[1].Raw;
    for (int32 I=0;I<N;++I)
    {
        if (Pinned[I]) continue;
        const auto& Sim=Cache[P.Frame*N+I];
        Raw[I]=P.Mode==2 && Weight[I]<1.f?FMath::Lerp(Raw[I],Sim,Weight[I]):Sim;
    }
    if (!P.ExportDir.IsEmpty() && P.Frame+1==C.Count)
    {
        UE_LOG(LogTemp,Display,TEXT("TRP_SKIRT %s n=%d proxy=%d pin_cm=%.8g body_cm=%.8g previous_cm=%.8g solve_ms=%.3f"),
            *C.Key,Ready,SkinIds.Num(),Active->AnchorError,Active->ColliderError,Active->PreviousError,Active->Milliseconds);
    }
    return true;
}
}
