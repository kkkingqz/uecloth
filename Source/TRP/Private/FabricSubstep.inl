// Editor-only probe for UE 5.9. The test owns the entire solver for one trial.
// Its rules die with that solver. Do not install these on a shared game solver.
struct FSubstepProbe
{
    using FParticles=Chaos::Softs::FSolverParticlesRange;
    FFoldTrace Fold;
    FStrainLaw Law;
    double ImpulseX=0,ImpulseZ=0;
    FContactTiming Timing;
    int32 N=0,Sub=0,Iter=0,Budget=0;
    int32 Calls=0,Forces=0,LimitPasses=0;
    float Force=0,Stretch=1,Elapsed=0;
    bool ContactFirst=false,Guard=false,AtEnd=false;
    TArray<V> Work,Stages,Reaction;
    TArray<V> CuffInput;
    TArray<double> CuffLoad,CuffRadius;
    TConstArrayView<float> Weights;
    TConstArrayView<FLimit> Rules;

    // In the shear fixture the last row slides as one rigid, massless
    // handle. Preserve the row's mass-weighted X displacement. The rest
    // of the panel and all non-fixture experiments use stock constraints.
    TConstArrayView<V> Rail;
    bool bPlanar=false;
    // 01.5 only. Ideal frictionless boundaries, projected on vertices.
    // Mode 1 twists the pinned edge in Trial. 2 and 3 use these bounds.
    int32 Fixture=0;
    V Origin=V::ZeroVector;
    void Confine(FParticles& P) const
    {
        for (int32 J=0;J<N;++J) if (P.InvM(J)>0)
        {
            auto& X=P.P(J);
            if (Fixture==2) X.Y=FMath::Clamp(X.Y,Origin.Y-2.5f,Origin.Y+2.5f);
            else
            {
                const V Center(X.X,Origin.Y+12.f,Origin.Z-4.f);
                V R=X-Center;
                if (R.SizeSquared()<16.f)
                    X=Center+4.f*(R.Normalize()?R:V(0,0,1));
            }
        }
    }

    bool SetRail(TConstArrayView<V> Start,TConstArrayView<float> Inv)
    {
        int32 First=0;
        while (First<N && !Weights[First]) ++First;
        if (!First || N-First<2 || Start.Num()!=N || Inv.Num()!=N) return false;
        for (int32 J=First;J<N;++J)
            if (Inv[J]<=0 || Weights[J]<=0 || Start[J].Z!=Start[First].Z) return false;
        if (bPlanar) for (const V& P:Start) if (P.Y!=Start[First].Y) return false;
        Rail=Start.Slice(First,N-First);
        return true;
    }

    void Slide(FParticles& Particles) const
    {
        const int32 First=N-Rail.Num();
        double Sum=0,Mass=0;
        for (int32 J=First;J<N;++J)
        {
            const double M=Particles.GetM()[J];
            Sum+=M*(Particles.P(J).X-Rail[J-First].X);
            Mass+=M;
        }
        if (bPlanar) for (int32 J=0;J<First;++J)
            if (Particles.InvM(J)>0) Particles.P(J).Y=Rail[0].Y;
        const V Offset(float(Sum/Mass),0,0);
        for (int32 J=First;J<N;++J) Particles.P(J)=Rail[J-First]+Offset;
    }

    bool Install(Chaos::FClothingSimulationSolver& Solver,int32 Id,int32 InSub,int32 InIter,
                 int32 Mode,float Cap,TConstArrayView<float> InWeights,TConstArrayView<FLimit> InRules)
    {
        if (!GTRPFabricEvolution || Solver.IsLegacySolver()) return false;
        auto* Evolution=Solver.GetClothConstraints(Id).*GTRPFabricEvolution;
        if (!Evolution) return false;
        auto ForcesList=Evolution->GetPBDExternalForceRulesRange(Id);
        auto Post=Evolution->GetPerIterationPostCollisionsPBDConstraintRulesRange(Id);
        // FClothConstraints::CreateForceBasedRules places skinned triangle
        // colliders (empty here) first, followed by the cloth/prism contact.
        const auto& C=Solver.GetClothConstraints(Id);
        if (ForcesList.IsEmpty() || Post.Num()!=2 || !ForcesList.Last() || !Post.Last() ||
            !C.GetSkinnedTriangleCollisionsConstraint() || !C.GetSelfCollisionConstraints() ||
            C.GetRepulsionConstraints() || C.GetSelfCollisionSphereConstraints())
        {
            UE_LOG(LogTemp,Error,TEXT("TRP_FABRIC_RULES forces=%d post=%d"),ForcesList.Num(),Post.Num());
            return false;
        }
        if (Timing.Rings && !C.GetSelfCollisionInit()) return false;
        Timing.Cloth=&C;
        N=InWeights.Num();
        Sub=InSub;
        Iter=InIter;
        Budget=Mode==1?0:12;
        ContactFirst=Mode>=3;
        Guard=Mode==4;
        AtEnd=Mode==5;
        if (Guard) Reaction.SetNumUninitialized(N);
        Stretch=1+Cap;
        Weights=InWeights;
        Rules=InRules;
        Work.SetNumUninitialized(N);
        Stages.SetNumUninitialized(3*N*Sub);
        ForcesList.Last()=[this,Original=MoveTemp(ForcesList.Last())](FParticles& Particles,float Dt)
        {
            Original(Particles,Dt);
            ++Forces;
            Fold.Active=Fold.N && Forces==1 && Fold.Names.IsEmpty();
            Elapsed+=Dt;
            if (Force!=0)
            {
                auto A=Particles.GetAcceleration();
                auto Inv=Particles.GetInvM();
                if (Law.Side)
                {
                    // Equal outward forces on the four sides. Split the
                    // corner quadrature weights between the two endpoints.
                    const int32 Last=Law.Side-1;
                    for (int32 J=0;J<N;++J)
                    {
                        const int32 X=J%Law.Side,Y=J/Law.Side;
                        if ((X==0 || X==Last || Y==0 || Y==Last) && Inv[J]>0)
                        {
                            const float W=(X==0 || X==Last) && (Y==0 || Y==Last) ? .5f : 1.f;
                            const V Delta=(100*Force*W*Inv[J]/Last)*V((X==Last)-(X==0),0,(Y==0)-(Y==Last));
                            const V Old=A[J];
                            A[J]+=Delta;
                            const V Applied=A[J]-Old;
                            if (X==Last) ImpulseX+=double(Applied.X)*Dt/(100.*Inv[J]);
                            if (Y==Last) ImpulseZ-=double(Applied.Z)*Dt/(100.*Inv[J]);
                        }
                    }
                }
                else if (Rail.IsEmpty())
                    for (int32 J=0;J<N;++J) A[J].Z-=100*Force*Weights[J]*Inv[J];
                else
                    for (int32 J=N-Rail.Num();J<N;++J) A[J].X+=100*Force*Weights[J]*Inv[J];
            }
        };
        Post.Last()=[this,Contact=MoveTemp(Post.Last())](FParticles& Particles,float Dt)
        {
            const int32 K=Calls++;
            if (K>=Sub*Iter)
            {
                Contact(Particles,Dt);
                return;
            }
            V* Frame=Stages.GetData()+3*N*(K/Iter);
            const bool Record=(K+1)%Iter==0;
            if (Record && !CuffRadius.IsEmpty()) CuffRadius[K/Iter]=10.*Particles.P(N).X;
            if (Record) for (int32 J=0;J<N;++J) Frame[J]=Particles.P(J);
            auto ApplyContact=[&]()
            {
                Timing.BeforeContact(Particles,K);
                for (int32 J=0;J<CuffInput.Num();++J) CuffInput[J]=Particles.P(J);
                if (!Fold.Active || !(Fold.Mask&FFoldTrace::Contact)) Contact(Particles,Dt);
                // Diagnostic sum of m*dx/dt^2 across contact iterations, in N.
                // Includes friction and any self-contact. Optional support uses the previous frame.
                if (!CuffInput.IsEmpty())
                {
                    const auto Inv=Particles.GetInvM();
                    for (int32 J=0;J<N;++J) if (Inv[J]>0)
                    {
                        const V D=Particles.P(J)-CuffInput[J];
                        const V Radial=V(CuffInput[J].X,CuffInput[J].Y,0).GetSafeNormal();
                        const double Scale=.01/(double(Inv[J])*Dt*Dt);
                        CuffLoad[2*(K/Iter)]+=Scale*(D|Radial);
                        CuffLoad[2*(K/Iter)+1]+=Scale*D.Z;
                    }
                }
                Fold.Capture(Particles,TEXT("contact"));
            };
            if (ContactFirst)
            {
                if (Guard) for (int32 J=0;J<N;++J) Reaction[J]=Particles.P(J);
                ApplyContact();
                if (Guard) for (int32 J=0;J<N;++J) Reaction[J]=Particles.P(J)-Reaction[J];
                if (Record) for (int32 J=0;J<N;++J) Frame[N+J]=Particles.P(J);
            }
            // Same total budget in both schedules. With AtEnd, integer
            // division first counts fully completed substeps only.
            const int32 Begin=AtEnd?Budget*(K/Iter)/Sub:Budget*K/(Sub*Iter);
            const int32 End=AtEnd?Budget*((K+1)/Iter)/Sub:Budget*(K+1)/(Sub*Iter);
            if (End>Begin)
            {
                for (int32 J=0;J<N;++J) Work[J]=Particles.P(J);
                const float* Inv=Particles.GetInvM().GetData();
                LimitPasses+=End-Begin;
                for (int32 P=Begin;P<End;++P)
                {
                    for (int32 J=0;J<Rules.Num();++J)
                        Rules[P%2?Rules.Num()-1-J:J].Project(Work.GetData(),Inv,Stretch,&Law);
                    // One-sided plane through the post-contact position. The
                    // response includes friction, so it is only a normal proxy.
                    if (Guard) for (int32 J=0;J<N;++J)
                    {
                        const V D=Reaction[J];
                        const float Dot=(Work[J]-Particles.P(J))|D;
                        if (Dot<0 && D.SizeSquared()>0) Work[J]-=D*(Dot/D.SizeSquared());
                    }
                }
                for (int32 J=0;J<N;++J) Particles.P(J)=Work[J];
            }
            if (End>Begin) Fold.Capture(Particles,TEXT("limit"));
            if (!ContactFirst)
            {
                if (Record) for (int32 J=0;J<N;++J) Frame[N+J]=Particles.P(J);
                ApplyContact();
            }
            if (!Rail.IsEmpty()) Slide(Particles);
            if (Fixture>=2) Confine(Particles);
            if (Record) for (int32 J=0;J<N;++J) Frame[2*N+J]=Particles.P(J);
        };
        return true;
    }

    void BeginFrame(float Load)
    {
        ++Timing.Frame;
        Calls=Forces=LimitPasses=0;
        for (double& Value:CuffLoad) Value=0;
        Elapsed=0;
        Force=Load;
    }

    bool Save(FArchive& File,float Dt,const V* Result,bool EndOnly)
    {
        if (Forces!=Sub || Calls!=Sub*Iter || !FMath::IsNearlyEqual(Elapsed,Dt,1.e-7f)) return false;
        if (FMemory::Memcmp(Result,Stages.GetData()+Stages.Num()-N,N*sizeof(V))!=0) return false;
        if (EndOnly)
        {
            for (int32 K=0;K<Sub;++K) File.Serialize(Stages.GetData()+(3*K+2)*N,N*sizeof(V));
        }
        else File.Serialize(Stages.GetData(),Stages.Num()*sizeof(V));
        return !File.IsError();
    }
};
