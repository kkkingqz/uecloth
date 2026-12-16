// Local stage fixtures, included inside FChaosFit. Never instantiate Chaos for the opening map.
bool Map(const FString& Path,const FString& Avatar)
{
    HybridCloth::FStream S;
    int32 H[3];
    if (!S.Load(Path+TEXT(".map")) || !S.Read(H,3)) return false;
    for (int32 V:H) if (V<=0 || V>60000) return false;
    if (!S.Take(In.Body,H[1]) || !S.Take(Outer,H[2]*3) || !ReadDisplay(Avatar+TEXT(".surface"))) return false;
    for (int32 I:Outer) if (I<0 || I>=H[0]) return false;
    for (int32 I=0;I<Outer.Num();I+=3) Swap(Outer[I+1],Outer[I+2]);
    for (int32 I=0;I<4;++I)
    {
        int32 Info[3];
        float Peak;
        if (!S.Read(Info,3) || !S.Read(&Peak,1) || !FMath::IsFinite(Peak)) return false;
        if (I==Options.Material)
        {
            Placed=Info[0]!=0;
            Ratio=Peak;
            Hits=Info[1];
            Rings=Info[2];
            if (!Placed) Outer.Reset();
            else if (!S.Take(Cloth,H[0])) return false;
        }
        else if (Info[0]) S.Offset+=12LL*H[0];
    }
    Body=In.Body;
    for (auto X:Body) Ground=FMath::Max(Ground,-X.Z);
    return S.Offset==S.Data.Num();
}

bool PrepareStage(const FCatalog& Catalog,const FString& Path,const FString& Avatar,int32 N,int32 B)
{
    HybridCloth::FStream Rest;
    if (!ReadDisplay(Avatar+TEXT(".surface"))) return false;
    IsStatic=Catalog.Static();
    if (IsStatic)
    {
        auto& C=Tissue.Contact;
        if (!C.Load(Path+TEXT(".skin"),Options.Deep?3:1,N,B)) return false;
        if (Catalog.Mode==TEXT("volume"))
        {
            if (!Rest.Load(Path+TEXT(".skin.zones")) || !Rest.Take(C.Zones,B) ||
                !Rest.Take(C.BandMask,B) || Rest.Offset!=Rest.Data.Num()) return false;
            Substeps=8;
        }
        else Substeps=2;
        Body=In.Body;
        Cloth=In.Cloth;
        Depth.Init(0,B);
        return true;
    }

    const FString Track=Options.Track.IsEmpty()?Catalog.Mode:Options.Track;
    const FString Rig=Options.Straight?Catalog.Root/TEXT("straightL"):
        Track==TEXT("catalog")?Avatar:Catalog.Root/(Track+FPaths::GetCleanFilename(Avatar));
    const int32 BandMode=Kind==TEXT("slide")?2:0;
    if (!Tissue.Load(Path,N,In.Body,BandMode,Rig+TEXT(".input"))) return false;
    if (Catalog.Upper() || Kind==TEXT("bare"))
    {
        if (Kind==TEXT("bare") || BandMode || Options.Fresh)
        {
            Body=In.Body;
            Cloth=In.Cloth;
            Depth.Init(0,B);
            return true;
        }
        int32 H[4];
        float Signals[28];
        return Rest.Load(Path+TEXT(".rest")) && Rest.Read(H,4) &&
            H[0]==87 && H[1]==300 && H[2]==N && H[3]==B &&
            Rest.Take(Cloth,N) && Rest.Take(Velocity,N) && Rest.Take(Body,B) &&
            Rest.Take(Depth,B) && Rest.Read(Signals,28) && Rest.Offset==Rest.Data.Num();
    }
    if (!(Rest.Load(Path+TEXT(".start")) && Rest.Read(&Pins,1) && Pins>0 && Pins<N &&
        Rest.Take(Ids,Pins) && Rest.Take(Targets,Pins*Tissue.Data.Steps) &&
        Rest.Take(Cloth,N) && Rest.Take(Depth,B) && Rest.Take(Body,B) && Rest.Offset==Rest.Data.Num())) return false;
    if ((Track!=TEXT("catalog") || FPaths::GetCleanFilename(Path).StartsWith(TEXT("basic_"))) && !BindWaist()) return false;
    return true;
}

void StaticStep(int32 Sample,FVector3f* Out)
{
    auto& C=Tissue.Contact;
    auto& R=*C.T1;
    const bool Band=Kind==TEXT("band");
    const auto* Region=Options.Response==3?&C.Zones:nullptr;
    Removed=Sample>330;
    if (Options.Response==0)
    {
        FMemory::Memcpy(Out,In.Body.GetData(),In.Body.Num()*sizeof(FVector3f));
        return;
    }
    R.Prepare(In.Body.GetData(),Band || Removed);
    if (Removed)
    {
        for (int32 I:R.Active) R.Depth[I]*=1.f-R.Recovery;
    }
    else if (Band)
    {
        const float Ramp=FMath::Min(1.f,Sample/30.f);
        for (int32 I:R.Active) R.Load[I]=R.PressureScale*Ramp*R.In.Cap[I]*C.BandMask[I];
        R.Resolve(Options.Response>=2,Region);
    }
    else
    {
        R.Gather(In.Body.GetData(),Cloth,false);
        R.Compress(Options.Response>=2,nullptr,Region);
    }
    for (int32 I:R.Active) R.Skin[I]-=R.Depth[I]*R.Normal[I];
    FMemory::Memcpy(Out,R.Skin.GetData(),Body.Num()*sizeof(FVector3f));
    Depth=R.Depth;
}
