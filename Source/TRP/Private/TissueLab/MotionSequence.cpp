#include "MotionSequence.h"
#if WITH_EDITOR
namespace TRPTissue
{
static uint32 SurfaceCRC(const TArray<FVector3f>& V)
{
    return FCrc::MemCrc32(V.GetData(),sizeof(FVector3f)*V.Num());
}

bool CheckStream(FModel& L,const FString& Dir)
{
    const bool Dump=FParse::Param(FCommandLine::Get(),TEXT("TRPStreamLayers"));
    const bool Control=FParse::Param(FCommandLine::Get(),TEXT("TRPStreamControl"));
    for (int32 B=0;B<L.Profiles.Num();++B)
    {
        L.Settings=FSettings();
        FSequence Seq;
        if (!L.Select(B) || !Seq.Read(L,L.Root/TEXT("route.txt"))) return false;
        TUniquePtr<FArchive> Out;
        if (Dump)
        {
            // Readable with the V03.5 layer reader. This is an optional diagnostic sink.
            Out.Reset(IFileManager::Get().CreateFileWriter(*(Dir/(L.Profiles[B]+TEXT("_stream.bin")))));
            if (!Out) return false;
            *Out << Seq.Frames;
            Out->Serialize(L.Body.Active.GetData(),NActive*sizeof(int32));
        }
        FString Trace=TEXT("frame,reset,matrix_crc,skin_crc,gravity_crc,spring_crc,strong_crc,rms_mm,peak_mm,delta_step_mm,capped\n");
        TArray<FVector3f> Previous,Gravity;
        int32 Step=0;
        for (const auto& Part:Seq.Parts)
        {
            // Negative control reverses every boundary decision except the initial reset.
            const bool Reset=Control && Step!=0 ? !Part.Reset : Part.Reset;
            for (int32 I=0;I<L.Body.Clips[Part.Clip].Num();++I,++Step)
            {
                if (!FSequence::Step(L,{Part.Clip,Reset},I)) return false;
                const uint32 Matrix=FCrc::MemCrc32(L.Matrices(),L.Body.NBone*sizeof(FMatrix34));
                if (Out)
                {
                    Out->Serialize(L.Body.Clips[Part.Clip].Data.GetData()+I*L.Body.NBone,L.Body.NBone*sizeof(FMatrix34));
                    Out->Serialize(L.Base.GetData(),NV*sizeof(FVector3f));
                }
                uint32 CRC[3];
                double Total=0,Peak=0,Jump=0;
                int32 Capped=0;
                for (int32 K=0;K<3;++K)
                {
                    L.Settings.Preset(K==2?3:2);
                    if (K==0) for (auto& V:L.Settings.V) V[amplitude]=0;
                    if (!L.Apply()) return false;
                    CRC[K]=SurfaceCRC(L.Delta);
                    if (Out) Out->Serialize(L.Delta.GetData(),NActive*sizeof(FVector3f));
                    if (K==0) Gravity=L.Delta;
                    if (K==1)
                    {
                        for (int32 J=0;J<NActive;++J)
                        {
                            const double D=(L.Delta[J]-Gravity[J]).SizeSquared();
                            Total+=D;
                            Peak=FMath::Max(Peak,D);
                            if (!Previous.IsEmpty())
                                Jump=FMath::Max(Jump,double((L.Delta[J]-Previous[J]).SizeSquared()));
                            if (L.Delta[J].SizeSquared()>=99.9999f) ++Capped;
                        }
                        Previous=L.Delta;
                    }
                }
                L.Settings.Preset(2);
                Trace+=FString::Printf(TEXT("%d,%d,%u,%u,%u,%u,%u,%.8f,%.8f,%.8f,%d\n"),
                    Step,int32(I==0 && Reset),Matrix,SurfaceCRC(L.Base),CRC[0],CRC[1],CRC[2],
                    10*FMath::Sqrt(Total/NActive),10*FMath::Sqrt(Peak),10*FMath::Sqrt(Jump),Capped);
            }
        }
        if ((Out && !Out->Close()) || Step!=Seq.Frames ||
            !FFileHelper::SaveStringToFile(Trace,*(Dir/(L.Profiles[B]+TEXT(".csv"))),
                FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_STREAM %s frames=%d parts=%d"),*L.Profiles[B],Step,Seq.Parts.Num());
    }
    return true;
}
}
#endif
