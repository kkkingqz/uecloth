// Included after the editor's FStudy. Each cache miss owns a fresh Chaos instance.
bool FFabricLab::Tick(UWorld* World,float Seconds)
{
    P.Camera(World,false);
    if (!Busy())
    {
        P.Advance(Seconds*P.Speed);
        if (!P.Draw()) return false;
        if (!Testing || (GShaderCompilingManager && GShaderCompilingManager->IsCompiling()) || (Delay--)>0) return true;
        return TestAction();
    }
    if (Study)
    {
        if (!Study->Tick(P,World))
        {
            Study.Reset();
            P.ProfileDir.Reset();
            Note=TEXT("Chaos остановлен. Возвращена прежняя посадка");
            Job.Reset();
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
        Note=TEXT("Ошибка примерки. Сохранена прежняя посадка");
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
    if (Action!=TEXT("hit") && Action!=TEXT("done")) return false;
    TUniquePtr<FArchive> Stream(IFileManager::Get().CreateFileReader(*(Path/TEXT("display.bin"))));
    if (!Stream || Stream->TotalSize()!=P.Stream->TotalSize()) return false;
    P.Stream=MoveTemp(Stream);
    for (auto& A:Pieces) A.Applied=A.Edit;
    P.Shown=-1;
    P.Seek(36);
    const double Elapsed=FPlatformTime::Seconds()-Start;
    Note=FString::Printf(TEXT("%s  ·  %.2f с"),Action==TEXT("hit")?TEXT("Из кэша"):TEXT("Пересчитано"),Elapsed);
    UE_LOG(LogTemp,Display,TEXT("V94_RESULT %d %s %.3f %s"),Request,*Action,Elapsed,*Path);
    Job.Reset(); Waiting=false;
    return P.Draw();
}
