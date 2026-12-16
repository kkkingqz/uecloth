// Controlled traction on a material strip of the upper back. Same initial
// checkpoint, grip and gravity for both arms. Sample 300 holds the rig still.
bool FRoom::CheckHem()
{
    FString Item,Path;
    int32 K=0,Mu=-1,Support=-1;
    const auto* Cmd=FCommandLine::Get();
    if (!FParse::Value(Cmd,TEXT("TRPHemCsv="),Path) ||
        !FParse::Value(Cmd,TEXT("TRPHemShirt="),Item) || (Item!=TEXT("teagan32") && Item!=TEXT("teagan34")) ||
        !FParse::Value(Cmd,TEXT("TRPHemK="),K) || (K!=20 && K!=100 && K!=1000) ||
        !FParse::Value(Cmd,TEXT("TRPHemMu="),Mu) || (Mu!=5 && Mu!=80) ||
        !FParse::Value(Cmd,TEXT("TRPHemSupport="),Support) || (Support!=0 && Support!=2)) return false;
    const FCatalog* C=Source(TEXT("motion"));
    const int32 Index=Lookup(TEXT("motion"),TEXT("A"),Item);
    if (!C || Index<0) return false;
    FParameters P;
    P.V[Warp]=P.V[Weft]=K;
    P.V[Bias]=K*.4f;
    P.V[Friction]=Mu*.01f;
    FOptions O;
    O.Response=Support;
    O.PullBack=true;
    FString Rows=TEXT("pull,frame,input_mm,rear_mm,mid_mm,front_mm,p95_pct,max_pct,depth_mm\n");
    for (int32 Arm=0;Arm<2;++Arm)
    {
        auto Test=FSimulation::Create(*C,Index,P,O);
        if (!Test) return false;
        auto& F=static_cast<FChaosFit&>(*Test);
        const auto Start=F.Cloth;
        const auto& L=F.Mesh.L;
        TArray<int32> Rear,Mid,Front;
        TMap<FIntPoint,int32> Count;
        struct FEdge {int32 A,B; float Length;};
        TArray<FEdge> Edges;
        for (int32 I=0;I<F.Outer.Num();++I)
        {
            const int32 J=I%3==2?I-2:I+1;
            int32 A=L.Indices[I], B=L.Indices[J];
            if (A>B) Swap(A,B);
            if (++Count.FindOrAdd(FIntPoint(A,B))==1)
            {
                const float Rest=(L.PatternPositions[I]-L.PatternPositions[J]).Size();
                if (Rest<=0) return false;
                Edges.Add({A,B,Rest});
            }
        }
        for (const auto& E:Count) if (E.Value==1)
            for (int32 I:{E.Key.X,E.Key.Y})
            {
                const auto X=F.In.Cloth[I];
                if (FMath::Abs(X.X)<8 && X.Z<20) (X.Y>0?Rear:Front).AddUnique(I);
            }
        for (int32 I=0;I<Start.Num();++I)
        {
            const auto X=F.In.Cloth[I];
            if (FMath::Abs(X.X)<8 && FMath::Abs(X.Z-32)<1 && X.Y>0) Mid.Add(I);
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_HEM arm=%d pins=%d rear=%d mid=%d front=%d"),Arm,F.Pins,Rear.Num(),Mid.Num(),Front.Num());
        if (!Rear.Num() || !Front.Num() || !Mid.Num()) return false;
        auto Shift=[&](const TArray<int32>& Ids)
        {
            float Sum=0;
            for (int32 I:Ids) Sum+=F.Cloth[I].Z-Start[I].Z;
            return Sum*10/Ids.Num();
        };
        const float LiftMm[]={0,50,100,200,300};
        TArray<float> Strain;
        for (int32 T=0;T<420;++T)
        {
            const int32 Phase=FMath::Max(0,T-60)/90;
            const float U=T<60?0:FMath::Min(1.f,((T-60)%90+1)/60.f);
            const float Lift=Arm*FMath::Lerp(LiftMm[Phase],LiftMm[Phase+1],U*U*(3-2*U));
            for (int32 J=0;J<F.Pins;++J) F.Targets[J]=Start[F.Ids[J]]+FVector3f(0,0,Lift*.1f);
            if (!F.Step(300)) return false;
            Strain.Reset();
            for (auto E:Edges) Strain.Add(100*((F.Cloth[E.A]-F.Cloth[E.B]).Size()/E.Length-1));
            Strain.Sort();
            Rows+=FString::Printf(TEXT("%d,%d,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f\n"),
                Arm,T,Lift,Shift(Rear),Shift(Mid),Shift(Front),Strain[Strain.Num()*95/100],Strain.Last(),F.DepthMm);
        }
    }
    if (!FFileHelper::SaveStringToFile(Rows,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_HEM_COMPLETE %s %d %d %d"),*Item,K,Mu,Support);
    return true;
}

// Bake a neutral checkpoint outside the source room. Validate the same
// configuration with the walk and lean tracks through the wardrobe controls.
bool FRoom::CheckBasics()
{
    FString Output,Filter,Captures;
    const bool Record=FParse::Value(FCommandLine::Get(),TEXT("TRPBasicSamples="),Captures);
    const bool Bake=FParse::Value(FCommandLine::Get(),TEXT("TRPBakeBasics="),Output);
    FParse::Value(FCommandLine::Get(),TEXT("TRPBasicFilter="),Filter);
    const auto* Catalog=Source(TEXT("catalog"));
    if (!Catalog) return false;
    int32 Count=0;
    for (auto Entry:Catalog->Pairs)
    {
        if (!Entry.File.StartsWith(TEXT("basic_")) || (!Filter.IsEmpty() && !Entry.File.Contains(Filter,ESearchCase::CaseSensitive))) continue;
        const auto& B=Catalog->Bodies[Entry.Body].Key;
        const auto& G=Catalog->Garments[Entry.Garment].Key;
        if (G==TEXT("bare")) continue;
        if (!Choose(B,G) || !Load(Pair,{})) return false;
        if (Bake)
        {
            auto& Fit=static_cast<FChaosFit&>(*Sim);
            for (int32 T=1;T<=180;++T) if (!Fit.Step(T)) return false;
            TArray<uint8> Buffer;
            auto Write=[&](const void* X,int32 N){Buffer.Append(static_cast<const uint8*>(X),N);};
            Write(&Fit.Pins,4);
            Write(Fit.Ids.GetData(),4*Fit.Pins);
            Write(Fit.Targets.GetData(),12*Fit.Targets.Num());
            Write(Fit.Cloth.GetData(),12*Fit.Cloth.Num());
            Write(Fit.Depth.GetData(),4*Fit.Depth.Num());
            Write(Fit.Body.GetData(),12*Fit.Body.Num());
            if (!FFileHelper::SaveArrayToFile(Buffer,*(Output/(Entry.File+TEXT(".start"))))) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_BASIC_REST %s pins=%d mass_g=%.2f depth_mm=%.2f"),
                *Entry.File,Fit.Pins,Fit.Mass,Fit.DepthMm);
        }
        if (Bake) { ++Count; continue; }
        int32 Tests=0;
        for (const auto& M:Moves())
        {
            const FString Key=Source(M.Track)->Clips[M.Index].Key;
            if (!((M.Track==TEXT("catalog") && Key==TEXT("walk")) ||
                  (M.Track==TEXT("combo") && Key==TEXT("lean")))) continue;
            PlayFrom(M);
            if (Clip!=M.Index || Track()!=M.Track) return false;
            const int32 Steps=Data.Clips[Clip].End-Data.Clips[Clip].Start;
            TUniquePtr<FArchive> Samples;
            if (Record)
            {
                Samples.Reset(IFileManager::Get().CreateFileWriter(*(Captures/(Entry.File+TEXT(".")+Key))));
                if (!Samples) return false;
            }
            float Peak=0,StepMm=0;
            for (int32 T=1;T<=Steps;++T)
            {
                const auto Prev=Sim->Cloth;
                Step();
                if (Failed || Prev.Num()!=Sim->Cloth.Num()) return false;
                if (Samples && T%6==0)
                {
                    Samples->Serialize(Sim->Cloth.GetData(),12*Sim->Cloth.Num());
                    Samples->Serialize(Sim->Body.GetData(),12*Sim->Body.Num());
                }
                Peak=FMath::Max(Peak,Sim->DepthMm);
                for (int32 I=0;I<Prev.Num();++I)
                    StepMm=FMath::Max(StepMm,(Prev[I]-Sim->Cloth[I]).Size()*10);
            }
            if (Samples && !Samples->Close()) return false;
            ++Tests;
            UE_LOG(LogTemp,Display,TEXT("TRP_BASIC_MOVE %s %s steps=%d depth_mm=%.2f max_step_mm=%.2f"),
                *Entry.File,*Key,Steps,Peak,StepMm);
        }
        if (Tests!=1+int32(Lookup(TEXT("combo"),B,TEXT("bare"))>=0)) return false;
        ++Count;
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_BASICS_COMPLETE count=%d"),Count);
    return Count>0;
}
