// Optional stage four probe, included after the unmodified glide implementation.
namespace HybridCloth
{
bool CheckWardrobe(const FString& Dir)
{
    TArray<FString> Entries;
    if (!FFileHelper::LoadFileToStringArray(Entries,*(Dir/TEXT("cases.txt"))) || Entries.IsEmpty()) return false;
    FString Log=TEXT("case,rep,read_ms,load_with_track_ms,dress_ms,redress_ms,data_bytes,driver_bytes,restart_delta_mm,resume_delta_mm,crc\n");
    for (const FString& Line:Entries)
    {
        TArray<FString> Fields;
        if (Line.ParseIntoArray(Fields,TEXT("|"))!=3 || Fields[0].IsEmpty()) return false;
        for (TCHAR Ch:Fields[0]) if (!FChar::IsAlnum(Ch) && Ch!=TEXT('_')) return false;
        for (int32 Rep=0; Rep<3; ++Rep)
        {
            FStream File;
            const double T0=FPlatformTime::Seconds();
            if (!File.Load(Fields[1])) return false;
            const double T1=FPlatformTime::Seconds();
            FData D;
            if (!D.Load(Fields[1],Fields[2])) return false;
            const double T2=FPlatformTime::Seconds();
            FDriver Wear(D,2);
            Wear.Tick(0);
            const double T3=FPlatformTime::Seconds();
            const auto DataBytes=sizeof(D)+D.Rest.GetAllocatedSize()+D.Twist.GetAllocatedSize()
                +D.Ids.GetAllocatedSize()+D.Weld.GetAllocatedSize()+D.Weights.GetAllocatedSize()
                +D.Grid.GetAllocatedSize()+D.Map.GetAllocatedSize()+D.Keys.GetAllocatedSize()+D.Links.GetAllocatedSize();
            const auto DriverBytes=sizeof(Wear)+Wear.State.GetAllocatedSize()+Wear.X.GetAllocatedSize()
                +Wear.Visible.GetAllocatedSize()+Wear.Mean.GetAllocatedSize()+Wear.Degree.GetAllocatedSize();
            const uint32 Hash=FCrc::MemCrc32(Wear.X.GetData(),D.N*sizeof(V));
            const TArray<V> Original=Wear.X;
            for (int32 I=1; I<=430; ++I) Wear.Tick(I);
            // Mode 2 owns only these history variables. The animation system owns the frame.
            const TArray<float> State={Wear.Slide,Wear.Lift,Wear.Spin};
            const FString Checkpoint=Dir/(Fields[0]+TEXT("_")+FString::FromInt(Rep)+TEXT(".bin"));
            if (!FFileHelper::SaveArrayToFile(MakeArrayView(reinterpret_cast<const uint8*>(State.GetData()),
                    int32(sizeof(float)*3)),*Checkpoint)) return false;
            const double T4=FPlatformTime::Seconds();
            FDriver Fresh(D,2);
            Fresh.Tick(0);
            const double T5=FPlatformTime::Seconds();
            if (FMemory::Memcmp(Fresh.X.GetData(),Original.GetData(),D.N*sizeof(V))) return false;
            FStream Stored;
            float Values[3];
            FData Reload;
            if (!Reload.Load(Fields[1],Fields[2]) || !Stored.Load(Checkpoint) || !Stored.Read(Values,3)) return false;
            FDriver Continued(Reload,2);
            Continued.Slide=Values[0];
            Continued.Lift=Values[1];
            Continued.Spin=Values[2];
            float Restart=0,Resume=0;
            for (int32 I=431; I<=720; ++I)
            {
                Wear.Tick(I);
                Continued.Tick(I);
                if (I==431) Fresh.Tick(I);
                for (int32 J=0; J<D.N; ++J)
                {
                    if (I==431) Restart=FMath::Max(Restart,(Fresh.X[J]-Wear.X[J]).Size());
                    Resume=FMath::Max(Resume,(Continued.X[J]-Wear.X[J]).Size());
                    if (Wear.X[J].ContainsNaN() || Continued.X[J].ContainsNaN()) return false;
                }
            }
            if (Resume!=0 || Restart<=0) return false;
            Log+=FString::Printf(TEXT("%s,%d,%.6f,%.6f,%.6f,%.6f,%lld,%lld,%.6f,%.6f,%u\n"),
                *Fields[0],Rep+1,(T1-T0)*1000,(T2-T1)*1000,(T3-T2)*1000,(T5-T4)*1000,
                int64(DataBytes),int64(DriverBytes),Restart*10,Resume*10,Hash);
        }
    }
    return FFileHelper::SaveStringToFile(Log,*(Dir/TEXT("wardrobe.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
}
#include "GarmentCompression.inl"
