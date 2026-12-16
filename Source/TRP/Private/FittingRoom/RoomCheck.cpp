#include "Room.h"
#include "Misc/FileHelper.h"
#include "ProceduralMeshComponent.h"

namespace TRPRoom
{
#define ROOM_CHECK(X) do { if (!(X)) { UE_LOG(LogTemp,Error,TEXT("Room check line %d"),__LINE__); return false; } } while(0)
bool FRoom::Exercise()
{
    // Never touch the operator's profiles, including when checking a packaged build.
    ProfileDir=FPaths::ProjectSavedDir()/TEXT("RoomCheck")/FGuid::NewGuid().ToString();
    ROOM_CHECK(!Busy() && !Failed && !Paused && !Loop && !Pending());
    const TArray<FVector3f> Neutral=Sim->Body;
    Tick(1);
    ROOM_CHECK(Neutral==Sim->Body && Sim->StepMs==0);
    for (int32 I=0;I<FieldCount;++I)
    {
        const auto& F=Fields[I];
        ROOM_CHECK(F.Min<F.Default && F.Default<F.Max);
        ROOM_CHECK(FMath::IsNearlyEqual(F.FromSlider(F.ToSlider(F.Default)),F.Default,.001f));
    }
    for (int32 I=0;I<Data.Pairs.Num();++I)
    {
        if (I) ROOM_CHECK(Load(I,{}));
        ROOM_CHECK(Sim->Pins>0 && Sim->Mass>0 && !Busy());
        Step();
        ROOM_CHECK(!Failed && Sim->StepMs>0);
        for (const FVector& P:Display.Points) ROOM_CHECK(!P.ContainsNaN());
        for (int32 J:{0,2,4,5,6}) ROOM_CHECK(Display.Parts[J].Indices.Num()>0);
        UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_PAIR %s substeps=4 depth=%.3f rise=%.3f ms=%.2f"),
            *Current().File,Sim->DepthMm,Sim->RiseMm,Sim->StepMs);
    }
    ROOM_CHECK(Load(0,{}));
    Camera(true);
    Display.Scroll(14);
    ROOM_CHECK(Display.Zoom<.2);
    Camera(false);
    HideCloth=true;
    ShowCloth();
    ROOM_CHECK(!Display.Mesh->IsMeshSectionVisible(4));
    HideCloth=false;
    ShowCloth();
    ROOM_CHECK(Display.Mesh->IsMeshSectionVisible(4));
    Profile(TEXT("A"),true);
    const float Mass=Sim->Mass;
    Adjust(Density,340);
    Adjust(Pressure,1.6f);
    Adjust(Cap,1.35f);
    ROOM_CHECK(Pending() && Active.V[Pressure]==1.6f && Active.V[Density]==170);
    ROOM_CHECK(Load(0,Edit) && FMath::Abs(Sim->Mass/Mass-2)<.001f && !Pending());
    for (int32 I=0;I<60;++I) Step();
    ROOM_CHECK(!Failed && !Busy());
    Profile(TEXT("B"),true);
    ROOM_CHECK(Edit.Write(ProfileDir/TEXT("roundtrip.txt"),TEXT("# test")));
    Profile(TEXT("A"),false);
    ROOM_CHECK(Edit.V[Pressure]==Fields[Pressure].Default && Edit.V[Density]==170);
    Profile(TEXT("B"),false);
    ROOM_CHECK(Edit.V[Pressure]==1.6f && Edit.V[Density]==340);
    Adjust(Gain,.035f); Adjust(Thigh,2.25f); Adjust(InertiaScale,8);
    Profile(TEXT("B"),true);
    Profile(TEXT("A"),false);
    Profile(TEXT("B"),false);
    ROOM_CHECK(Active.V[Gain]==.035f && Active.V[Thigh]==2.25f && Active.V[InertiaScale]==8);
    TArray<FString> Old;
    const FString Legacy=ProfileDir/TEXT("legacy.txt");
    ROOM_CHECK(FFileHelper::LoadFileToStringArray(Old,*(ProfileDir/TEXT("B.txt"))));
    Old.SetNum(InertiaScale+2);
    Old[0]=TEXT("TRP_PRESET_1");
    ROOM_CHECK(FFileHelper::SaveStringArrayToFile(Old,*Legacy));
    FParameters Imported;
    ROOM_CHECK(Imported.Read(Legacy) && Imported.V[Gain]==.035f && Imported.V[Thigh]==1 && Imported.V[InertiaScale]==1);
    Profile(TEXT("A"),false);
    UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_PROFILES OK"));
    for (int32 I=0;I<Data.Clips.Num();++I)
    {
        const auto& C=Data.Clips[I];
        const int32 Length=C.End-C.Start;
        Play(I);
        Pause();
        Tick(1);
        ROOM_CHECK(Frame==0 && Paused);
        Step();
        ROOM_CHECK(Frame==1 && Paused);
        Pause();
        Loop=I==0;
        float TravelCm=0;
        for (int32 J=1;J<Length;++J)
        {
            Tick(1.f/60);
            ROOM_CHECK(!Failed);
            if (J==Length/3)
                for (int32 K=0;K<Neutral.Num();++K)
                    TravelCm=FMath::Max(TravelCm,(Neutral[K]-Sim->Body[K]).Size());
        }
        ROOM_CHECK(TravelCm>1 && Frame==0 && (Loop ? Clip==I : Clip==INDEX_NONE));
        if (Loop)
        {
            Tick(1.f/60);
            ROOM_CHECK(Frame==1 && Clip==I);
            Loop=false;
            ROOM_CHECK(Load(Pair,Active) && !Busy() && Neutral==Sim->Body);
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_CLIP %s steps=%d travel=%.2f"),*C.Key,Length,TravelCm);
    }
    return true;
}
#undef ROOM_CHECK
}
