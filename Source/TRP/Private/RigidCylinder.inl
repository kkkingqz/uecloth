// Included in TRPNative::Tissue to reuse the same FTest adapter as the soft cylinder.
// Kinematic skin and dynamic cuff share a mesh. No external corrections.
static bool RigidCylinder(const FString& Dir,int32 Scale,bool Moving,bool Contact,bool Reverse,int32 Mode=0)
{
    constexpr int32 Hz=240;
    constexpr float StepDt=1.f/Hz;
    const float Circ=2*Sides*FMath::Sin(UE_PI/Sides);
    const float Expanded=StartRadius*Circ, Target=Scale*.01f*ArmRadius*Circ;
    const FVector3f Shift(.23f,.41f,.37f);
    FString Unused;
    const TArray<FVector3f> Pose;
    FMesh Mesh(FTrial{TEXT("rigid"),Expanded,Contact,Unused,Pose});
    Mesh.SolverOffset=Shift;
    Mesh.OffsetZ+=20;
    for (int32 I=0; I<SkinCount+BandCount; ++I)
    {
        Mesh.Points[I]+=Shift;
        Mesh.Limits[I]=I<SkinCount?0.f:100.f;
        if (I>=SkinCount) Mesh.Points[I].Z+=20;
    }
    // The kinematic triangle contact uses the negative cross product.
    if (Reverse)
        for (int32 J=0; J<6*Sides*(SkinRows-1); J+=3) Swap(Mesh.Indices[J+1],Mesh.Indices[J+2]);
    FTest Test;
    if (!Test.Init(Mesh,.35f,Contact,false,Hz,0,0,false,true)) return false;
    auto& Solver=*Test.Solver;
    const int32 Id=Test.Id;
    const auto Inv=Solver.GetParticleInvMassesView(Id);
    for (int32 I=0; I<SkinCount+BandCount; ++I)
    {
        if ((Inv[I]==0)!=(I<SkinCount)) return false;
        if (I<SkinCount) continue;
        const auto P=Point(I-SkinCount,BandRows,StartRadius)+Shift;
        Solver.GetParticleXsView(Id)[I]=P;
        Solver.GetParticlePandInvMsView(Id)[I].P=P;
    }
    const FString Name=Mode ? FString::Printf(TEXT("t1_%d_%d"),Scale,Mode) : FString::Printf(TEXT("rest%d_%s_%s"),Scale,Moving?TEXT("cycle"):TEXT("hold"),
        !Contact?TEXT("off"):Reverse?TEXT("out"):TEXT("in"));
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Dir/(Name+TEXT(".raw")))));
    if (!File) return false;
    FString Rows=TEXT("step,radius_mm,rest_mm,kin_candidates,face_links,position_error_mm,velocity_error_mm_s,update_us,solver_us,substeps,iterations\n");
    FString Response=TEXT("step,applied_mm,display_mm,proxy,active,mean_hoop,peak_hoop,min_gap_mm\n");
    // Mode 1 is display only, mode 2 feeds the deformation into the next interval.
    float Compression=0;
    const int32 Seconds=Mode?7:(!Contact || !Reverse)?3:Moving?22:32;
    float Previous=ArmRadius;
    for (int32 S=1; S<=Seconds*Hz; ++S)
    {
        const float Blend=Mode && S>4*Hz ? FMath::Max(0.f,5.f-float(S)/Hz) : FMath::Min(1.f,float(S)/Hz);
        const float Rest=FMath::Lerp(Expanded,Target,Blend);
        if (S<=Hz || (Mode && S>4*Hz && S<=5*Hz))
        {
            Mesh.Resize(Rest);
            Test.Cloth->ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
        }
        const float Radius=Mode==2 ? ArmRadius-Compression : Moving && S>2*Hz?4.8f+.2f*FMath::Cos(UE_PI*(S-2*Hz)/Hz):ArmRadius;
        const double Start=FPlatformTime::Seconds();
        auto RingRadius=[Mode](int32 I,float R)
        {
            // Uniform compression under the cuff, fixed ends. Linear falloff beyond 30 mm.
            const int32 Ring=FMath::Abs(I/Sides-SkinRows/2);
            return Mode ? FMath::Lerp(R,ArmRadius,FMath::Max(0.f,(Ring-3)/3.f)) : R;
        };
        for (int32 I=0; I<SkinCount; ++I) Mesh.Points[I]=Point(I,SkinRows,RingRadius(I,Radius))+Shift;
        const double Ready=FPlatformTime::Seconds();
        Solver.Update(StepDt);
        const double End=FPlatformTime::Seconds();
        const auto X=Solver.GetParticleXsView(Id);
        const auto V=Solver.GetParticleVsView(Id);
        const auto AV=Solver.GetAnimationVelocitiesView(Id);
        float PosError=0,VelError=0;
        for (int32 I=0; I<X.Num(); ++I)
        {
            if (X[I].ContainsNaN() || V[I].ContainsNaN()) return false;
            if (I>=SkinCount) continue;
            PosError=FMath::Max(PosError,(X[I]-Mesh.Points[I]).Size());
            const auto Expected=(Point(I,SkinRows,RingRadius(I,Radius))-Point(I,SkinRows,RingRadius(I,Previous)))*Hz;
            VelError=FMath::Max(VelError,(AV[I]-Expected).Size());
        }
        Previous=Radius;
        int32 Candidates=0,Links=0;
        uint8 Mask[BandCount]={};
        if (Contact)
        {
            const auto* C=Solver.GetClothConstraints(Id).GetSelfCollisionConstraints().Get();
            if (!C || !C->GetKinematicColliderTriangleMesh() ||
                C->GetKinematicColliderTriangleMesh()->GetNumElements()!=2*Sides*(SkinRows-1)) return false;
            const auto& Timers=C->GetKinematicColliderTimers();
            for (const int32 I:C->GetKinematicCollidingParticles())
            {
                if (I<SkinCount || !Timers.IsValidIndex(I) || I>=X.Num()) return false;
                Mask[I-SkinCount]=1;
                ++Candidates;
                Links+=Timers[I].Num();
            }
        }
        if (Mode)
        {
            // Average positive circumferential strain over the whole contact zone.
            // Cached candidate pairs alone can persist after separation.
            float Proxy=0,Mean=0,Peak=0,Gap=100;
            int32 Active=0;
            for (int32 I=0; I<BandCount; ++I)
            {
                const FVector3f Q=X[SkinCount+I]-Shift;
                const float AngularStep=2*UE_PI/Sides;
                const float Angle=FMath::Atan2(Q.Y,Q.X);
                const float Offset=Angle-(FMath::FloorToFloat(Angle/AngularStep)+.5f)*AngularStep;
                const float G=Q.Size2D()*FMath::Cos(Offset)-Radius*FMath::Cos(.5f*AngularStep);
                Gap=FMath::Min(Gap,G);
                const int32 Next=SkinCount+I-I%Sides+(I+1)%Sides;
                const int32 Prev=SkinCount+I-I%Sides+(I+Sides-1)%Sides;
                const float Edge=(X[Next]-X[SkinCount+I]).Size()*Sides/Rest-1;
                const float Other=(X[Prev]-X[SkinCount+I]).Size()*Sides/Rest-1;
                Peak=FMath::Max(Peak,Edge);
                Mean+=Edge/BandCount;
                if (Mask[I] && G>=0 && G<=.1001f && FMath::Abs(Q.Z)<=3.f)
                {
                    Proxy+=FMath::Max(0.f,(Edge+Other)*.5f)/BandCount;
                    ++Active;
                }
            }
            // T1 test law: 50 mm per unit strain, up to 5 mm. Relax over 80 ms.
            const float Equilibrium=FMath::Min(.5f,5.f*Proxy);
            Compression+=(Equilibrium-Compression)*(1-FMath::Exp(-StepDt/.08f));
            Response.Appendf(TEXT("%d,%.7f,%.7f,%.8f,%d,%.8f,%.8f,%.7f\n"),
                S,10*(ArmRadius-Radius),10*Compression,Proxy,Active,Mean,Peak,10*Gap);
        }
        File->Serialize(X.GetData()+SkinCount,12*BandCount);
        File->Serialize(V.GetData()+SkinCount,12*BandCount);
        File->Serialize(Mask,BandCount);
        Rows.Appendf(TEXT("%d,%.7f,%.7f,%d,%d,%.7f,%.7f,%.3f,%.3f,%d,%d\n"),S,10*Radius,10*Rest,
            Candidates,Links,10*PosError,10*VelError,1.e6*(Ready-Start),1.e6*(End-Ready),
            Solver.GetNumUsedSubsteps(),Solver.GetNumUsedIterations());
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_RIGID %s complete"),*Name);
    if (Mode && !FFileHelper::SaveStringToFile(Response,*(Dir/(Name+TEXT("-response.csv"))),
            FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    return File->Close() && FFileHelper::SaveStringToFile(Rows,*(Dir/(Name+TEXT(".csv"))),
        FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

static bool RigidSeries(const FString& Dir)
{
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPT1Feedback")))
    {
        for (int32 Scale:{105,96,89,80})
            for (int32 Mode:{1,2})
                if (!RigidCylinder(Dir,Scale,false,true,true,Mode)) return false;
        return true;
    }
    if (!RigidCylinder(Dir,96,false,false,true) || !RigidCylinder(Dir,96,false,true,false)) return false;
    for (int32 Scale:{105,96,89,80})
        for (bool Moving:{false,true})
            if (!RigidCylinder(Dir,Scale,Moving,true,true)) return false;
    return true;
}
