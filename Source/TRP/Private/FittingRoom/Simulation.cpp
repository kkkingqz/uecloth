#include "Room.h"
#include "Garment/PatternCloth.h"
#include "Garment/TissueLayer.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"

namespace TRPRoom
{
// Only the welded mesh and its 2D corner coordinates are needed in the game.
struct FPattern
{
    TArray<FVector3f> Positions, Normals;
    TArray<uint32> Indices, PatternIndices, PatternToWeldedIndices;
    TArray<FVector2f> PatternPositions;
    TArray<FClothVertBoneData> BoneData;
};
struct FGeometry
{
    TArray<FVector3f> Body, Cloth;
    TArray<uint32> BodyFaces;
    TArray<int32> Parents;
};
struct FChaosFit final : FSimulation
{
    FGeometry In;
    TRPGarment::TMesh<FPattern> Mesh;
    HybridCloth::FMotionLayer Tissue;
    TArray<float> Caps, Depth;
    TissueKinematics::FZone Zones[TissueKinematics::Count];
    TArray<int32> Ids;
    TArray<FVector3f> Targets;
    Chaos::FClothingSimulationConfig Config;
    TUniquePtr<Chaos::FClothingSimulationCloth> Fabric;
    TUniquePtr<Chaos::FClothingSimulationSolver> Solver;
    int32 Range=INDEX_NONE;
    ~FChaosFit() override
    {
        if (Solver) Solver->RemoveCloth(Fabric.Get());
    }
    bool ReadDisplay(const FString& Path)
    {
        HybridCloth::FStream S;
        int32 H[3];
        if (!S.Load(Path) || !S.Read(H,3) || H[0]!=In.Body.Num() ||
            H[1]<0 || H[1]>500000 || H[2]<=0 || H[2]>1000000 || !S.Take(Links,H[1])) return false;
        int32 Count=H[0];
        for (auto L:Links)
        {
            if (L.ContainsNaN() || L.X<0 || L.X>=Count || L.Y<0 || L.Y>=Count || L.Z<0 || L.Z>1) return false;
            ++Count;
        }
        for (int32 I=0;I<H[2];++I)
        {
            int32 T[4];
            if (!S.Read(T,4) || uint32(T[3])>=4) return false;
            for (int32 J=0;J<3;++J)
            {
                if (T[J]<0 || T[J]>=Count) return false;
                Surface[T[3]].Add(T[J]);
            }
        }
        return S.Offset==S.Data.Num();
    }
    bool Init(const FString& Path,const FString& Avatar,const FParameters& P)
    {
        HybridCloth::FStream S,Rest;
        int32 H[4];
        if (!S.Load(Path+TEXT(".bin")) || !S.Read(H,4)) return false;
        for (int32 I:H) if (I<=0 || I>60000) return false;
        const int32 N=H[0],B=H[1];
        auto& L=Mesh.L;
        if (!S.Take(In.Cloth,N) || !S.Take(In.Body,B) || !S.Take(In.BodyFaces,3*H[2]) ||
            !S.Take(L.Indices,3*H[3]) || !S.Take(L.PatternPositions,3*H[3]) || S.Offset!=S.Data.Num()) return false;
        for (uint32 I:In.BodyFaces) if (I>=uint32(B)) return false;
        for (uint32 I:L.Indices) if (I>=uint32(N)) return false;
        if (!ReadDisplay(Avatar+TEXT(".surface")) ||
            !Tissue.Load(Path,N,In.Body,0,Avatar+TEXT(".input"))) return false;
        if (!Rest.Load(Path+TEXT(".start")) || !Rest.Read(&Pins,1) || Pins<=0 || Pins>=N ||
            !Rest.Take(Ids,Pins) || !Rest.Take(Targets,Pins*Tissue.Data.Steps) ||
            !Rest.Take(Cloth,N) || !Rest.Take(Depth,B) || !Rest.Take(Body,B) || Rest.Offset!=Rest.Data.Num()) return false;
        for (auto X:Targets) if (X.ContainsNaN()) return false;
        for (auto X:Cloth) if (X.ContainsNaN()) return false;
        for (auto X:Body) if (X.ContainsNaN()) return false;
        for (float X:Depth) if (!FMath::IsFinite(X)) return false;
        for (auto X:In.Body) Ground=FMath::Max(Ground,-X.Z);
        Tissue.Contact.T1->Depth=Depth;
        Caps=Tissue.Contact.In.Cap;
        for (int32 J=0;J<TissueKinematics::Count;++J) Zones[J]=Tissue.Data.Zones[J];
        Tune(P);

        L.PatternToWeldedIndices=L.Indices;
        L.Positions=In.Cloth;
        L.Normals.Init(FVector3f::ZeroVector,N);
        Mesh.Limits.Init(150.f,N);
        for (int32 I=0;I<N;++I)
        {
            auto& Bone=L.BoneData.AddDefaulted_GetRef();
            Bone.NumInfluences=1;
            Bone.BoneIndices[0]=0;
            Bone.BoneWeights[0]=1;
        }
        for (int32 J=0;J<Pins;++J)
        {
            int32 I=Ids[J];
            if (!In.Cloth.IsValidIndex(I) || !Mesh.Limits[I] || (Targets[J]-In.Cloth[I]).Size()>.0001f) return false;
            Mesh.Limits[I]=0;
        }
        double Flat=0,Spatial=0;
        for (int32 I=0;I<L.Indices.Num();I+=3)
        {
            const uint32* T=L.Indices.GetData()+I;
            const auto Normal=(In.Cloth[T[2]]-In.Cloth[T[0]])^(In.Cloth[T[1]]-In.Cloth[T[0]]);
            const auto* UV=L.PatternPositions.GetData()+I;
            const auto U=UV[1]-UV[0],V=UV[2]-UV[0];
            Flat+=FMath::Abs(U.X*V.Y-U.Y*V.X);
            Spatial+=Normal.Size();
            for (int32 J=0;J<3;++J)
            {
                L.Normals[T[J]]+=Normal;
                L.PatternIndices.Add(I+J);
                // Undo the solver's clockwise winding. Display reflects X.
                Outer.Add(T[2-J]);
            }
        }
        if (!(Flat>0 && Spatial>0)) return false;
        for (auto& Normal:L.Normals) Normal.Normalize();
        TRPGarment::AttachBody(Mesh,In);
        const auto& V=P.V;
        TRPGarment::FMaterial M{V[Density]/1000,V[Bend],V[Damping],V[Thickness]/10,V[Friction],
                                V[Warp],V[Weft],V[Bias],V[SpringDamping]};
        TRPGarment::Setup(Config,Mesh,TEXT("substeps"),1,float(Flat/Spatial),M);
        Fabric=MakeUnique<Chaos::FClothingSimulationCloth>(&Config,&Mesh,TArray<Chaos::FClothingSimulationCollider*>(),0);
        Solver=MakeUnique<Chaos::FClothingSimulationSolver>(&Config,false);
        Solver->SetGravity(Chaos::TVec3<float>(0,0,-981));
        Solver->AddCloth(Fabric.Get());
        Solver->Update(0);
        Range=Fabric->GetParticleRangeId(Solver.Get());
        if (Range==INDEX_NONE || Fabric->GetNumActiveDynamicParticles()!=N-Pins) return false;
        const auto& Rules=Solver->GetClothConstraints(Range);
        if (!Rules.GetXAnisoSpringConstraints() || !Rules.GetSelfCollisionConstraints()) return false;
        auto X=Solver->GetParticleXsView(Range);
        auto Inv=Solver->GetParticleInvMassesView(Range);
        if (X.Num()!=N+B) return false;
        for (int32 I=0;I<N;++I)
        {
            if ((Inv[I]>0)!=(Mesh.Limits[I]>0)) return false;
            if (Inv[I]>0) Mass+=1000.f/Inv[I];
        }
        // Start from settled positions with zero velocity, never a recorded motion.
        FMemory::Memcpy(L.Positions.GetData()+N,Body.GetData(),B*sizeof(FVector3f));
        FMemory::Memcpy(X.GetData(),Cloth.GetData(),N*sizeof(FVector3f));
        FMemory::Memcpy(X.GetData()+N,Body.GetData(),B*sizeof(FVector3f));
        FMemory::Memzero(Solver->GetParticleVsView(Range).GetData(),(N+B)*sizeof(FVector3f));
        Measure();
        return true;
    }
    void Measure()
    {
        DepthMm=RiseMm=0;
        for (float Z:Depth)
        {
            DepthMm=FMath::Max(DepthMm,Z*10);
            RiseMm=FMath::Max(RiseMm,-Z*10);
        }
    }
    void Tune(const FParameters& P) override
    {
        auto& R=*Tissue.Contact.T1;
        R.PressureScale=P.V[Pressure];
        R.Attack=P.V[Attack];
        R.Recovery=P.V[Recovery];
        R.ReturnFraction=P.V[Volume];
        for (int32 I:R.Active) Tissue.Contact.In.Cap[I]=Caps[I]*P.V[Cap];
        for (int32 I=0;I<TissueKinematics::Count;++I)
        {
            auto& Z=Tissue.Data.Zones[I];
            Z=Zones[I];
            Z.Gain*=P.V[Gain];
            Z.Hz*=P.V[Frequency];
            Z.Damping*=P.V[Drag];
            Z.Limit*=P.V[Travel];
        }
    }
    bool Step(int32 Sample) override
    {
        const double Start=FPlatformTime::Seconds();
        const int32 N=Cloth.Num();
        auto& Y=Mesh.L.Positions;
        float Signals[4*TissueKinematics::Count];
        Tissue.Step(Sample,Cloth,Y.GetData()+N,Depth.GetData(),Signals);
        for (int32 J=0;J<Pins;++J) Y[Ids[J]]=Targets[Pins*Sample+J];
        for (int32 I=N;I<Y.Num();++I) if (Y[I].ContainsNaN()) return false;
        Solver->Update(1.f/60);
        if (Solver->GetNumUsedIterations()!=4 || Solver->GetNumUsedSubsteps()!=4) return false;
        const auto X=Solver->GetParticleXsView(Range);
        for (int32 I=0;I<N;++I)
            if (X[I].ContainsNaN() || (X[I]-In.Cloth[I]).SizeSquared()>40000) return false;
        for (int32 J:Ids) if ((X[J]-Y[J]).Size()>.0001f) return false;
        FMemory::Memcpy(Body.GetData(),Y.GetData()+N,Body.Num()*sizeof(FVector3f));
        FMemory::Memcpy(Cloth.GetData(),X.GetData(),N*sizeof(FVector3f));
        Measure();
        StepMs=1000*(FPlatformTime::Seconds()-Start);
        return true;
    }
};

TUniquePtr<FSimulation> FSimulation::Create(const FCatalog& Data,int32 Index,const FParameters& P)
{
    auto Sim=MakeUnique<FChaosFit>();
    const auto& Pair=Data.Pairs[Index];
    if (!Sim->Init(Data.Root/Pair.File,Data.Root/Data.Bodies[Pair.Body].Key,P)) return {};
    return Sim;
}
}
