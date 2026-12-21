// Included after the editor's FStudy. Each cache miss owns a fresh Chaos instance.
bool FFabricLab::Tick(UWorld* World,float Seconds)
{
    P.Camera(World,false);
    if (Resume)
    {
        Resume=false;
        if (IFileManager::Get().FileExists(*(Workspace/TEXT("last.txt"))))
        {
            if (ReadOutfit(true)) return true;
            Note=TEXT("Состояние недоступно · базовая посадка");
            UE_LOG(LogTemp,Warning,TEXT("V95_RESUME_INVALID"));
        }
        return RequestClip(TEXT("equip"),FString(),36);
    }
    if (!Busy())
    {
        if (!AdvanceView(Seconds)) return false;
        if (Shared && !Dirty() && FPlatformTime::Seconds()>=NextWrite)
        {
            SaveOutfit(true);
            NextWrite=FPlatformTime::Seconds()+(P.Playing?.5:.1);
        }
        if (!Testing || (GShaderCompilingManager && GShaderCompilingManager->IsCompiling()) || (Delay--)>0) return true;
        return TestAction();
    }
    if (Study)
    {
        if (!Study->Tick(P,World))
        {
            Study.Reset();
            P.ProfileDir.Reset();
            Note=Shared && Version.IsEmpty()?TEXT("Сбой Chaos · базовая посадка"):TEXT("Chaos остановлен · прежняя посадка");
            Job.Reset();
            StopIdle();
            P.Shown=-1;
            return !Testing && P.Draw();
        }
        if (Study->Index==1)
        {
            Study.Reset();
            P.ProfileDir.Reset();
            Waiting=true;
        }
        return true;
    }
    FString Status;
    if (FFileHelper::LoadFileToString(Status,*(Job/TEXT("error"))) || FPlatformTime::Seconds()-Start>600.)
    {
        UE_LOG(LogTemp,Warning,TEXT("V94_FIT_FAILED %s"),*Status);
        Job.Reset();
        Waiting=false;
        Note=Shared && Version.IsEmpty()?TEXT("Сбой примерки · базовая посадка"):TEXT("Сбой примерки · прежняя посадка");
        StopIdle();
        P.Shown=-1;
        return !Testing && P.Draw();
    }
    if (!FFileHelper::LoadFileToString(Status,*(Job/(Waiting?TEXT("done"):TEXT("ready"))))) return true;
    FString Action,Path;
    if (!Status.Split(TEXT("|"),&Action,&Path)) return false;
    if (Action==TEXT("solve") && !Waiting)
    {
        Note=TEXT("Chaos · расчёт слоёв…");
        P.ProfileDir=Path/TEXT("main");
        Study=MakeShared<Free::FStudy>();
        return true;
    }
    const bool Baseline=Shared && Action==TEXT("source");
    if (!Baseline && Action!=TEXT("hit") && Action!=TEXT("done")) return false;
    if (Shared && !FFileHelper::LoadFileToString(Version,*(Job/TEXT("version")))) return false;
    TUniquePtr<FArchive> Stream(IFileManager::Get().CreateFileReader(*(Path/(Baseline?TEXT("sf7.bin"):TEXT("display.bin")))));
    if (!Stream || Stream->TotalSize()!=P.Stream->TotalSize()) return false;
    P.Stream=MoveTemp(Stream);
    for (auto& A:Pieces) A.Applied=A.Edit;
    P.Shown=-1;
    P.Seek(Shared?ReturnFrame:36);
    const double Elapsed=FPlatformTime::Seconds()-Start;
    Note=FString::Printf(TEXT("%s  ·  %.2f с"),Baseline?TEXT("Контроль"):(Action==TEXT("hit")?TEXT("Из кэша"):TEXT("Пересчитано")),Elapsed);
    UE_LOG(LogTemp,Display,TEXT("V94_RESULT %d %s %.3f %s"),Request,*Action,Elapsed,*Path);
    Job.Reset(); Waiting=false;
    if (Mira && Mira->Enabled)
    {
        if (Mira->Idle.Bind(P)) Mira->Advance(0);
        else { StopIdle(); Note=TEXT("Нет данных Idle для комплекта"); }
    }
    if (!P.Draw()) return false;
    if (Shared)
    {
        Remember();
        SaveOutfit(true);
        Observe(Action);
    }
    return true;
}
