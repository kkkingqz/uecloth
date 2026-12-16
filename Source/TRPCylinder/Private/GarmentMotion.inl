// 8.6. The cloth at t-1 and its matching reference skin drive the next step.
#include "GarmentMotion.h"
FMotionStep MakeGarmentMotion(const FString& Path,int32 Count,const TArray<FVector3f>& Body,int32 BandMode,bool Coupled,const TArray<float>& StartDepth)
{
    auto State=MakeShared<HybridCloth::FMotionLayer>();
    if (!State->Load(Path,Count,Body,BandMode)) return {};
    if (!StartDepth.IsEmpty())
    {
        if (StartDepth.Num()!=Body.Num()) return {};
        State->Contact.T1->Depth=StartDepth;
    }
    return [State,Coupled](int32 Frame,const TArray<FVector3f>& Cloth,FVector3f* Output,float* Depth,float* Signals)
    {
        State->Step(Frame,Cloth,Output,Depth,Signals,Coupled);
    };
}

#include "Async/Async.h"
namespace HybridCloth
{
static bool ReplayCase(const FString& Dir,const FString& Name)
{
    TArray<FString> Parts;
    Name.ParseIntoArray(Parts,TEXT("_"));
    if (Parts.Num()!=4 || Parts[2]!=TEXT("moving")) return false;
    const FString Key=Dir/(Parts[0]+TEXT("_")+Parts[1]);
    FStream Input;
    int32 H[4],Marks[7];
    TArray<V> X,Body;
    if (!Input.Load(Key+TEXT(".bin")) || !Input.Read(H,4) || H[0]<=0 || H[0]>60000 ||
        !Input.Take(X,H[0]) || !Input.Take(Body,H[1])) return false;
    FStream Points;
    if (!Points.Load(Key+TEXT(".marks")) || !Points.Read(Marks,7)) return false;
    for (int32 M:Marks) if (!Body.IsValidIndex(M)) return false;
    FMotionLayer With,Without;
    if (!With.Load(Key,H[0],Body,0) || !Without.Load(Key,H[0],Body,0)) return false;
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*(Dir/(Name+TEXT(".bin")))));
    TUniquePtr<FArchive> Output(IFileManager::Get().CreateFileWriter(*(Dir/(Name+TEXT(".replay")))));
    if (!File || !Output) return false;
    TArray<V> Stored;
    Stored.SetNumUninitialized(H[1]);
    TArray<float> Depth,Target;
    Depth.SetNumUninitialized(H[1]); Target.SetNumUninitialized(H[1]);
    for (int32 Frame=0;Frame<=1260;++Frame)
    {
        float Signals[28],Reference[28],Test[28];
        With.Step(Frame,X,Body.GetData(),Depth.GetData(),Signals);
        Without.Step(Frame,X,Stored.GetData(),Target.GetData(),Test,false);
        Output->Serialize(Test,sizeof(Test));
        for (int32 M:Marks) Output->Serialize(&Stored[M],sizeof(V));
        File->Serialize(X.GetData(),H[0]*sizeof(V));
        File->Serialize(Target.GetData(),H[1]*sizeof(float));
        File->Serialize(Reference,sizeof(Reference));
        File->Serialize(Stored.GetData(),H[1]*sizeof(V));
        if (File->IsError() || FMemory::Memcmp(Target.GetData(),Depth.GetData(),H[1]*sizeof(float)) ||
            FMemory::Memcmp(Signals,Reference,sizeof(Signals)) ||
            FMemory::Memcmp(Body.GetData(),Stored.GetData(),H[1]*sizeof(V)))
        {
            UE_LOG(LogTemp,Error,TEXT("TRP_REPLAY_MISMATCH %s %d"),*Name,Frame);
            return false;
        }
    }
    return File->Tell()==File->TotalSize() && File->Close() && Output->Close();
}

bool MotionReplay(const FString& Dir)
{
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines,*(Dir/TEXT("names.txt"))) || Lines.IsEmpty()) return false;
    for (int32 I=0;I<Lines.Num();I+=14)
    {
        const double Start=FPlatformTime::Seconds();
        TArray<TFuture<bool>> Runs;
        for (int32 J=I;J<FMath::Min(I+14,Lines.Num());++J)
        {
            for (TCHAR C:Lines[J]) if (!FChar::IsAlnum(C) && C!='_') return false;
            Runs.Add(Async(EAsyncExecution::Thread,[Dir,Name=Lines[J]](){return ReplayCase(Dir,Name);}));
        }
        bool OK=true;
        for (auto& Job:Runs) if (!Job.Get()) OK=false;
        if (!OK) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_REPLAY_BATCH %d %.3fs"),I+Runs.Num(),FPlatformTime::Seconds()-Start);
    }
    return true;
}
}
