// V09.5, included only in the Linux editor lab. The saved generation identifies
// a particular displayed trajectory, never the transient velocities of Chaos.
FString FFabricLab::OutfitTitle() const
{
    const FString Outer=HasOuter()?(P.Item.StartsWith(TEXT("W21"))?TEXT("Майка W21"):TEXT("Юбка W44")):TEXT("");
    if (!HasInner()) return HasOuter()?Outer:FString(TEXT("Без одежды"));
    return HasOuter()?Outer+TEXT(" + топ W09"):FString(TEXT("Топ W09"));
}

void FFabricLab::Observe(const FString& Label) const
{
    const auto CRC=[](const auto& Part)
    {
        return Part.Raw.IsEmpty()?0u:FCrc::MemCrc32(Part.Raw.GetData(),Part.Raw.Num()*sizeof(FVector3f));
    };
    UE_LOG(LogTemp,Display,TEXT("V95_VIEW %s %s %d %s %08x %08x %d %d"),*Label,*P.Item,P.Frame-36,
        *Version,CRC(P.Parts[0]),CRC(P.Parts[1]),Pieces.Num(),P.Display.Mesh->GetNumSections());
}

void FFabricLab::Remember()
{
    for (const auto& A:Pieces) Closet.Add(A.Key,A.Edit);
}

void FFabricLab::CancelChanges()
{
    if (Busy()) return;
    for (auto& A:Pieces)
    {
        const FColor Color=A.Edit.Color;
        A.Edit=A.Applied;
        A.Edit.Color=Color;
    }
    Paint();
    Note=TEXT("Отменены правки физики");
}

FString FFabricLab::Record() const
{
    auto State=Closet;
    for (const auto& A:Pieces) State.Add(A.Key,A.Edit);
    TArray<FString> Keys;
    State.GetKeys(Keys);
    Keys.Sort();
    FString Text=FString::Printf(TEXT("V95_1|%s|%d|%d|%d|%d|%s\n"),*P.Item,P.Frame,Selection,Direction,int(P.Loop),*Version);
    for (const auto& Key:Keys)
    {
        const auto& Setting=State[Key];
        Text+=Key+TEXT("|")+Setting.Color.ToHex()+TEXT("|")+Setting.Physics()+TEXT("\n");
    }
    return Text;
}

bool FFabricLab::SaveOutfit(bool Automatic)
{
    if (Busy() || !Shared || Version.IsEmpty()) return false;
    if (Dirty())
    {
        if (!Automatic) Note=TEXT("Примените или отмените правки");
        return false;
    }
    const FString Text=Record();
    if (Automatic && Text==LastRecord) return true;
    if (!WriteFile(Workspace/(Automatic?TEXT("last.txt"):TEXT("outfit.txt")),Text))
    {
        Note=TEXT("Не удалось сохранить комплект");
        return false;
    }
    LastRecord=Automatic?Text:LastRecord;
    if (!Automatic) Note=TEXT("Комплект и кадр сохранены");
    return true;
}

bool FFabricLab::ReadOutfit(bool Automatic)
{
    if (!Shared || Busy()) return false;
    TArray<FString> Lines,F,Active;
    if (!FFileHelper::LoadFileToStringArray(Lines,*(Workspace/(Automatic?TEXT("last.txt"):TEXT("outfit.txt"))))
        || Lines.IsEmpty() || Lines[0].ParseIntoArray(F,TEXT("|"),false)!=7 || F[0]!=TEXT("V95_1")) return false;
    const FString Target=F[1],Wanted=F[6];
    int32 Frame,Part,Heat,Loop;
    if ((!Target.StartsWith(TEXT("W21_")) && !Target.StartsWith(TEXT("W44_"))) ||
        !FString(TEXT("BST")).Contains(Target.Mid(4,1)) || Target.Mid(5,1)!=TEXT("_") ||
        !TArray<FString>{TEXT("top"),TEXT("base"),TEXT("skin"),TEXT("inner")}.Contains(Target.Mid(6)) ||
        !LexTryParseString(Frame,*F[2]) || Frame<36 || Frame>=(Target.StartsWith(TEXT("W21"))?217:132) ||
        !LexTryParseString(Part,*F[3]) || Part < -1 ||
        !LexTryParseString(Heat,*F[4]) || Heat < -1 || Heat>3 ||
        !LexTryParseString(Loop,*F[5]) || (Loop!=0 && Loop!=1) || Wanted.Len()!=64) return false;
    for (TCHAR Ch:Wanted) if (!FChar::IsHexDigit(Ch)) return false;
    if (!Target.EndsWith(TEXT("_skin")) &&
        !FFileHelper::LoadFileToStringArray(Active,*(Root/TEXT("catalog")/Target/TEXT("panels.txt")))) return false;
    if (Part>=Active.Num()) return false;
    TMap<FString,FFabricSetting> Restored;
    for (int32 I=1;I<Lines.Num();++I)
    {
        FFabricSetting S;
        if (Lines[I].ParseIntoArray(F,TEXT("|"),false)!=18 || F[0].IsEmpty() || Restored.Contains(F[0]) ||
            Tile(F[2])<0 || !ReadFields(F,3,S)) return false;
        S.Code=F[2]; S.Color=FColor::FromHex(F[1]);
        if (S.Color.ToHex()!=F[1]) return false;
        Restored.Add(F[0],MoveTemp(S));
    }
    for (const auto& Line:Active)
    {
        FString Key,Other;
        if (!Line.Split(TEXT("|"),&Key,&Other) || !Restored.Contains(Key)) return false;
    }
    auto Old=MoveTemp(Closet);
    Closet=MoveTemp(Restored);
    if (!Equip(Target,Frame,Wanted))
    {
        Closet=MoveTemp(Old);
        return false;
    }
    StopIdle();
    Selection=Part;
    Direction=Heat;
    P.Loop=Loop!=0;
    return true;
}

bool FFabricLab::Switch(const FString& Body,const FString& Motion,bool Outer,bool Inner)
{
    if (!Shared || Busy()) return false;
    if (Dirty()) {Note=TEXT("Примените или отмените правки"); return false;}
    Remember();
    const FString Suffix=Outer?(Inner?TEXT("top"):TEXT("base")):(Inner?TEXT("inner"):TEXT("skin"));
    const FString Target=Motion+TEXT("_")+Body+TEXT("_")+Suffix;
    if (Target==P.Item) return true;
    return Equip(Target,P.Item.StartsWith(Motion)?P.Frame:36);
}

bool FFabricLab::Equip(const FString& Target,int32 Frame,const FString& Wanted)
{
    FSurfacePlayback Next(P.Display);
    if (!Next.ReadTrack(Root/TEXT("catalog")/Target/TEXT("room")/Target) || Next.Item!=Target ||
        Next.Clips.Num()!=1 || Frame<0 || Frame>=Next.Current().Count) return false;
    // Stage the new sections against the new topology before replacing the stream.
    FFabricLab Candidate(Next);
    Candidate.Root=Root;
    Candidate.Shared=true;
    Candidate.Tiles=Tiles;
    Candidate.Closet=Closet;
    if (!Candidate.LoadPieces()) return false;
    P.Stream=MoveTemp(Next.Stream);
    P.Hybrid=MoveTemp(Next.Hybrid);
    P.Clips=MoveTemp(Next.Clips);
    P.Clip=0;
    P.Stride=Next.Stride;
    P.Item=Next.Item;
    P.Body=Next.Body;
    P.Title=Next.Title;
    for (int32 I=0;I<2;++I) P.Parts[I]=MoveTemp(Next.Parts[I]);
    NewSections=true;
    Pieces=MoveTemp(Candidate.Pieces);
    Selection=-1;
    Direction=-1;
    P.Seek(Frame);
    P.Shown=-1;
    Version.Reset();
    if (RequestClip(TEXT("equip"),Wanted,Frame)) return true;
    StopIdle();
    return false;
}

bool FFabricLab::RequestClip(const FString& Mode,const FString& Wanted,int32 Frame)
{
    if (Busy()) return false;
    P.Playing=false;
    ReturnFrame=Frame;
    FString Data=P.Item+TEXT("|")+Mode+TEXT("|")+Wanted+TEXT("\n");
    for (const auto& A:Pieces) Data+=A.Key+TEXT("|")+A.Edit.Physics()+TEXT("\n");
    Job=Root/FString::FromInt(++Request);
    Start=FPlatformTime::Seconds();
    Note=Mode==TEXT("restart")?TEXT("Новый расчёт с начала…"):TEXT("Подготовка комплекта…");
    if (IFileManager::Get().MakeDirectory(*Job,true) && WriteFile(Job/TEXT("request"),Data)) return true;
    --Request;
    Job.Reset();
    Note=TEXT("Не удалось записать запрос");
    return false;
}
