#include "Room.h"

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
