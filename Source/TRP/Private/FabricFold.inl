// Optional editor-only trace. The omission mask applies ONLY to substep 1
// of frame 1. Never substitute this trial for an intact simulation.
struct FFoldTrace
{
    using FParticles=Chaos::Softs::FSolverParticlesRange;
    enum { Edge=1, Axial=2, Bend=4, Contact=8 };
    int32 N=0,Mask=0;
    bool Active=false;
    TArray<V> Positions;
    TArray<FString> Names;

    void Capture(FParticles& P,const TCHAR* Name)
    {
        if (!Active) return;
        Names.Emplace(Name);
        for (int32 J=0;J<N;++J) Positions.Add(P.P(J));
    }

    bool Install(const FString& Path,Chaos::FClothingSimulationSolver& Solver,int32 Id,int32 Count)
    {
        const FString File=Path+TEXT(".fold");
        if (!IFileManager::Get().FileExists(*File)) return true;
        TUniquePtr<FArchive> Data(IFileManager::Get().CreateFileReader(*File));
        if (!Data) return false;
        *Data<<Mask;
        if (Mask<0 || Mask>15 || Data->IsError()) return false;
        N=Count;
        if (!Data->AtEnd())
        {
            if (Data->TotalSize()-Data->Tell()!=N*int64(sizeof(V))) return false;
            // Only move free particles after rest angles and masses are set.
            TArray<V> Start;
            Start.SetNumUninitialized(N);
            Data->Serialize(Start.GetData(),N*sizeof(V));
            if (Data->IsError()) return false;
            auto X=Solver.GetParticleXsView(Id);
            auto Inv=Solver.GetParticleInvMassesView(Id);
            for (int32 J=0;J<N;++J)
            {
                if (Start[J].ContainsNaN() || (!Inv[J] && Start[J]!=X[J])) return false;
                X[J]=Start[J];
            }
        }
        const auto& C=Solver.GetClothConstraints(Id);
        auto* Evo=C.*GTRPFabricEvolution;
        auto Pre=Evo->GetPreSubstepConstraintRulesRange(Id);
        auto Rules=Evo->GetPerIterationPBDConstraintRulesRange(Id);
        auto Post=Evo->GetPerIterationPostCollisionsPBDConstraintRulesRange(Id);
        // Match the subset of CreateForceBasedRules used by PatternCloth.
        struct FRule { const TCHAR* Name; int32 Skip; };
        TArray<FRule> Order;
        if (C.GetXStretchBiasConstraints()) Order.Add({TEXT("stretch_bias"),0});
        if (C.GetXEdgeSpringConstraints()) Order.Add({TEXT("xedge"),0});
        if (C.GetEdgeSpringConstraints()) Order.Add({TEXT("edge"),0});
        Order.Add({TEXT("aniso_edge"),Edge});
        if (C.GetXBendingSpringConstraints()) Order.Add({TEXT("xbend_spring"),Bend});
        if (C.GetBendingSpringConstraints()) Order.Add({TEXT("bend_spring"),Bend});
        if (C.GetBendingElementConstraints()) Order.Add({TEXT("bend"),Bend});
        if (C.GetXBendingElementConstraints()) Order.Add({TEXT("xbend"),Bend});
        if (C.GetXAnisoBendingElementConstraints()) Order.Add({TEXT("aniso_bend"),Bend});
        if (C.GetXAreaSpringConstraints()) Order.Add({TEXT("xarea"),0});
        if (C.GetAreaSpringConstraints()) Order.Add({TEXT("area"),0});
        Order.Add({TEXT("aniso_axial"),Axial});
        if (C.GetMaximumDistanceConstraints()) Order.Add({TEXT("max_distance"),0});
        if (C.GetBackstopConstraints()) Order.Add({TEXT("backstop"),0});
        if (C.GetAnimDriveConstraints()) Order.Add({TEXT("drive"),0});
        if ((C.GetBackstopConstraints() && C.GetAnimDriveConstraints()) || Rules.Num()!=Order.Num() || !C.GetXAnisoSpringConstraints() ||
            (!C.GetBendingElementConstraints() && !C.GetXBendingElementConstraints()))
        {
            for (FRule Op:Order) UE_LOG(LogTemp,Display,TEXT("TRP_FOLD_OP %s"),Op.Name);
            UE_LOG(LogTemp,Error,TEXT("TRP_FOLD_RULES expected=%d got=%d"),Order.Num(),Rules.Num());
            return false;
        }
        for (auto& Rule:Pre)
        {
            Rule=[this,Fn=MoveTemp(Rule)](FParticles& P,float Dt,Chaos::Softs::ESolverMode Mode)
            {
                Capture(P,TEXT("pre_input"));
                Fn(P,Dt,Mode);
                Capture(P,TEXT("pre_output"));
            };
        }
        for (int32 J=0;J<Order.Num();++J)
        {
            Rules[J]=[this,Fn=MoveTemp(Rules[J]),Op=Order[J],J](FParticles& P,float Dt)
            {
                if (!J) Capture(P,TEXT("iteration"));
                if (!Active || !(Mask&Op.Skip)) Fn(P,Dt);
                Capture(P,Op.Name);
            };
        }
        Post[0]=[this,Fn=MoveTemp(Post[0])](FParticles& P,float Dt)
        {
            Capture(P,TEXT("colliders"));
            Fn(P,Dt);
            Capture(P,TEXT("skinned"));
        };
        return true;
    }

    bool Save(const FString& Prefix)
    {
        if (!N) return true;
        if (Names.IsEmpty() || Positions.Num()!=Names.Num()*N) return false;
        TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(Prefix+TEXT(".ops"))));
        if (!Out) return false;
        Out->Serialize(Positions.GetData(),Positions.Num()*sizeof(V));
        return Out->Close() && FFileHelper::SaveStringToFile(FString::Join(Names,TEXT("\n")),
            *(Prefix+TEXT(".names")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
};
