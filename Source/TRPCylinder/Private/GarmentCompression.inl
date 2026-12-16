namespace HybridCloth
{
namespace Compression
{
struct FDriverResponse : FResponse
{
    using FResponse::FResponse;
    void Feedback()
    {
        Mass.Init(0,D.N); Correction.Init(0,D.N);
        for (int32 I:Active)
        {
            const FSample& S=Contact[I];
            if (S.Face<0) continue;
            const FFace F=In.Cloth[S.Face];
            const int32 Ids[]={F.A,F.B,F.C};
            // Follow newly freed space, push out at residual contact. Absolute correction to glide.
            for (int32 K=0;K<3;++K)
            {
                const int32 J=Ids[K];
                const float Weight=S.Bary[K]*S.Weight*Area[I];
                const float Limit=Offset[J]+S.Gap+Depth[I]-.24f;
                Correction[J]+=Weight*FMath::Min(.78f*Depth[I],Limit);
                Mass[J]+=Weight;
            }
        }
        for (int32 J=0;J<D.N;++J) Correction[J]/=(.32f+Mass[J]);
        Mass.Init(0,D.N);
        for (FLink E:D.Links) Mass[E.I]+=Correction[E.J];
        for (int32 J=0;J<D.N;++J)
            Offset[J]=FMath::Clamp(.56f*Correction[J]+.44f*Mass[J]/FMath::Max(1.f,Count[J]),-.35f,.5f);
    }
    TArray<float> Count;
    void Step(FDriver& Driver,const V* Body,bool FeedbackOn,bool ReturnVolume,bool Cheap,int32 Passes,bool Removed)
    {
        Prepare(Body,Cheap || Removed);
        if (Removed)
        {
            for (int32 I:Active) Depth[I]*=.84f;
            Offset.Init(0,D.N);
        }
        else
        {
            if (!Count.Num()) Count=Driver.Degree;
            const TArray<V>& Base=Driver.X;
            TArray<V> Trial;
            if (FeedbackOn && !Cheap) Offset.Init(0,D.N);
            for (int32 K=0;K<Passes;++K)
            {
                Gather(Body,K==0?Base:Trial,Cheap);
                if (Cheap) break;
                Compress(ReturnVolume);
                if (!FeedbackOn) break;
                Feedback();
                if (K+1<Passes)
                {
                    Trial.SetNumUninitialized(D.N);
                    for (int32 I=0;I<D.N;++I) Trial[I]=Base[I]-Offset[I]*Outward[I];
                }
            }
            if (FeedbackOn)
                for (int32 I=0;I<D.N;++I) Driver.X[I]-=Offset[I]*Outward[I];
        }
        for (int32 I:Active) Skin[I]-=Depth[I]*Normal[I];
    }
};
}
bool CheckCompression(const FString& Dir)
{
    FString Input,Track;
    if (!FParse::Value(FCommandLine::Get(),TEXT("HybridInput="),Input) ||
        !FParse::Value(FCommandLine::Get(),TEXT("HybridTrack="),Track)) return false;
    const double Start=FPlatformTime::Seconds();
    FData D;
    Compression::FInput Mesh;
    if (!D.Load(Input,Track) || !Mesh.Read(Dir,D.N)) return false;
    const double LoadMs=1000*(FPlatformTime::Seconds()-Start);
    const TCHAR* Names[]={TEXT("T0"),TEXT("S2_T1"),TEXT("B3_T1"),TEXT("B3_T1x2"),TEXT("S2_T2"),TEXT("B3_T2"),TEXT("LOD_T2")};
    FString Log=TEXT("mode,record,repeat,frame,load_ms,init_ms,cpu_ms,rss_mb,depth_mm,rise_mm,area_load_ml,offset_mm,crc\n");
    for (int32 Mode=0;Mode<7;++Mode)
    {
        const FString Out=Dir/Names[Mode];
        if (!IFileManager::Get().MakeDirectory(*Out,true)) return false;
        for (int32 Record=1;Record>=0;--Record)
        for (int32 Rep=1;Rep<=3;++Rep)
        {
            const double Init=FPlatformTime::Seconds();
            FDriver Driver(D,2);
            Compression::FDriverResponse Layer(Mesh,D);
            const double InitMs=1000*(FPlatformTime::Seconds()-Init);
            TUniquePtr<FArchive> Garment,Body;
            if (Record)
            {
                Garment.Reset(IFileManager::Get().CreateFileWriter(*(Out/FString::Printf(TEXT("trace_%d.bin"),Rep))));
                Body.Reset(IFileManager::Get().CreateFileWriter(*(Out/FString::Printf(TEXT("body_%d.bin"),Rep))));
                if (!Garment || !Body) return false;
            }
            uint32 Hash=0;
            const double Memory=double(FPlatformMemory::GetStats().UsedPhysical)/1048576.;
            for (int32 I=0;I<=960;++I)
            {
                const int32 Frame=FMath::Min(I,720);
                const V* Rigid=Mesh.Frames.GetData()+Frame*Mesh.N;
                const double Begin=FPlatformTime::Seconds();
                Driver.Tick(Frame);
                if (Mode) Layer.Step(Driver,Rigid,Mode>=2 && Mode!=4,Mode>=4,Mode==6 && I>300 && I<=450,
                                      Mode==3?2:1,I>720 && I<=840);
                for (int32 J=0;J<D.Weld.Num();++J) Driver.Visible[J]=Driver.X[D.Weld[J]];
                const double Ms=1000*(FPlatformTime::Seconds()-Begin);
                const V* Current=Mode?Layer.Skin.GetData():Rigid;
                float Depth=0,Rise=0,Offset=0;
                double Load=0;
                for (int32 J:Layer.Active)
                {
                    if (Current[J].ContainsNaN()) return false;
                    Depth=FMath::Max(Depth,Layer.Depth[J]);
                    Rise=FMath::Max(Rise,-Layer.Depth[J]);
                    Load+=Layer.Area[J]*FMath::Max(0.f,Layer.Depth[J]);
                }
                for (int32 J=0;J<D.N;++J)
                {
                    if (Driver.X[J].ContainsNaN()) return false;
                    Offset=FMath::Max(Offset,FMath::Abs(Layer.Offset[J]));
                }
                if (Record)
                {
                    Garment->Serialize(Driver.X.GetData(),sizeof(V)*D.N);
                    Body->Serialize(const_cast<V*>(Current),sizeof(V)*Mesh.N);
                }
                Hash=FCrc::MemCrc32(Driver.Visible.GetData(),sizeof(V)*D.Weld.Num(),Hash);
                Hash=FCrc::MemCrc32(Current,sizeof(V)*Mesh.N,Hash);
                Log+=FString::Printf(TEXT("%s,%d,%d,%d,%.5f,%.5f,%.6f,%.2f,%.8f,%.8f,%.8f,%.6f,%u\n"),
                    Names[Mode],Record,Rep,I,LoadMs,InitMs,Ms,Memory,10*Depth,10*Rise,Load,10*Offset,Hash);
            }
            if (Record && (!Garment->Close() || !Body->Close())) return false;
        }
        UE_LOG(LogTemp,Display,TEXT("Compression finished %s"),Names[Mode]);
        if (!FFileHelper::SaveStringToFile(Log,*(Out/TEXT("profile.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        Log=Log.Left(Log.Find(TEXT("\n"))+1);
    }
    return true;
}
}
#include "SleeveMotion.inl"
