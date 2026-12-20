// Offline V05 hand-off only. The packaged fitting room never loads these records.
#if WITH_EDITOR
#include "CoreMinimal.h"
#include "HAL/FileManager.h"
#include "Serialization/Archive.h"

namespace TRPWaist
{
struct FSupport
{
    int32 Face;
    FVector3f Barycentric, Surface;
    float Gap, Inward;
};

struct FSnapshot
{
    int32 Frame;
    TArray<FVector3f> Cloth, SkinDelta;
    TArray<FSupport> Contact;
    float Excess[8]; // Sector lengths relative to their flat waistband lengths.
    int32 Winding[8];
    float BeltU[8]; // -1 if the crossing is ambiguous or missing.
};

static bool Indices(FArchive& Ar,TArray<int32>& Out,int32 N,int32 Limit)
{
    Out.SetNumUninitialized(N);
    Ar.Serialize(Out.GetData(),int64(N)*sizeof(int32));
    if (Ar.IsError()) return false;
    for (int32 Id:Out) if (Id<0 || Id>=Limit) return false;
    return true;
}

static bool Vectors(FArchive& Ar,TArray<FVector3f>& Out,int32 N)
{
    static_assert(sizeof(FVector3f)==12);
    Out.SetNumUninitialized(N);
    Ar.Serialize(Out.GetData(),int64(N)*12);
    if (Ar.IsError()) return false;
    for (const auto& P:Out) if (P.ContainsNaN()) return false;
    return true;
}

static double Length(const TArray<FVector3f>& P,const TArray<int32>& Ring)
{
    double Sum=0;
    for (int32 I=0;I<Ring.Num();++I)
        Sum+=FVector3f::Dist(P[Ring[I]],P[Ring[(I+1)%Ring.Num()]]);
    return Sum;
}

static bool Read(const FString& Path,int32& Frames)
{
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*Path));
    if (!File) return false;
    FArchive& Ar=*File;
    int32 Magic=0, V=0, F=0, H=0, B=0, R=0, S=0, N=0, Original=0;
    float Flat=0, Target=0;
    Ar << Magic << V << F << H << B << R << S << N << Original << Flat << Target;
    if (Ar.IsError() || Magic!=0x35425054 || V<1 || V>100000 || F<1 || F>200000 ||
        H<3 || H>V || B<1 || B>V || R<0 || R>V || S<1 || S>68558 ||
        N<1 || N>1024 || Original<1 || Original>V ||
        !FMath::IsFinite(Flat) || Flat<=0 || !FMath::IsFinite(Target) || Target<0) return false;
    TArray<int32> Tri,Top,Band,Ring,SkinIds;
    if (!Indices(Ar,Tri,F*3,V) || !Indices(Ar,Top,H,V) || !Indices(Ar,Band,B,V) ||
        !Indices(Ar,Ring,R,V) || !Indices(Ar,SkinIds,S,68558)) return false;
    for (int32 Id:Ring) if (Id<Original) return false;
    int32 Last=-1;
    FSnapshot State;
    State.Contact.SetNum(B);
    for (int32 K=0;K<N;++K)
    {
        float Edge=0,Belt=0;
        Ar << State.Frame << Edge << Belt;
        if (Ar.IsError() || State.Frame<=Last || !FMath::IsFinite(Edge) || !FMath::IsFinite(Belt) ||
            !Vectors(Ar,State.Cloth,V) || !Vectors(Ar,State.SkinDelta,S)) return false;
        Last=State.Frame;
        // cm in the same X/Y convention as SurfacePlayback. Cross-check the closed loops.
        if (FMath::Abs(Length(State.Cloth,Top)-Edge)>.001 ||
            FMath::Abs(Length(State.Cloth,Ring)-Belt)>.001) return false;
        double Total=Flat;
        for (float& Value:State.Excess)
        {
            Ar << Value;
            if (!FMath::IsFinite(Value)) return false;
            Total+=Value;
        }
        if (FMath::Abs(Total-Edge)>.001) return false;
        for (int32& Value:State.Winding) Ar << Value;
        for (float& U:State.BeltU)
        {
            Ar << U;
            if (!FMath::IsFinite(U) || (U!=-1.f && (U<0 || U>Target+.001f))) return false;
        }
        for (int32 I=0;I<B;++I)
        {
            FSupport& C=State.Contact[I];
            Ar << C.Face << C.Barycentric << C.Surface << C.Gap << C.Inward;
            if (Ar.IsError() || C.Face<0 || C.Face>=137100 || C.Barycentric.ContainsNaN() ||
                C.Surface.ContainsNaN() || !FMath::IsFinite(C.Gap) || !FMath::IsFinite(C.Inward) ||
                FMath::Abs(C.Barycentric.X+C.Barycentric.Y+C.Barycentric.Z-1.f)>.0001f ||
                FMath::Abs(FVector3f::Dist(C.Surface,State.Cloth[Band[I]])-FMath::Abs(C.Gap))>.001f) return false;
        }
    }
    Frames+=N;
    return !Ar.IsError() && Ar.Tell()==Ar.TotalSize();
}

bool Check(const FString& Path)
{
    TArray<FString> Files;
    IFileManager::Get().FindFiles(Files,*(Path/TEXT("*.wb5")),true,false);
    int32 Frames=0;
    if (Files.IsEmpty()) return false;
    for (const auto& Name:Files)
    {
        if (!Read(Path/Name,Frames))
        {
            UE_LOG(LogTemp,Display,TEXT("TRP_WAIST_INVALID %s"),*Name);
            return false;
        }
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_WAIST_READ cases=%d frames=%d"),Files.Num(),Frames);
    return true;
}
}
#endif
