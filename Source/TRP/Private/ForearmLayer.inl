// R2, independent from the full body solver. Input and simulated positions in cm.
struct FSectionPoint
{
    FVector3f P;
    float Level,Depth;
};

// An optional live belt probe only. Reuse the shirt's existing sample pass
// with the belt's own 0.1 cm thickness. Save the uncorrected solver output.
struct FAstraSectionSamples
{
    struct FEdge { int32 A,B; };
    FVirtualContact Virtual;
    TArray<FEdge> Edges;
    TArray<uint32> Faces;
    TUniquePtr<FArchive> Raw;
    FString Stats=TEXT("step,samples,max_mm,virtual_us\n");
    bool Init(const FString& Dir,const FMesh& Mesh)
    {
        Virtual.Gap=.1f;
        Faces=Mesh.Indices; // before reversing skin winding for Chaos
        for (int32 I=0; I<320; ++I)
        {
            const int32 J=I-I%64+(I+1)%64;
            Edges.Add({I,J});
            if (I<256) { Edges.Add({I,I+64}); Edges.Add({I,J+64}); }
        }
        Raw.Reset(IFileManager::Get().CreateFileWriter(*(Dir/TEXT("pre-projection.raw"))));
        return Raw && Edges.Num()==832;
    }
    bool Apply(Chaos::FClothingSimulationSolver& Solver,int32 Id,int32 Step)
    {
        auto X=Solver.GetParticleXsView(Id);
        if (X.Num()!=2112) return false;
        Raw->Serialize(X.GetData(),12*X.Num());
        const double StartTime=FPlatformTime::Seconds();
        auto V=Solver.GetParticleVsView(Id);
        auto P=Solver.GetParticlePandInvMsView(Id);
        FVector3f Before[320];
        for (int32 I=0; I<320; ++I) Before[I]=X[1792+I];
        Virtual.Apply(X,Faces,3456,1792,Edges);
        float Max=0;
        for (int32 I=1792; I<2112; ++I)
        {
            const FVector3f D=X[I]-Before[I-1792];
            P[I].P=X[I];
            V[I]+=D*240.f;
            Max=FMath::Max(Max,D.Size());
        }
        Stats.Appendf(TEXT("%d,%d,%.7f,%.3f\n"),Step,Virtual.Active,10.f*Max,1.e6*(FPlatformTime::Seconds()-StartTime));
        return !Raw->IsError();
    }
};

template<int32 Cols,int32 Rows=SkinRows,bool Measure=false>
static bool SectionCase(const FString& Dir,const TArray<FSectionPoint>& Arm,int32 Size,int32 Mode,
    TConstArrayView<FVector3f> Start={},bool Gravity=false,int32 Stride=1)
{
    constexpr int32 Hz=240;
    constexpr int32 BodyN=Cols*Rows,ClothN=Cols*BandRows;
    constexpr int32 Below=Rows-7; // 1 cm pitch, upper ring remains at +6 cm.
    constexpr bool Torso=Cols==64;
    constexpr float Expanded=Torso?81.f:24.5f;
    if (Arm.Num()!=BodyN || (Torso && Start.Num()!=ClothN) || (Stride!=1 && Stride!=2)) return false;
    const FVector3f Shift(.23f,.41f,.37f);
    TArray<FVector3f> Pose;
    // FTrial::Columns infers width from the legacy 13-row input.
    for (int32 I=BodyN-SkinRows*Cols; I<BodyN; ++I) Pose.Add(Arm[I].P);
    FString Unused;
    const FTrial Trial{TEXT("forearm"),Expanded,true,Unused,Pose,Torso};
    FMesh Mesh(Trial);
    if constexpr (Rows!=SkinRows)
    {
        static_assert(Torso && Rows>SkinRows);
        TArray<FVector3f> Extended;
        for (const auto& V:Arm) Extended.Add(V.P);
        const FTrial Surface{TEXT("waist"),Expanded,true,Unused,Extended,true};
        Mesh.Points.Reset(); Mesh.Normals.Reset(); Mesh.Limits.Reset();
        Mesh.Drive.Reset(); Mesh.Bones.Reset(); Mesh.Indices.Reset();
        Mesh.AddSheet(Surface,Rows,true);
        Mesh.AddSheet(Trial,BandRows,false);
        for (int32 I=0; I<ClothN; ++I) Mesh.MorphIndices[I]=BodyN+I;
        if (Mesh.Cols!=Cols || Mesh.Points.Num()!=BodyN+ClothN ||
            Mesh.Indices.Num()!=6*Cols*(Rows+BandRows-2)) return false;
    }
    const FVector3f Extra=Shift-Mesh.SolverOffset;
    Mesh.SolverOffset=Shift;
    Mesh.OffsetZ+=20;
    for (int32 I=0; I<BodyN+ClothN; ++I)
    {
        Mesh.Points[I]+=Extra;
        Mesh.Limits[I]=I<BodyN?0.f:100.f;
        if (I>=BodyN) Mesh.Points[I].Z+=20;
    }
    TUniquePtr<FAstraSectionSamples> Samples;
    if constexpr (Measure && Rows==28)
    {
        if (FParse::Param(FCommandLine::Get(),TEXT("TRPAstraSamples")))
        {
            Samples=MakeUnique<FAstraSectionSamples>();
            if (!Samples->Init(Dir,Mesh)) return false;
        }
    }
    for (int32 J=0; J<6*Cols*(Rows-1); J+=3) Swap(Mesh.Indices[J+1],Mesh.Indices[J+2]);
    FTest Test;
    if (!Test.Init(Mesh,.35f,true,false,Hz,0,.5f,Gravity,true,.5f)) return false;
    auto& Solver=*Test.Solver;
    const int32 Id=Test.Id;
    for (int32 I=0; I<ClothN+BodyN; ++I)
    {
        if ((Solver.GetParticleInvMassesView(Id)[I]==0)!=(I<BodyN)) return false;
        if (I<BodyN) continue;
        const auto P=(Torso ? Start[I-BodyN] : Point(I-BodyN,BandRows,Trial.Radius(),Cols))+Shift;
        Solver.GetParticleXsView(Id)[I]=P;
        Solver.GetParticlePandInvMsView(Id)[I].P=P;
    }
    const FString Name=Torso ? FString::Printf(TEXT("waist_%d_%d_%d_%d"),Size,Mode,Stride,int(Gravity)) :
        FString::Printf(TEXT("arm_%d_%d"),Size,Mode);
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Dir/(Name+TEXT(".raw")))));
    if (!File) return false;
    FString Csv=TEXT("step,rest_mm,active,mean_strain\n");
    FString Timing;
    if constexpr (Measure) Timing=TEXT("step,solver_us,response_us,step_us,candidates,substeps,iterations\n");
    TArray<float> Offset;
    Offset.SetNumZeroed(BodyN/Stride);
    const float Alpha=1.f-FMath::Exp(-1.f/(.08f*Hz));
    for (int32 S=1; S<=5*Hz; ++S)
    {
        double Begin=0,Call=0,After=0,Response=0;
        if constexpr (Measure) Begin=FPlatformTime::Seconds();
        const float Blend=FMath::Clamp(FMath::Min(float(S)/Hz,4.f-float(S)/Hz),0.f,1.f);
        const float Rest=FMath::Lerp(Expanded,.1f*Size,Blend);
        if (S<=Hz || (S>3*Hz && S<=4*Hz))
        {
            if constexpr (Rows==SkinRows) Mesh.Resize(Rest);
            else
            {
                // Same morph and reference offset as FMesh::Resize, with the extended body prefix.
                const float Radius=Rest/(2*Cols*FMath::Sin(UE_PI/Cols));
                for (int32 I=0; I<ClothN; ++I)
                    Mesh.Deltas[I]=Point(I,BandRows,Radius,Cols)+FVector3f(0,0,Mesh.OffsetZ)+Mesh.SolverOffset-Mesh.Points[BodyN+I];
            }
            Test.Cloth->ResetRestLengthsWithMorphTarget(TEXT("CuffSize"));
        }
        for (int32 I=0; I<BodyN; ++I)
        {
            const int32 Next=I-I%Cols+(I+1)%Cols;
            const float D=I%Stride ? FMath::Max(-Arm[I].Depth,.5f*(Offset[(I-1)/Stride]+Offset[Next/Stride])) : Offset[I/Stride];
            Mesh.Points[I]=Arm[I].P+Shift+Point(I%Cols,1,D,Cols);
        }
        if (Gravity) Solver.SetGravity(FVector3f(0,0,-981*FMath::Clamp((S-Hz)/60.f,0.f,1.f)));
        if constexpr (Measure) Call=FPlatformTime::Seconds();
        Solver.Update(1.f/Hz);
        if constexpr (Measure) After=FPlatformTime::Seconds();
        if constexpr (Measure && Rows==28)
            if (Samples && !Samples->Apply(Solver,Id,S)) return false;
        const auto X=Solver.GetParticleXsView(Id);
        for (const auto& V:X) if (V.ContainsNaN()) return false;
        File->Serialize(X.GetData(),12*X.Num());
        if constexpr (Measure) Response=FPlatformTime::Seconds();
        const auto* C=Solver.GetClothConstraints(Id).GetSelfCollisionConstraints().Get();
        if (!C || !C->GetKinematicColliderTriangleMesh()) return false;
        if constexpr (Measure)
        {
            if (C->GetKinematicColliderTriangleMesh()->GetNumElements()!=2*Cols*(Rows-1) ||
                X.Num()!=BodyN+ClothN || File->IsError()) return false;
        }
        bool Mask[BodyN+ClothN]={};
        for (int32 I:C->GetKinematicCollidingParticles()) if (I>=BodyN && I<X.Num()) Mask[I]=true;
        // Circumferential strain only contributes when a live candidate is
        // within 1.25 mm of the current surface. Spread over a small patch.
        float Load[BodyN]={},Sum=0,Low=100,High=-100;
        int32 Active=0;
        for (int32 I=BodyN; I<X.Num(); ++I)
        {
            const FVector3f Q=X[I]-Shift;
            Low=FMath::Min(Low,Q.Z);
            High=FMath::Max(High,Q.Z);
            const int32 Row=I-I%Cols;
            const float Span=(X[Row+(I+1)%Cols]-X[I]).Size()+(X[Row+(I+Cols-1)%Cols]-X[I]).Size();
            const float Strain=Span*.5f*Cols/Rest-1;
            Sum+=Strain;
            if (!Mask[I] || Strain<=0 || Q.Z < -Below || Q.Z>6) continue;
            const float Angle=FMath::Atan2(Q.Y,Q.X)*Cols/(2*UE_PI)+Cols;
            const int32 Col=FMath::FloorToInt(Angle), Ring=FMath::Clamp(FMath::FloorToInt(Q.Z+Below),0,Rows-2);
            const int32 A=Ring*Cols+Col%Cols,B=Ring*Cols+(Col+1)%Cols;
            auto Dist2=[&](int32 U,int32 V,int32 W)
            {
                const FVector D=FVector(X[I])-FMath::ClosestPointOnTriangleToPoint(FVector(X[I]),FVector(X[U]),FVector(X[V]),FVector(X[W]));
                return D.SizeSquared();
            };
            if (FMath::Min(Dist2(A,B,B+Cols),Dist2(A,B+Cols,A+Cols))>.125*.125) continue;
            ++Active;
            for (int32 J=FMath::Max(Ring-1,1); J<=FMath::Min(Ring+2,Rows-2); ++J)
                for (int32 K=Col-2; K<=Col+3; ++K)
                {
                    const float Weight=FMath::Max(0.f,2.f-FMath::Abs(Q.Z+Below-J))*FMath::Max(0.f,3.f-FMath::Abs(Angle-K))/36.f;
                    Load[J*Cols+K%Cols]+=Weight*Strain;
                }
        }
        float Rim[BodyN]={},Removed=0,Capacity=0;
        for (int32 I=Cols; I<BodyN-Cols; I+=Stride)
        {
            const auto& V=Arm[I];
            const float Depth=Mode?FMath::Min(V.Depth,5.f*Load[I]*FMath::Pow(2.f,(13.f-V.Level)*.5f)):0;
            const float Outside=FMath::Max(Low-V.P.Z,V.P.Z-High);
            Rim[I]=FMath::Max(0.f,1.f-FMath::Abs(Outside-1.65f)/1.4f);
            Removed+=V.P.Size2D()*Depth;
            Capacity+=V.P.Size2D()*Rim[I];
            Load[I]=-Depth;
        }
        // T2 returns part of the displaced volume to the two uncovered rims.
        const float Height=Mode==2 && Capacity>0 ? FMath::Min(.18f,.35f*Removed/Capacity) : 0;
        for (int32 I=0; I<BodyN; I+=Stride)
            Offset[I/Stride]+=Alpha*(Load[I]+Height*Rim[I]-Offset[I/Stride]);
        if constexpr (Measure)
        {
            const double End=FPlatformTime::Seconds();
            Timing.Appendf(TEXT("%d,%.3f,%.3f,%.3f,%d,%d,%d\n"),S,1.e6*(After-Call),1.e6*(End-Response),
                1.e6*(End-Begin),C->GetKinematicCollidingParticles().Num(),Solver.GetNumUsedSubsteps(),Solver.GetNumUsedIterations());
        }
        Csv.Appendf(TEXT("%d,%.5f,%d,%.7f\n"),S,10*Rest,Active,Sum/ClothN);
    }
    if constexpr (Measure)
    {
        if (Samples)
        {
            if (!Samples->Raw->Close() || !FFileHelper::SaveStringToFile(Samples->Stats,*(Dir/TEXT("samples.txt")),
                FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_ASTRA_SAMPLES edges=832 faces=512 mm=1 live=1"));
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_ASTRA_SECTION rows=%d lower=%d upper=6 skin_faces=%d cloth_start=%d"),
            Rows,-Below,2*Cols*(Rows-1),BodyN);
        if (!FFileHelper::SaveStringToFile(Timing,*(Dir/TEXT("section-timing.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_SECTION %s complete"),*Name);
    return File->Close() && FFileHelper::SaveStringToFile(Csv,*(Dir/(Name+TEXT(".csv"))),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

static bool ForearmSeries(const FString& Dir)
{
    static_assert(sizeof(FSectionPoint)==20);
    TArray64<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes,*(Dir/TEXT("forearm.bin"))) || Bytes.Num()!=20*SkinCount) return false;
    TArray<FSectionPoint> Arm;
    Arm.SetNumUninitialized(SkinCount);
    FMemory::Memcpy(Arm.GetData(),Bytes.GetData(),Bytes.Num());
    for (int32 Size:{200,180,169})
        for (int32 Mode:{0,1,2})
            if (!SectionCase<Sides>(Dir,Arm,Size,Mode)) return false;
    return true;
}

static bool WaistSeries(const FString& Dir)
{
    TArray<uint8> Body,Garment;
    const bool Astra=FParse::Param(FCommandLine::Get(),TEXT("TRPAstraWaist"));
    int32 Rows=SkinRows;
    if (Astra && (!FParse::Value(FCommandLine::Get(),TEXT("TRPAstraRows="),Rows) || (Rows!=SkinRows && Rows!=28))) return false;
    if (!FFileHelper::LoadFileToArray(Body,*(Dir/TEXT("waist.bin"))) || Body.Num()!=20*64*Rows ||
        !FFileHelper::LoadFileToArray(Garment,*(Dir/TEXT("belt-start.bin"))) || Garment.Num()!=12*64*BandRows) return false;
    TArray<FSectionPoint> Waist;
    TArray<FVector3f> Start;
    Waist.SetNumUninitialized(64*Rows);
    Start.SetNumUninitialized(64*BandRows);
    FMemory::Memcpy(Waist.GetData(),Body.GetData(),Body.Num());
    FMemory::Memcpy(Start.GetData(),Garment.GetData(),Garment.Num());
    for (const auto& V:Waist)
        if (V.P.ContainsNaN() || !(V.Level>0 && V.Level<=20 && V.Depth>0 && V.Depth<=1.5f)) return false;
    for (const auto& V:Start) if (V.ContainsNaN() || V.Size()>25) return false;
    if (Astra)
    {
        int32 Size=0,Mode=-1;
        if (!FParse::Value(FCommandLine::Get(),TEXT("TRPAstraBeltSize="),Size) ||
            !FParse::Value(FCommandLine::Get(),TEXT("TRPAstraBeltMode="),Mode) ||
            (Size!=645 && Size!=720 && Size!=800) || (Mode!=0 && Mode!=2)) return false;
        for (int32 I=0; I<Waist.Num(); ++I)
            if (Waist[I].P.Z!=float(I/64-(Rows-7))) return false;
        const bool Gravity=FParse::Param(FCommandLine::Get(),TEXT("TRPAstraWeight"));
        return Rows==28 ? SectionCase<64,28,true>(Dir,Waist,Size,Mode,Start,Gravity)
                        : SectionCase<64,SkinRows,true>(Dir,Waist,Size,Mode,Start,Gravity);
    }
    for (int32 Size:{800,720,645})
    {
        for (int32 Mode:{0,1,2})
            if (!SectionCase<64>(Dir,Waist,Size,Mode,Start)) return false;
        if (!SectionCase<64>(Dir,Waist,Size,2,Start,false,2)) return false;
    }
    for (int32 Mode:{0,2})
        if (!SectionCase<64>(Dir,Waist,645,Mode,Start,true)) return false;
    return true;
}
