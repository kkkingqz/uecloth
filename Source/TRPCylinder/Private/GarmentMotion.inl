// 8.6. The cloth at t-1 and its matching reference skin drive the next step.
#include "TissueMovement.h"
#include "GarmentMotion.h"
namespace HybridCloth
{
struct FMotionLayer
{
    FReleaseSkin Contact;
    TissueKinematics::FData Data;
    TissueKinematics::FMovement Movement;
    TArray<V> Base,Normals,ActiveNormals,Delta;
    TArray<float> Coord;
    int32 BandMode=0;

    bool Load(const FString& Path,int32 Count,const TArray<V>& Body,int32 Mode)
    {
        BandMode=Mode;
        if (!Contact.Load(Path+TEXT(".skin"),1,Count,Body.Num()) ||
            !Data.Load(Path+TEXT(".input")) || Data.N!=Body.Num()) return false;
        if (BandMode)
        {
            FStream S;
            if (!S.Load(Path+TEXT(".band")) || !S.Take(Contact.Zones,Data.N) ||
                !S.Take(Coord,Data.N) || S.Offset!=S.Data.Num()) return false;
        }
        Base.SetNumUninitialized(Data.N); Normals.SetNumUninitialized(Data.N);
        ActiveNormals.SetNumUninitialized(Data.A); Delta.SetNumUninitialized(Data.A);
        Data.Pose(0,Base,Normals,ActiveNormals);
        for (int32 I=0;I<Data.N;++I) if ((Base[I]-Body[I]).Size()>.0001f) return false;
        return true;
    }
    void Step(int32 Frame,const TArray<V>& Cloth,V* Output,float* Depth,float* Signals,bool Coupled=true)
    {
        auto& R=*Contact.T1;
        const bool Released=BandMode ? Frame>=1140 : Frame>1260;
        if (Released || BandMode==1)
        {
            for (int32 I:R.Active) R.Depth[I]*=.84f;
        }
        else if (Frame)
        {
            R.Prepare(Base.GetData(),BandMode!=0);
            if (BandMode)
            {
                const float U=FMath::Clamp((Frame-1104)/35.f,0.f,1.f);
                const float Centre=4.f*U*U*(3.f-2.f*U);
                for (int32 I:R.Active)
                    R.Load[I]=(FMath::Abs(Coord[I]-Centre)<=3.f ? .86f*FMath::Min(1.f,Frame/30.f) : 0.f)*R.In.Cap[I];
                R.Resolve(true,&Contact.Zones);
            }
            else
            {
                R.Gather(Base.GetData(),Cloth,false);
                R.Compress(true);
            }
        }
        constexpr int32 Count=TissueKinematics::Count;
        float Sum[Count]{};
        FMemory::Memzero(Signals,4*Count*sizeof(float));
        for (int32 K=0;K<Data.A;++K)
        {
            const int32 I=Data.Active[K];
            const float Ratio=R.In.Cap[I]>0 ? FMath::Max(R.Depth[I],0.f)/R.In.Cap[I] : 0;
            for (int32 J=0;J<Count;++J)
            {
                const float Weight=Data.Mask[K*Count+J];
                Signals[J]+=Weight*Ratio;
                Sum[J]+=Weight;
            }
        }
        for (int32 J=0;J<Count;++J) Signals[J]/=FMath::Max(Sum[J],1.e-6f);
        const int32 T=FMath::Min(Frame,1260);
        Data.Pose(T,Base,Normals,ActiveNormals);
        Movement.Step(Data,T,TissueKinematics::EMode::Full,ActiveNormals,Delta,Coupled ? Signals : nullptr);
        for (int32 J=0;J<Count;++J)
            for (int32 K=0;K<3;++K) Signals[Count+3*J+K]=float(Movement.Q[J][K]);
        for (int32 K=0;K<Data.A;++K) Base[Data.Active[K]]+=Delta[K];
        R.Prepare(Base.GetData(),true);
        for (int32 I:R.Active) R.Skin[I]-=R.Depth[I]*R.Normal[I];
        FMemory::Memcpy(Output,R.Skin.GetData(),Data.N*sizeof(V));
        FMemory::Memcpy(Depth,R.Depth.GetData(),Data.N*sizeof(float));
    }
};
}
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
