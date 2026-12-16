#include "Room.h"
#include "Misc/FileHelper.h"

namespace TRPRoom
{
bool FRoom::Switch(const FString& Mode)
{
    FCatalog Next;
    if (!Next.Load(Data.Root,Mode)) return false;
    auto Old=MoveTemp(Data);
    const auto Prior=Options;
    Options=FOptions();
    if (Mode==TEXT("bounded") || Mode==TEXT("search")) Options.Response=1;
    int32 Desired=0;
    if (Sim)
    {
        const auto& Prev=Old.Pairs[Pair];
        const auto& Body=Old.Bodies[Prev.Body].Key;
        const auto& Garment=Old.Garments[Prev.Garment].Key;
        int32 Best=-1;
        for (int32 I=0;I<Next.Pairs.Num();++I)
        {
            const auto& P=Next.Pairs[I];
            const int32 Score=2*(Next.Bodies[P.Body].Key==Body)+(Next.Garments[P.Garment].Key==Garment);
            if (Score>Best) {Best=Score; Desired=I;}
        }
    }
    Data=MoveTemp(Next);
    if (!Load(Desired,Active))
    {
        Data=MoveTemp(Old);
        Options=Prior;
        return false;
    }
    PreferredMethod.Reset();
    Loop=HideCloth=false;
    ShowCloth();
    Camera(false);
    Refresh=true;
    return true;
}
void FRoom::Configure(FOptions New)
{
    const auto Old=Options;
    const int32 Running=Clip>=0 && !Paused && !Ended && !Failed ? Clip : INDEX_NONE;
    Options=New;
    if (!Load(Pair,Active)) { Options=Old; return; }
    if (New.Track!=Old.Track) Data.Clips=Source(Track())->Clips;
    if (Running>=0) Play(Running);
    Refresh=true;
}
void FRoom::Aim(int32 Part)
{
    Display.View(true);
    Display.StudioHeight=Part==1?60:78;
    const FVector Focus[]={FVector(0,0,30),FVector(-32,-7,28),FVector(0,0,16)};
    Model.Center=Focus[Part]+FVector(0,0,Sim->Ground);
    if (Part==1) Display.Angle=-42;
}
}

namespace TRPRoom
{
void FRoom::ReadResults()
{
    TArray<FString> Lines;
    const auto Path=Data.Root/TEXT("comparisons.txt");
    if (!FPaths::FileExists(Path) || !FFileHelper::LoadFileToStringArray(Lines,*Path)) return;
    for (const auto& Line:Lines)
    {
        FString Key,Summary;
        if (Line.Split(TEXT("|"),&Key,&Summary))
            Results.Add(Key,Summary.Replace(TEXT("~"),TEXT("\n")));
    }
}

bool FRoom::RunPull(bool Drive)
{
    if (Pending() || Data.Mode!=TEXT("motion") || BodyKey()!=TEXT("A") ||
        (GarmentKey()!=TEXT("teagan32") && GarmentKey()!=TEXT("teagan34"))) return false;
    const auto Old=Options;
    Options=FOptions();
    Options.Response=TrialResponse;
    FParameters P;
    P.V[Warp]=P.V[Weft]=TrialK;
    P.V[Bias]=TrialK*.4f;
    P.V[Friction]=TrialMu*.01f;
    if (!Load(Pair,P,Drive?1:0)) { Options=Old; return false; }
    Data.Clips=Source(TEXT("motion"))->Clips;
    Aim(0);
    Display.Angle=180;
    Display.StudioHeight=130;
    Refresh=true;
    return true;
}

bool FRoom::OscillationPreset(int32 Id)
{
    if (Id<0 || Id>5 || !Data.Animated() || Pending()) return false;
    FParameters P;
    P.V[Gain]=Id==3?5.f:2.5f;
    P.V[Drag]=Id==2?.25f:.45f;
    P.V[Frequency]=Id==4?.65f:Id==5?1.15f:.85f;
    const auto Old=Options;
    Options=FOptions();
    Options.Track=Lookup(TEXT("catalog"),BodyKey(),TEXT("bare"))>=0?TEXT("catalog"):Track();
    Options.Coupled=Id!=1;
    if (!Load(Pair,P)) { Options=Old; return false; }
    Data.Clips=Source(Track())->Clips;
    Refresh=true;
    Kick(false);
    ArchiveOsc=Id;
    if (!Warmup) Settle=120;
    return true;
}
}
