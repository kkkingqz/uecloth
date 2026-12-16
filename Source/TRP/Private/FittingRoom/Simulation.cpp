#include "Misc/FileHelper.h"
#include "Room.h"
#include "TissueOscillator.h"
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
    bool IsStatic=false;
    TArray<FVector3f> Velocity;
    TRPGarment::TMesh<FPattern> Mesh;
    HybridCloth::FMotionLayer Tissue;
    TArray<float> Caps, Depth;
    FTissueOscillator Oscillator;
    void Kick(FVector3d Axis) override {Oscillator.Pulse=Axis;}
    TArray<int32> Ids;
    TArray<FVector3f> Targets,GripOrigin;
    TArray<int32> RearEdge;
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
#include "WaistBinding.inl"
#include "StageInputs.inl"
    bool Init(const FCatalog& Catalog,const FString& Path,const FString& Avatar,const FParameters& P)
    {
        if (Catalog.Grid()) return Map(Path,Avatar);
        if (Catalog.Mode==TEXT("pose"))
        {
            HybridCloth::FStream Pose;
            int32 H[3];
            if (!Pose.Load(Path+TEXT(".map")) || !Pose.Read(H,3) || H[1]<=0 || H[1]>60000 ||
                !Pose.Take(In.Body,H[1]) || !ReadDisplay(Avatar+TEXT(".surface"))) return false;
            Body=In.Body;
            for (auto Point:Body)
            {
                if (Point.ContainsNaN()) return false;
                Ground=FMath::Max(Ground,-Point.Z);
            }
            Substeps=0;
            return true;
        }
        HybridCloth::FStream S;
        int32 H[4];
        if (!S.Load(Path+TEXT(".bin")) || !S.Read(H,4)) return false;
        for (int32 I:H) if (I<=0 || I>60000) return false;
        const int32 N=H[0],B=H[1];
        auto& L=Mesh.L;
        if (!S.Take(In.Cloth,N) || !S.Take(In.Body,B) || !S.Take(In.BodyFaces,3*H[2]) ||
            !S.Take(L.Indices,3*H[3]) || !S.Take(L.PatternPositions,3*H[3]) || S.Offset!=S.Data.Num()) return false;
        for (uint32 I:In.BodyFaces) if (I>=uint32(B)) return false;
        for (uint32 I:L.Indices) if (I>=uint32(N)) return false;
        if (!PrepareStage(Catalog,Path,Avatar,N,B)) return false;
        if (Options.PullBack)
        {
            if (Pins || Cloth.Num()!=N) return false;
            for (int32 I=0;I<N;++I)
            {
                const auto X=In.Cloth[I];
                if (X.Y>2 && FMath::Abs(X.X)<11 && FMath::Abs(X.Z-52)<1.2f) Ids.Add(I);
            }
            Pins=Ids.Num();
            if (Pins<4) return false;
            for (int32 I:Ids) Targets.Add(In.Cloth[I]);
            GripOrigin=Cloth;
            TMap<FIntPoint,int32> Edges;
            for (int32 I=0;I<L.Indices.Num();++I)
            {
                int32 A=L.Indices[I], D=L.Indices[I%3==2?I-2:I+1];
                if (A>D) Swap(A,D);
                ++Edges.FindOrAdd(FIntPoint(A,D));
            }
            for (const auto& E:Edges) if (E.Value==1)
                for (int32 I:{E.Key.X,E.Key.Y})
                {
                    const auto X=In.Cloth[I];
                    if (FMath::Abs(X.X)<8 && X.Z<20 && X.Y>0) RearEdge.AddUnique(I);
                }
            if (RearEdge.IsEmpty()) return false;
        }
        for (auto X:Velocity) if (X.ContainsNaN()) return false;
        for (auto X:Targets) if (X.ContainsNaN()) return false;
        for (auto X:Cloth) if (X.ContainsNaN()) return false;
        for (auto X:Body) if (X.ContainsNaN()) return false;
        for (float X:Depth) if (!FMath::IsFinite(X)) return false;
        for (auto X:In.Body) Ground=FMath::Max(Ground,-X.Z);
        if (Options.Response==0)
        {
            Body=In.Body;
            Depth.Init(0,B);
            Tissue.BandMode=0;
        }
        else if (Options.Response==1 && !IsStatic)
        {
            // A cached T2 pose can contain outward displacement. Remove it for compression alone.
            auto& R=*Tissue.Contact.T1;
            R.Prepare(In.Body.GetData(),true);
            for (int32 I:R.Active) if (Depth[I]<0) { Depth[I]=0; Body[I]=In.Body[I]; }
        }
        Tissue.Contact.T1->Depth=Depth;
        Caps=Tissue.Contact.In.Cap;
        if (!IsStatic)
        {
            Oscillator.Bind(Tissue.Data);
            Tissue.VisualMotion=[this](int32 T,TissueKinematics::EMode Mode,const float* Load)
            {
                Oscillator.Step(Tissue.Data,T,Mode,Load,Tissue.Base,Tissue.Movement.Q,Tissue.Delta,*this);
            };
        }
        Tune(P);

        if (Kind==TEXT("bare") || Kind==TEXT("band") || Kind==TEXT("slide"))
        {
            Cloth.Reset();
            Substeps=0;
            return true;
        }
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
        // Reproduce the original 8.3 density and the mass correction of 8.4–9.
        TRPGarment::Setup(Config,Mesh,Substeps==2?TEXT("base"):Substeps==8?TEXT("eight"):TEXT("substeps"),
                          1,Substeps==2?1.f:float(Flat/Spatial),M);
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
        // 8.7 checkpoints include velocity. Other fixtures start at rest.
        FMemory::Memcpy(L.Positions.GetData()+N,Body.GetData(),B*sizeof(FVector3f));
        FMemory::Memcpy(X.GetData(),Cloth.GetData(),N*sizeof(FVector3f));
        FMemory::Memcpy(X.GetData()+N,Body.GetData(),B*sizeof(FVector3f));
        FMemory::Memzero(Solver->GetParticleVsView(Range).GetData(),(N+B)*sizeof(FVector3f));
        if (Velocity.Num()) FMemory::Memcpy(Solver->GetParticleVsView(Range).GetData(),Velocity.GetData(),12*N);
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
        if (!Tissue.Contact.T1) return;
        auto& R=*Tissue.Contact.T1;
        R.PressureScale=P.V[Pressure];
        R.Attack=P.V[Attack];
        R.Recovery=P.V[Recovery];
        R.ReturnFraction=Options.Response>=2?P.V[Volume]:0;
        for (int32 I:R.Active) Tissue.Contact.In.Cap[I]=Caps[I]*P.V[Cap];
        Oscillator.Parameters=P;
    }
    bool Step(int32 Sample) override
    {
        const double Start=FPlatformTime::Seconds();
        const int32 N=Cloth.Num();
        if (!Tissue.Contact.T1) return false;
        auto& Y=Mesh.L.Positions;
        FVector3f* Target=N?Y.GetData()+N:Body.GetData();
        float Signals[4*TissueKinematics::Count];
        if (IsStatic) StaticStep(Sample,Target);
        else
        {
            using E=TissueKinematics::EMode;
            const E Modes[]={E::Full,E::Gravity,E::Inertia,E::Full};
            const TArray<FVector3f> Unloaded;
            Tissue.Step(Sample,Options.Response?Cloth:Unloaded,Target,Depth.GetData(),Signals,
                        Options.Coupled,Modes[Options.Kinematics]);
            if (Tissue.VisualMotion && Options.Response && (N || Tissue.BandMode))
                Oscillator.LimitContact(Tissue.Base,Target,Depth,Tissue.Contact.T1->Depth);
            static_assert(UE_ARRAY_COUNT(ZoneCm)==TissueKinematics::Count);
            for (int32 J=0;J<TissueKinematics::Count;++J) ZoneCm[J]=Tissue.Movement.Q[J];
            TravelMm=0;
            for (auto D:Tissue.Delta) TravelMm=FMath::Max(TravelMm,D.Size()*10);
        }
        if (!N || Removed)
        {
            for (int32 I=0;I<Body.Num();++I) if (Target[I].ContainsNaN()) return false;
            if (N) FMemory::Memcpy(Body.GetData(),Target,12*Body.Num());
            Measure();
            StepMs=1000*(FPlatformTime::Seconds()-Start);
            return true;
        }
        if (Options.PullBack)
        {
            if (Sample!=300 || PullStep>=420) return false;
            constexpr float Heights[]={0,50,100,200,300};
            const int32 Phase=FMath::Max(0,PullStep-60)/90;
            const float U=PullStep<60?0:FMath::Min(1.f,((PullStep-60)%90+1)/60.f);
            GripMm=Drive?FMath::Lerp(Heights[Phase],Heights[Phase+1],U*U*(3-2*U)):0;
            for (int32 J=0;J<Pins;++J) Targets[J]=GripOrigin[Ids[J]]+FVector3f(0,0,GripMm*.1f);
        }
        for (int32 J=0;J<Pins;++J)
            Y[Ids[J]]=Waist.Num()?WaistTarget(J):Targets[Options.PullBack?J:Pins*Sample+J];
        for (int32 I=N;I<Y.Num();++I) if (Y[I].ContainsNaN()) return false;
        Solver->Update(1.f/60);
        if (Solver->GetNumUsedIterations()!=4 || Solver->GetNumUsedSubsteps()!=Substeps) return false;
        auto X=Solver->GetParticleXsView(Range);
        if ((IsStatic || Options.Fresh) && Sample<30)
        {
            const float U=Sample/30.f, Hold=1.f-U*U*(3.f-2.f*U);
            auto V=Solver->GetParticleVsView(Range);
            for (int32 J=0;J<N;++J)
            {
                X[J]=FMath::Lerp(X[J],In.Cloth[J],Hold);
                V[J]*=1.f-Hold;
            }
        }
        for (int32 I=0;I<N;++I)
            if (X[I].ContainsNaN() || (X[I]-In.Cloth[I]).SizeSquared()>40000) return false;
        for (int32 J:Ids) if ((X[J]-Y[J]).Size()>.0001f) return false;
        FMemory::Memcpy(Body.GetData(),Y.GetData()+N,Body.Num()*sizeof(FVector3f));
        FMemory::Memcpy(Cloth.GetData(),X.GetData(),N*sizeof(FVector3f));
        if (Options.PullBack)
        {
            ++PullStep;
            RearMm=0;
            for (int32 I:RearEdge) RearMm+=Cloth[I].Z-GripOrigin[I].Z;
            RearMm*=10.f/RearEdge.Num();
        }
        Measure();
        StepMs=1000*(FPlatformTime::Seconds()-Start);
        return true;
    }
};

#include "OscillationCheck.inl"
#include "GarmentChecks.inl"

TUniquePtr<FSimulation> FSimulation::Create(const FCatalog& Data,int32 Index,const FParameters& P,FOptions Settings)
{
    auto Sim=MakeUnique<FChaosFit>();
    const auto& Pair=Data.Pairs[Index];
    Sim->Options=Settings;
    if (Data.FreshOnly()) Sim->Options.Fresh=true;
    Sim->Kind=Data.Garments[Pair.Garment].Key;
    if (!Sim->Init(Data,Data.Root/Pair.File,Data.Root/Data.Bodies[Pair.Body].Key,P)) return {};
    for (auto X:Sim->In.Body) Sim->Height=FMath::Max(Sim->Height,Sim->Ground+X.Z);
    return Sim;
}
}
