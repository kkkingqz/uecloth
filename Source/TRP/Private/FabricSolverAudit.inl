// UE 5.9 editor only. Read the live maps after init, not the values requested
// by the sample. This file is included at global scope for the UE accessors.
#define TRP_SPRING_MAPS(Type,Prefix) \
    UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDFlatWeightMap,Prefix##Warp,Type,StiffnessWarp); \
    UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDFlatWeightMap,Prefix##Weft,Type,StiffnessWeft); \
    UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDFlatWeightMap,Prefix##Bias,Type,StiffnessBias); \
    UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDFlatWeightMap,Prefix##Damping,Type,DampingRatio)
TRP_SPRING_MAPS(Chaos::Softs::FXPBDAnisotropicEdgeSpringConstraints,GTRPEdge);
TRP_SPRING_MAPS(Chaos::Softs::FXPBDAnisotropicAxialSpringConstraints,GTRPAxial);
#undef TRP_SPRING_MAPS
UE_DEFINE_PRIVATE_MEMBER_PTR(TArray<float>,GTRPEdgeRest,Chaos::Softs::FPBDSpringConstraintsBase,Dists);
UE_DEFINE_PRIVATE_MEMBER_PTR(TArray<float>,GTRPAxialRest,Chaos::Softs::FPBDAxialSpringConstraintsBase,Dists);
UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDStiffness,GTRPBend,Chaos::Softs::FPBDBendingConstraintsBase,Stiffness);
UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDStiffness,GTRPBuckle,Chaos::Softs::FPBDBendingConstraintsBase,BucklingStiffness);
UE_DEFINE_PRIVATE_MEMBER_PTR(bool,GTRPSkipInit,Chaos::FClothConstraints,bSkipSelfCollisionInit);
UE_DEFINE_PRIVATE_MEMBER_PTR(float,GTRPSelfMu,Chaos::Softs::FPBDCollisionSpringConstraintsBase,FrictionCoefficient);
UE_DEFINE_PRIVATE_MEMBER_PTR(float,GTRPSelfK,Chaos::Softs::FPBDCollisionSpringConstraintsBase,Stiffness);
UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDKinematicTriangleMeshCollisions,GTRPKinematic,Chaos::Softs::FPBDCollisionSpringConstraintsBase,KinematicCollisions);
UE_DEFINE_PRIVATE_MEMBER_PTR(float,GTRPBodyThickness,Chaos::Softs::FPBDKinematicTriangleMeshCollisions,ColliderThickness);
UE_DEFINE_PRIVATE_MEMBER_PTR(float,GTRPBodyK,Chaos::Softs::FPBDKinematicTriangleMeshCollisions,Stiffness);
UE_DEFINE_PRIVATE_MEMBER_PTR(Chaos::Softs::FPBDFlatWeightMap,GTRPBodyMu,Chaos::Softs::FPBDCollisionSpringConstraintsBase,KinematicColliderFrictionCoefficient);

namespace TRPFabric
{
struct FSolverAudit
{
    using FParticles=Chaos::Softs::FSolverParticlesRange;
    const Chaos::FClothConstraints* C=nullptr;
    bool bRail=false,bPlanar=false;
    int32 Fixture=-1;
    int32 TotalFrames=360,N=0,Frame=0,Forces=0,Iterations=0,PostCalls=0,Refresh=0,DynamicMax=0,BodyMax=0;
    float MinDt=0,MaxDt=0;
    double Time=0,DeltaMomentum=0,ForceImpulse=0;
    FString Info,Steps,Mass,Springs,Bends;
    // Optional 01.7 trace. P before the first iteration of every substep.
    TArray<FVector3f> Predicted;

    void Value(const TCHAR* Key,double Number)
    {
        Info+=FString::Printf(TEXT("%s,%.12g\n"),Key,Number);
    }

    using FMap=Chaos::Softs::FPBDFlatWeightMap;
    template<bool Axial,typename T>
    void Snapshot(const T& S,const FMap& W,const FMap& U,const FMap& B,const FMap& D,const TArray<float>& Rest)
    {
        const auto& List=S.GetConstraints();
        for (int32 I=0;I<List.Num();++I)
        {
            const auto& Index=List[I];
            const auto& Mix=S.GetWarpWeftBiasBaseMultipliers()[I];
            int32 Third=-1;
            float Bary=0;
            if constexpr (Axial)
            {
                Third=Index[2];
                Bary=S.GetBarys()[I];
            }
            // UE stores the coefficients in weft, warp, bias order.
            const float K=Mix.X*U.GetValue(I)+Mix.Y*W.GetValue(I)+Mix.Z*B.GetValue(I);
            Springs+=FString::Printf(TEXT("%d,%s,%d,%d,%d,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%d\n"),
                Frame,Axial?TEXT("axial"):TEXT("edge"),Index[0],Index[1],Third,Bary,Rest[I],
                W.GetValue(I),U.GetValue(I),B.GetValue(I),D.GetValue(I),Mix.Y,Mix.X,Mix.Z,K,
                int32(W.HasWeightMap() || U.HasWeightMap() || B.HasWeightMap() || D.HasWeightMap()));
        }
    }

    void Sample(const FParticles& P)
    {
        const auto& A=*C->GetXAnisoSpringConstraints();
        const auto& Edge=A.GetEdgeConstraints();
        const auto& Axial=A.GetAxialConstraints();
        Snapshot<false>(Edge,Edge.*GTRPEdgeWarp,Edge.*GTRPEdgeWeft,Edge.*GTRPEdgeBias,
                        Edge.*GTRPEdgeDamping,Edge.*GTRPEdgeRest);
        Snapshot<true>(Axial,Axial.*GTRPAxialWarp,Axial.*GTRPAxialWeft,Axial.*GTRPAxialBias,
                       Axial.*GTRPAxialDamping,Axial.*GTRPAxialRest);
        const auto& Bend=*C->GetBendingElementConstraints();
        for (int32 J=0;J<Bend.GetConstraints().Num();++J)
        {
            const auto& I=Bend.GetConstraints()[J];
            Bends+=FString::Printf(TEXT("%d,%d,%d,%d,%d,%.9g,%.9g,%.9g\n"),
                Frame,I[0],I[1],I[2],I[3],Bend.GetRestAngles()[J],
                (Bend.*GTRPBend).GetValue(J),(Bend.*GTRPBuckle).GetValue(J));
        }
        if (Frame!=1) return;
        const auto& Self=*C->GetSelfCollisionConstraints();
        const auto& Body=Self.*GTRPKinematic;
        Value(TEXT("self_cm"),Self.GetMaxThickness());
        Value(TEXT("body_cm"),Body.*GTRPBodyThickness);
        Value(TEXT("self_friction"),Self.*GTRPSelfMu);
        Value(TEXT("body_friction"),(Self.*GTRPBodyMu).GetLow());
        Value(TEXT("self_stiffness"),Self.*GTRPSelfK);
        Value(TEXT("body_stiffness"),Body.*GTRPBodyK);
        for (int32 J=0;J<N;++J)
            Mass+=FString::Printf(TEXT("%d,%.9g,%.9g\n"),J,P.GetM()[J],P.InvM(J));
    }

    bool Install(Chaos::FClothingSimulationSolver& Solver,int32 Id,int32 Count,
                 Chaos::FClothingSimulationConfig& Config)
    {
        N=Count;
        C=&Solver.GetClothConstraints(Id);
        if (Solver.IsLegacySolver() || !GTRPFabricEvolution || !C->GetBendingElementConstraints() ||
            !C->GetSelfCollisionInit()) return false;
        auto* Evo=(*C).*GTRPFabricEvolution;
        if (!Evo) return false;
        auto Force=Evo->GetPBDExternalForceRulesRange(Id);
        auto Rules=Evo->GetPerIterationPBDConstraintRulesRange(Id);
        auto Post=Evo->GetPerIterationPostCollisionsPBDConstraintRulesRange(Id);
        if (Force.IsEmpty() || Rules.IsEmpty() || Post.IsEmpty()) return false;
        Info=TEXT("key,value\n");
        Steps=TEXT("frame,substeps,iterations,post_calls,refresh,dt_min,dt_max,elapsed,delta_Ns,force_Ns,dynamic_max,body_max,inside_passes,post_passes\n");
        if (Fixture>=0)
        {
            Steps.RemoveFromEnd(TEXT("\n"));
            Steps+=TEXT(",buckled\n");
            Value(TEXT("Fixture"),Fixture);
            Value(TEXT("BucklingRatio"),Config.GetProperties(0).GetWeightedFloatValue(FName(TEXT("BucklingRatio")),-1.f).X);
        }
        Mass=TEXT("particle,mass_kg,inv_mass\n");
        Springs=TEXT("frame,kind,i,j,k,bary,rest_cm,warp,weft,bias,damping,warp_mix,weft_mix,bias_mix,stiffness,mapped\n");
        Bends=TEXT("frame,i,j,k,l,rest_rad,stiffness,buckling\n");
        const auto& Props=Config.GetProperties(0);
        for (const TCHAR* Key:{TEXT("XPBDAnisoSpringStiffnessWarp"),TEXT("XPBDAnisoSpringStiffnessWeft"),
             TEXT("XPBDAnisoSpringStiffnessBias"),TEXT("XPBDAnisoSpringWarpScale"),TEXT("XPBDAnisoSpringWeftScale"),
             TEXT("BendingElementStiffness"),TEXT("FlatnessRatio"),TEXT("DampingCoefficient"),TEXT("MassValue"),TEXT("MinPerParticleMass")})
            Value(Key,Props.GetWeightedFloatValue(FName(Key),-1.f).X);
        for (const TCHAR* Key:{TEXT("NumIterations"),TEXT("MaxNumIterations"),TEXT("NumSubsteps")})
            Value(Key,Props.GetValue<int32>(FName(Key),-1));
        Value(TEXT("SlideX"),bRail);
        Value(TEXT("KeepInPlane"),bPlanar);
        Value(TEXT("MassMode"),Props.GetValue<int32>(FName(TEXT("MassMode")),-1));
        Value(TEXT("RestAngleType"),Props.GetValue<int32>(FName(TEXT("RestAngleType")),0));
        for (const TCHAR* Key:{TEXT("p.ChaosCloth.Solver.DisableTimeDependentNumIterations"),
                               TEXT("p.Chaos.XPBDSpring.SplitDamping"),TEXT("p.Chaos.XPBDSpring.ISPC"),
                               TEXT("p.Chaos.XPBDSpring.ParallelConstraintCount")})
            if (const auto* Var=IConsoleManager::Get().FindConsoleVariable(Key)) Value(Key,Var->GetInt());
        Value(TEXT("rest3d"),Props.GetValue<bool>(FName(TEXT("XPBDAnisoSpringUse3dRestLengths")),true));
        Value(TEXT("legacy"),Solver.IsLegacySolver());
        Value(TEXT("rules"),Rules.Num());
        Value(TEXT("post_rules"),Post.Num());
#define TRP_AUDIT_RULE(Name) Value(TEXT(#Name),C->Get##Name().IsValid())
        TRP_AUDIT_RULE(XAnisoSpringConstraints);
        TRP_AUDIT_RULE(XStretchBiasConstraints);
        TRP_AUDIT_RULE(XEdgeSpringConstraints);
        TRP_AUDIT_RULE(EdgeSpringConstraints);
        TRP_AUDIT_RULE(AreaSpringConstraints);
        TRP_AUDIT_RULE(XAreaSpringConstraints);
        TRP_AUDIT_RULE(BendingElementConstraints);
        TRP_AUDIT_RULE(XBendingElementConstraints);
        TRP_AUDIT_RULE(XAnisoBendingElementConstraints);
        TRP_AUDIT_RULE(LongRangeConstraints);
        TRP_AUDIT_RULE(MaximumDistanceConstraints);
        TRP_AUDIT_RULE(BackstopConstraints);
        TRP_AUDIT_RULE(AnimDriveConstraints);
        TRP_AUDIT_RULE(SelfCollisionConstraints);
        TRP_AUDIT_RULE(SelfCollisionSphereConstraints);
        TRP_AUDIT_RULE(SkinnedTriangleCollisionsConstraint);
        TRP_AUDIT_RULE(RepulsionConstraints);
#undef TRP_AUDIT_RULE
        Force.Last()=[this,Fn=MoveTemp(Force.Last())](FParticles& P,float Dt)
        {
            Fn(P,Dt);
            ++Forces;
            MinDt=FMath::Min(MinDt,Dt);
            MaxDt=FMath::Max(MaxDt,Dt);
            Time+=Dt;
            for (int32 J=0;J<N;++J) if (P.InvM(J)>0)
            {
                const auto& A=P.GetAcceleration()[J];
                ForceImpulse+=double(bRail ? A.X : -A.Z)*Dt*P.GetM()[J]/100.;
            }
            if (Fixture>=0 && Frame==1 && Forces==1) Value(TEXT("FirstForceN"),ForceImpulse/Dt);
        };
        Rules[0]=[this,Fn=MoveTemp(Rules[0])](FParticles& P,float Dt)
        {
            if (!Iterations && (Frame==1 || Frame==75 || Frame==TotalFrames)) Sample(P);
            if (Predicted.Max() && Iterations==PostCalls && LastSub!=Forces)
                for (int32 J=0;J<N;++J) Predicted.Add(P.P(J));
            ++Iterations;
            Fn(P,Dt);
        };
        Post.Last()=[this,Fn=MoveTemp(Post.Last())](FParticles& P,float Dt)
        {
            if (LastSub!=Forces)
            {
                LastSub=Forces;
                Refresh+=int32(!((*C).*GTRPSkipInit));
            }
            ++PostCalls;
            const auto& S=*C->GetSelfCollisionConstraints();
            DynamicMax=FMath::Max(DynamicMax,S.GetConstraints().Num());
            BodyMax=FMath::Max(BodyMax,S.GetKinematicCollidingParticles().Num());
            Fn(P,Dt);
        };
        return true;
    }

    int32 LastSub=0;
    void Begin()
    {
        ++Frame;
        Forces=Iterations=PostCalls=Refresh=DynamicMax=BodyMax=LastSub=0;
        MinDt=1; MaxDt=0;
        Time=DeltaMomentum=ForceImpulse=0;
    }
    void End(int32 Inside,int32 Outside)
    {
        Steps+=FString::Printf(TEXT("%d,%d,%d,%d,%d,%.12g,%.12g,%.12g,%.12g,%.12g,%d,%d,%d,%d\n"),
            Frame,Forces,Iterations,PostCalls,Refresh,MinDt,MaxDt,Time,DeltaMomentum,ForceImpulse,DynamicMax,BodyMax,Inside,Outside);
        if (Fixture>=0)
        {
            int32 Count=0;
            for (bool Flag:C->GetBendingElementConstraints()->GetIsBuckled()) Count+=int32(Flag);
            Steps.RemoveFromEnd(TEXT("\n"));
            Steps+=FString::Printf(TEXT(",%d\n"),Count);
        }
    }
    bool Save(const FString& Prefix) const
    {
        auto Write=[&](const TCHAR* Ext,const FString& Rows)
        {
            return FFileHelper::SaveStringToFile(Rows,*(Prefix+Ext),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
        };
        if (Predicted.Max())
        {
            if (Predicted.Num()!=N*Forces*Frame) return false;
            const auto Bytes=MakeArrayView(reinterpret_cast<const uint8*>(Predicted.GetData()),Predicted.Num()*int32(sizeof(FVector3f)));
            if (!FFileHelper::SaveArrayToFile(Bytes,*(Prefix+TEXT(".predicted")))) return false;
        }
        return Frame==TotalFrames && Write(TEXT(".config.csv"),Info) && Write(TEXT(".steps.csv"),Steps) &&
               Write(TEXT(".mass.csv"),Mass) && Write(TEXT(".springs.csv"),Springs) && Write(TEXT(".bending.csv"),Bends);
    }
};
}
