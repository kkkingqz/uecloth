#include "NativeCuff.h"
#include "Misc/FileHelper.h"

namespace TRPNative
{
// Anny export is row-major, 96 points per ring, axial pitch 2.5 mm.
// Preserve orientation by mapping the export axes (X,Y,Z) to (Z,X,Y).
static bool ReadSurface(const FString& File, int32 Rows, TArray<FVector3f>& Pose)
{
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines, *File)) return false;
    int32 I = 0;
    for (const auto& Line : Lines)
    {
        if (!Line.StartsWith(TEXT("v "))) continue;
        const int32 V = I++;
        if ((V / 96) % 4 || V % 3) continue;
        TArray<FString> Fields;
        if (Line.ParseIntoArrayWS(Fields) != 4) return false;
        const FVector3f X(FCString::Atof(*Fields[3]), FCString::Atof(*Fields[1]), FCString::Atof(*Fields[2]));
        if (X.ContainsNaN()) return false;
        Pose.Add(X);
    }
    return I == ((Rows - 1) * 4 + 1) * 96;
}

static bool Compare(const FString& Dir, const TArray<FVector3f>& Pose)
{
    for (const FString& Name : {FString(TEXT("cloth")), FString(TEXT("cloth-basic")), FString(TEXT("flesh")), FString(TEXT("spheres"))})
    {
        if (Name == TEXT("spheres") && !Pose.IsEmpty()) continue;
        FString Data(TEXT("solver,rest_cm,contact,step,id,x_cm,y_cm,z_cm\n"));
        for (float Rest : {30.f, 27.f})
        {
            for (bool Contact : {false, true})
            {
                UE_LOG(LogTemp, Display, TEXT("TRP_NATIVE_START %s %.0f %d"), *Name, Rest, int(Contact));
                const FTrial Trial{Name, Rest, Contact, Data, Pose};
                const double Start = FPlatformTime::Seconds();
                if (!(Name.StartsWith(TEXT("cloth")) ? RunCloth(Trial) : RunFlesh(Trial))) return false;
                UE_LOG(LogTemp, Display, TEXT("TRP_NATIVE_DONE %s %.0f %d %.4f s"), *Name, Rest, int(Contact),
                    FPlatformTime::Seconds() - Start);
            }
        }
        if (!FFileHelper::SaveStringToFile(Data, *(Dir / ((Pose.IsEmpty() ? Name : TEXT("anny-") + Name) + TEXT(".csv"))),
            FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    }
    return true;
}

bool Capture(const FString& Dir)
{
    TArray<FVector3f> Pose;
    if (!Compare(Dir, Pose)) return false;
    UE_LOG(LogTemp, Display, TEXT("TRP_NATIVE_ANNY"));
    return ReadSurface(Dir / TEXT("arm-base.obj"), SkinRows, Pose)
        && ReadSurface(Dir / TEXT("cuff-base.obj"), BandRows, Pose)
        && Pose.Num() == SkinCount + BandCount && Compare(Dir, Pose);
}
}
