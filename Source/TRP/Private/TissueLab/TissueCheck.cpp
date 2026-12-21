#include "TissueModel.h"
#if WITH_EDITOR
#include "Misc/FileHelper.h"

namespace TRPTissue
{
static bool SettingsTest(FSettings& S,const FString& Dir)
{
    const FString File=Dir/TEXT("roundtrip.json");
    S.Mode=Morph;
    for (int Z=0;Z<NZone;++Z) for (int J=0;J<count;++J)
        S.V[Z][J]=FMath::Lerp(Spec[J].Min,Spec[J].Max,(Z+1)*.1f);
    FSettings Copy;
    if (!S.Save(File) || !Copy.Load(File) || Copy.Mode!=S.Mode || FMemory::Memcmp(S.V,Copy.V,sizeof(S.V))) return false;
    const FString Bad=Dir/TEXT("incomplete.json");
    if (!FFileHelper::SaveStringToFile(TEXT("{}"),*Bad) || Copy.Load(Bad) ||
        Copy.Mode!=S.Mode || FMemory::Memcmp(S.V,Copy.V,sizeof(S.V))) return false;
    S=FSettings();
    return true;
}

static bool InspectControls(FModel& L,const FString& Dir)
{
    FString Rows=TEXT("zone,control,change_mm,other_mm\n");
    auto& S=L.Settings;
    const int32 Clip=L.Keys.IndexOfByKey(TEXT("motion"));
    // Preserve the state of the other regions. Each perturbation starts at rest.
    TArray<FVector3f> Reference;
    for (int Z=-1;Z<NZone;++Z)
    {
        for (int J=0;J<(Z<0?1:count);++J)
        {
            S.Preset(2);
            S.Mode=Boost;
            const float Changes[count]={3,8,.65f,2,2,.1f,.85f,.35f,1.7f};
            if (Z>=0) S.V[Z][J]=Changes[J];
            const bool Stateful=Z<0 || J==frequency || J==damping;
            if (Stateful)
            {
                if (!L.Start(Clip)) return false;
                // Advance only the moving start of the S squat after a fresh standing pose.
                L.Frame=120;
                if (!L.Pose(true)) return false;
                while (L.Frame<129) if (!L.Advance()) return false;
            }
            else if (!L.Apply()) return false;
            if (Z<0) { Reference=L.Delta; continue; }
            float Changed=0,Other=0;
            for (int I=0;I<NActive;++I)
            {
                bool Affected=false;
                for (int K=L.Body.Starts[I];K<L.Body.Starts[I+1];++K)
                    Affected|=L.Body.Group[L.Body.Links[K].K]==Z;
                float& Max=Affected?Changed:Other;
                Max=FMath::Max(Max,(L.Delta[I]-Reference[I]).Size()*10);
            }
            Rows+=FString::Printf(TEXT("%d,%s,%.8f,%.8f\n"),Z,Spec[J].Key,Changed,Other);
            if (Other>.001f) return false;
            // Restore the controller history before the next immediate control.
            if (Stateful)
            {
                S.Reset();
                if (!L.Start(Clip)) return false;
                L.Frame=120;
                if (!L.Pose(true)) return false;
                while (L.Frame<129) if (!L.Advance()) return false;
            }
        }
    }
    return FFileHelper::SaveStringToFile(Rows,*(Dir/TEXT("independence.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

// V03.5. One shared controller history for all surface samples at the same pose.
// Store absolute corrections including gravity. Consumers subtract layer zero.
static bool CaptureContactLayers(FModel& L,const FString& Dir)
{
    for (int B=0;B<L.Profiles.Num();++B)
    {
        L.Settings=FSettings();
        if (!L.Select(B)) return false;
        for (const TCHAR* Name:{TEXT("stand"),TEXT("arms_up"),TEXT("fast"),TEXT("turn"),TEXT("reach"),TEXT("bend")})
        {
            const int C=L.Keys.IndexOfByKey(FString(Name));
            L.Settings=FSettings();
            if (C==INDEX_NONE || !L.Start(C)) return false;
            const FString Path=Dir/(L.Profiles[B]+TEXT("_")+Name+TEXT(".bin"));
            TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*Path));
            if (!Out) return false;
            int32 Frames=L.Last()+1;
            *Out << Frames;
            Out->Serialize(L.Body.Active.GetData(),NActive*sizeof(int32));
            for (int32 I=0;I<Frames;++I)
            {
                if (I && !L.Advance()) return false;
                Out->Serialize(L.Body.Clips[C].Data.GetData()+I*L.Body.NBone,L.Body.NBone*sizeof(FMatrix34));
                Out->Serialize(L.Base.GetData(),NV*sizeof(FVector3f));
                for (int Layer=0;Layer<3;++Layer)
                {
                    L.Settings.Preset(Layer==2?3:2);
                    if (!Layer) for (auto& Row:L.Settings.V) Row[amplitude]=0;
                    if (!L.Apply()) return false;
                    Out->Serialize(L.Delta.GetData(),NActive*sizeof(FVector3f));
                }
                L.Settings.Preset(2);
            }
            if (!Out->Close()) return false;
        }
    }
    return true;
}

bool CaptureHistory(FModel& L,const FString& Dir);
bool CheckStream(FModel& L,const FString& Dir);
bool Check(FModel& L,const FString& Dir)
{
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPMotionStream"))) return CheckStream(L,Dir);
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPTissueHistory"))) return CaptureHistory(L,Dir);
    auto& S=L.Settings;
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPTissueLayerCapture"))) return CaptureContactLayers(L,Dir);
    if (!SettingsTest(S,Dir) || !InspectControls(L,Dir)) return false;
    for (int B=0;B<L.Profiles.Num();++B)
    {
        if (!L.Select(B)) return false;
        const bool IsS=L.Profiles[B]==TEXT("S");
        for (int C=0;C<L.Keys.Num();++C)
        {
            const FString Key=L.Keys[C];
            const bool Roll=Key==TEXT("roll"), Motion=Key==TEXT("motion");
            const bool Full=Roll || Motion;
            const FString Stem=Dir/(L.Profiles[B]+TEXT("_")+Key);
            S=FSettings();
            if (!L.Start(C)) return false;
            if (!Full)
            {
                L.Frame=L.Last()/2;
                if (!L.Pose(true) || !L.Advance()) return false;
                continue;
            }
            auto Out=TUniquePtr<FArchive>(IFileManager::Get().CreateFileWriter(*(Stem+TEXT(".bin"))));
            if (!Out) return false;
            FString Rows=TEXT("frame,mode,preset,rms_mm,peak_mm,chest,abdomen,flank,back,glute,thigh,upperarm,forearm,calf\n");
            for (int F=0;F<=L.Last();++F)
            {
                if (F && !L.Advance()) return false;
                const bool Sample=Roll ? (F==108 || F==200 || F==384 || F==470 || F==530) :
                    (IsS ? (F==128 || F==165 || F==186 || F==277 || F==347 || F==366) :
                           (F==67 || F==94 || F==172 || F==193 || F==232 || F==247));
                if (Sample)
                {
                    int32 Number=F;
                    *Out << Number;
                    Out->Serialize(L.Base.GetData(),NV*sizeof(FVector3f));
                }
                for (int K=0;K<3;++K)
                {
                    S.Mode=K;
                    for (int P=0;P<5;++P)
                    {
                        S.Preset(FMath::Min(P,3));
                        if (Roll) for (auto& Row:S.V) Row[extra]=0;
                        if (P==4) for (auto& Row:S.V) Row[limit]=5.f;
                        if (!L.Apply() || (P==0 && L.Peak!=0) || L.Peak>(P==4?5.001f:100.001f)) return false;
                        double D=0;
                        for (auto V:L.Delta) D+=V.SizeSquared();
                        Rows+=FString::Printf(TEXT("%d,%d,%d,%.6f,%.6f"),F,K,P,10*FMath::Sqrt(D/NActive),L.Peak);
                        for (float V:L.PeakZone) Rows+=FString::Printf(TEXT(",%.6f"),V);
                        Rows+=TEXT("\n");
                        if (Sample && (P==2 || P==3)) Out->Serialize(L.Delta.GetData(),NActive*sizeof(FVector3f));
                    }
                }
            }
            if (!Out->Close() || !FFileHelper::SaveStringToFile(Rows,*(Stem+TEXT(".csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_TISSUE_RANGE %s frames=%d"),*Stem,L.Last()+1);
        }
    }
    return true;
}
}
#endif
