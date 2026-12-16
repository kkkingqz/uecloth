// Integrated test of the actual fitting-room rig, sliders and Chaos input.
// Included after FChaosFit so diagnostic code can inspect the uncompressed pose.
bool FRoom::CheckOscillation()
{
    FString Path;
    if (!FParse::Value(FCommandLine::Get(),TEXT("TRPOscillationCsv="),Path)) return false;
    FString Rows=TEXT("figure,garment,case,level,frame,peak_mm,chest_z_mm,chest_x_mm,chest_mm,abdomen_mm,arm_mm,thigh_mm,min_area,min_contact_area,depth_mm,cloth_mm\n");
    FString ProfileKey,FigureKey;
    const bool Trial=FParse::Value(FCommandLine::Get(),TEXT("TRPOscillationTrial="),ProfileKey);
    if (Trial)
    {
        if (!FParse::Value(FCommandLine::Get(),TEXT("TRPOscillationFigure="),FigureKey) ||
            (FigureKey!=TEXT("A") && FigureKey!=TEXT("B") && FigureKey!=TEXT("N"))) return false;
        const TArray<FString> Profiles={TEXT("base"),TEXT("low_drag"),TEXT("low_hz"),
            TEXT("high_hz"),TEXT("uncoupled"),TEXT("gain5")};
        if (!Profiles.Contains(ProfileKey)) return false;
        Options.Coupled=ProfileKey!=TEXT("uncoupled");
    }
    auto Run=[&](const TCHAR* Figure,const TCHAR* Item,const TCHAR* Test,int32 Level,int32 Steps,
                 const TCHAR* Animation=nullptr,float DampingRatio=.45f,bool Side=false)
    {
        if (!Choose(Figure,Item) || !Load(Pair,{})) return false;
        Strength(Level);
        Adjust(Drag,DampingRatio);
        if (Trial)
        {
            if (ProfileKey==TEXT("low_hz")) Adjust(Frequency,.65f);
            if (ProfileKey==TEXT("high_hz")) Adjust(Frequency,1.15f);
        }
        if (Animation)
        {
            bool Found=false;
            for (const auto& M:Moves()) if (Source(M.Track)->Clips[M.Index].Key==Animation)
            {
                PlayFrom(M);
                Found=Clip==M.Index && Track()==M.Track;
                break;
            }
            if (!Found) return false;
        }
        else Kick(Side);
        auto& Fit=static_cast<FChaosFit&>(*Sim);
        auto& T=Fit.Tissue;
        if (Level<0) T.VisualMotion=nullptr; // Unmodified 8.5 reference.
        if (FString(Test)==TEXT("isolated")) { Adjust(Chest,0); Adjust(UpperArm,0); Adjust(Thigh,0); }
        if (FString(Test)==TEXT("zero")) Adjust(Gain,0);
        if (FString(Test)==TEXT("low_hz")) Adjust(Frequency,.5f);
        if (FString(Test)==TEXT("high_hz")) Adjust(Frequency,1.5f);
        if (FString(Test)==TEXT("stress"))
        {
            Adjust(Gain,5); Adjust(Travel,4); Adjust(Frequency,1.8f); Adjust(InertiaScale,30);
            for (int32 I=Chest;I<=Thigh;++I) Adjust(I,3);
        }
        const auto Rest=Fit.Cloth;
        TArray<FVector3f> Pose,Normals,ActiveNormals;
        Pose.SetNum(T.Data.N); Normals.SetNum(T.Data.N); ActiveNormals.SetNum(T.Data.A);
        float Peak=0;
        for (int32 K=1;K<=Steps;++K)
        {
            const int32 Sample=Clip<0?300:FMath::Min(1260,Data.Clips[Clip].Start+Frame+1);
            Step();
            if (Failed || Warmup || !FMath::IsFinite(Sim->TravelMm)) return false;
            T.Data.Pose(Sample,Pose,Normals,ActiveNormals);
            double Min=1,After=1;
            for (const auto& F:Fit.Oscillator.Faces)
            {
                auto Normal=[&](const TArray<FVector3f>& P)
                {
                    return FVector3d(P[F.B]-P[F.A])^FVector3d(P[F.C]-P[F.A]);
                };
                auto N=Normal(Pose);
                if (N.SizeSquared()<1.e-18) continue;
                N/=N.SizeSquared();
                Min=FMath::Min(Min,N|Normal(T.Base));
                After=FMath::Min(After,N|Normal(Fit.Body));
            }
            float ClothMm=0;
            for (int32 I=0;I<Rest.Num();++I) ClothMm=FMath::Max(ClothMm,(Fit.Cloth[I]-Rest[I]).Size()*10);
            auto* Q=Sim->ZoneCm;
            if (FString(Test)==TEXT("zero") && Sim->TravelMm!=0) return false;
            if (FString(Test)==TEXT("isolated") && (!Q[0].IsZero() || !Q[3].IsZero() || !Q[5].IsZero())) return false;
            Peak=FMath::Max(Peak,Sim->TravelMm);
            Rows+=FString::Printf(TEXT("%s,%s,%s,%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.5f,%.5f,%.5f,%.5f\n"),
                Figure,Item,Test,Level,K,Sim->TravelMm,Q[0].Z*10,Q[0].X*10,Q[0].Size()*10,Q[2].Size()*10,
                Q[3].Size()*10,Q[5].Size()*10,Min,After,Sim->DepthMm,ClothMm);
            if (Ended || (!Trial && !Animation && !Busy())) break;
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_OSCILLATION_CASE %s %s %s level=%d peak=%.4f"),
            Figure,Item,Test,Level,Peak);
        return true;
    };
    if (Trial)
    {
        // Matched pairs start from the same saved fit on the walking rig.
        const int32 Level=ProfileKey==TEXT("gain5")?3:2;
        const float DragScale=ProfileKey==TEXT("low_drag")?.25f:.45f;
        for (const TCHAR* Item:{TEXT("bare"),TEXT("teagan32"),TEXT("teagan34")})
        {
            if (!Run(*FigureKey,Item,TEXT("up"),Level,120,nullptr,DragScale) ||
                !Run(*FigureKey,Item,TEXT("walk"),Level,240,TEXT("walk"),DragScale)) return false;
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_OSCILLATION_TRIAL figure=%s profile=%s"),*FigureKey,*ProfileKey);
    }
    else
    {
        const TCHAR* A=TEXT("A"),*Bare=TEXT("bare");
        for (int32 Level:{0,1,2,3})
            if (!Run(A,Bare,TEXT("up"),Level,480)) return false;
        for (int32 Level:{-1,0,1,2,3})
            if (!Run(A,Bare,TEXT("walk"),Level,240,TEXT("walk")) ||
                !Run(A,Bare,TEXT("fast"),Level,96,TEXT("fast"))) return false;
        if (!Run(A,Bare,TEXT("zero"),3,60) || !Run(A,Bare,TEXT("isolated"),2,120) ||
            !Run(A,Bare,TEXT("long"),1,660,nullptr,.15f) || !Run(A,Bare,TEXT("short"),1,240,nullptr,1.f) ||
            !Run(A,Bare,TEXT("stress"),3,108,TEXT("turn"),.08f)) return false;
        for (const TCHAR* B:{A,TEXT("B"),TEXT("N"),TEXT("O"),TEXT("T"),TEXT("M")})
            if (!Run(B,Bare,TEXT("side"),3,180,nullptr,.45f,true)) return false;
        if (!Run(A,Bare,TEXT("low_hz"),1,360) || !Run(A,Bare,TEXT("high_hz"),1,360)) return false;
        if (!Run(A,Bare,TEXT("shift"),2,600,TEXT("shift"),.15f) || !Ended) return false;
        if (!Run(A,TEXT("teagan32"),TEXT("up"),2,120) || !Run(A,TEXT("narrow70"),TEXT("up"),2,120) ||
            !Run(A,TEXT("simon34"),TEXT("fast"),2,96,TEXT("fast"))) return false;
        if (!Run(A,TEXT("teagan32"),TEXT("walk"),2,240,TEXT("walk"))) return false;
    }
    if (!FFileHelper::SaveStringToFile(Rows,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_OSCILLATION_COMPLETE"));
    return true;
}
