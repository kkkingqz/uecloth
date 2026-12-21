#include "TissueModel.h"
#if WITH_EDITOR
#include "Misc/FileHelper.h"

namespace TRPTissue
{
// Compare the live, uninterrupted controller with restarts on the same input.
// A zero amplitude keeps the gravity field and the corrected skinned base.
bool CaptureHistory(FModel& L,const FString& Dir)
{
    for (int32 B=0;B<L.Profiles.Num();++B)
    {
        L.Settings=FSettings();
        if (!L.Select(B)) return false;
        TArray<FString> Lines;
        if (!FFileHelper::LoadFileToStringArray(Lines,*(L.Root/(L.Profiles[B]+TEXT(".txt")))) ||
            Lines.IsEmpty()) return false;
        for (int32 Variant=0;Variant<2;++Variant)
        {
            const FString Stem=Dir/(L.Profiles[B]+(Variant?TEXT("_low"):TEXT("_base")));
            TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(Stem+TEXT(".bin"))));
            if (!Out) return false;
            FString Rows=TEXT("clip,frame,steps,base_crc,rms_mm,peak_mm\n");
            int32 Previous=-1;
            L.Settings=FSettings();
            if (Variant) for (auto& V:L.Settings.V) V[damping]=.08f;
            for (const FString& Line:Lines)
            {
                TArray<FString> Fields;
                if (Line.ParseIntoArrayWS(Fields)!=3) return false;
                const int32 C=L.Keys.IndexOfByKey(Fields[0]);
                const int32 F=FCString::Atoi(*Fields[1]);
                const bool Windows=Fields[2]==TEXT("1");
                if (C<0 || C<Previous) return false;
                if (C!=Previous)
                {
                    if (!L.Start(C)) return false;
                    Previous=C;
                }
                else if (F<=L.Frame) return false;
                if (F>L.Last() || F<0) return false;
                while (L.Frame<F) if (!L.Advance(L.Frame+1==F)) return false;
                const uint32 Base=FCrc::MemCrc32(L.Base.GetData(),NV*sizeof(FVector3f));
                const auto Ref=L.Delta;
                Out->Serialize(L.Delta.GetData(),NActive*sizeof(FVector3f));
                for (auto& V:L.Settings.V) V[amplitude]=0;
                if (!L.Apply()) return false;
                Out->Serialize(L.Delta.GetData(),NActive*sizeof(FVector3f));
                for (auto& V:L.Settings.V) V[amplitude]=1;
                if (Out->IsError()) return false;
                if (!Windows) continue;
                // Full resimulation last also restores uninterrupted history for the next sample.
                for (int32 Steps:{0,1,2,6,12,24,48,90,-1})
                {
                    if (Steps>F) continue;
                    if (!L.Seek(F,Steps<0?0:F-Steps) ||
                        FCrc::MemCrc32(L.Base.GetData(),NV*sizeof(FVector3f))!=Base) return false;
                    double Sum=0,Peak=0;
                    for (int32 I=0;I<NActive;++I)
                    {
                        const double D=(Ref[I]-L.Delta[I]).SizeSquared();
                        Sum+=D;
                        Peak=FMath::Max(Peak,D);
                    }
                    if (Steps<0 && Peak!=0) return false;
                    Rows+=FString::Printf(TEXT("%s,%d,%d,%u,%.9f,%.9f\n"),*Fields[0],F,Steps,Base,
                        10*FMath::Sqrt(Sum/NActive),10*FMath::Sqrt(Peak));
                }
            }
            if (!Out->Close() || !FFileHelper::SaveStringToFile(Rows,*(Stem+TEXT(".csv")),
                FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_HISTORY %s samples=%d"),*Stem,Lines.Num());
        }
    }
    return true;
}
}
#endif
