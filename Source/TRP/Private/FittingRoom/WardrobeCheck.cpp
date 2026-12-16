#include "Room.h"

namespace TRPRoom
{
#define REQUIRE_ROOM(X) do { if (!(X)) { UE_LOG(LogTemp,Error,TEXT("TRP_WARDROBE_FAILURE line=%d fixture=%s track=%s frame=%d"),__LINE__,*Current().File,*Track(),Frame); return false; } } while (0)

bool FRoom::CheckWardrobe()
{
    REQUIRE_ROOM(Switch(TEXT("catalog")));
    REQUIRE_ROOM(Figures.Num()==20 && Wardrobe.Num()==7+Data.Garments.Num()-2);
    int32 Animated=0;
    for (const auto& B:Figures)
    {
        REQUIRE_ROOM(Choose(B.Key,TEXT("bare")) && BodyKey()==B.Key && Sim->Cloth.IsEmpty());
        if (Data.Animated()) ++Animated;
        else REQUIRE_ROOM(Data.Still() && !Moves().Num());
    }
    REQUIRE_ROOM(Animated==9);
    REQUIRE_ROOM(!Choose(TEXT("C"),TEXT("flare70")) && BodyKey()==TEXT("T"));
    REQUIRE_ROOM(Choose(TEXT("A"),TEXT("teagan32")));
    const auto PlayKey=[this](const TCHAR* TrackKey,const TCHAR* Key)
    {
        for (const auto& M:Moves())
            if (M.Track==TrackKey && Source(M.Track)->Clips[M.Index].Key==Key)
            {
                PlayFrom(M);
                return Track()==M.Track && Clip==M.Index;
            }
        return false;
    };
    Adjust(Gain,1.2f);
    Loop=true;
    REQUIRE_ROOM(PlayKey(TEXT("catalog"),TEXT("walk")));
    for (const TCHAR* Item:{TEXT("teagan32"),TEXT("simon34"),TEXT("narrow70"),TEXT("flare70"),TEXT("bare")})
    {
        REQUIRE_ROOM(Choose(TEXT("A"),Item) && GarmentKey()==Item && Loop && Active.V[Gain]==1.2f);
        REQUIRE_ROOM(Clip>=0 && Data.Clips[Clip].Key==TEXT("walk") && Frame==0);
        for (int32 I=0;I<40;++I) Step();
        REQUIRE_ROOM(!Failed && Frame==40 && Sim->TravelMm>0);
        UE_LOG(LogTemp,Display,TEXT("TRP_WARDROBE_WALK garment=%s movement=%.4f depth=%.4f"),Item,Sim->TravelMm,Sim->DepthMm);
    }
    Loop=false;
    REQUIRE_ROOM(Choose(TEXT("A"),TEXT("narrow70")));
    REQUIRE_ROOM(PlayKey(TEXT("combo"),TEXT("lean")));
    for (int32 K=0;K<156;++K) Step();
    REQUIRE_ROOM(!Failed && Clip==INDEX_NONE && Sim->Pins>0);
    REQUIRE_ROOM(Choose(TEXT("B"),TEXT("teagan34")) && PlayKey(TEXT("combo"),TEXT("turn")));
    for (int32 K=0;K<108;++K) Step();
    REQUIRE_ROOM(!Failed && Clip==INDEX_NONE);
    for (int32 K:{3,1,2,0})
    {
        auto O=Options;
        O.Kinematics=K;
        O.Response=K==3?0:K==1?1:2;
        Configure(O);
        REQUIRE_ROOM(Options.Kinematics==K && PlayKey(TEXT("motion"),TEXT("fast")));
        float Peak=0,DepthPeak=0,Outward=0;
        for (int32 I=0;I<36;++I)
        {
            Step();
            Peak=FMath::Max(Peak,Sim->TravelMm);
            DepthPeak=FMath::Max(DepthPeak,Sim->DepthMm);
            Outward=FMath::Max(Outward,Sim->RiseMm);
        }
        REQUIRE_ROOM(!Failed && (K==3 ? Peak==0 && DepthPeak==0 : Peak>0));
        REQUIRE_ROOM(K!=1 || Outward==0);
        UE_LOG(LogTemp,Display,TEXT("TRP_WARDROBE_TISSUE motion=%d response=%d peak=%.4f depth=%.4f rise=%.4f"),
            K,Options.Response,Peak,DepthPeak,Outward);
    }
    REQUIRE_ROOM(Choose(TEXT("A"),TEXT("teagan32"),TEXT("map")) && Data.Grid());
    REQUIRE_ROOM(Choose(TEXT("A"),TEXT("teagan32"),TEXT("volume")) && Data.Static());
    REQUIRE_ROOM(Choose(TEXT("A"),TEXT("teagan32"),TEXT("motion")) && Data.Animated());
    REQUIRE_ROOM(Choose(TEXT("A"),TEXT("band")) && Choose(TEXT("A"),TEXT("slide")));
    UE_LOG(LogTemp,Display,TEXT("TRP_WARDROBE_COMPLETE bodies=%d animated=%d"),Figures.Num(),Animated);
    return true;
}
bool FRoom::CheckDrape()
{
    const auto* C=Source(TEXT("drape"));
    REQUIRE_ROOM(C && C->Pairs.Num());
    int32 Good=0;
    for (const auto& P:C->Pairs)
    {
        const auto B=C->Bodies[P.Body].Key, G=C->Garments[P.Garment].Key;
        if (!Choose(B,G,TEXT("animated")) || !Data.FreshOnly() || Warmup!=300)
        {
            UE_LOG(LogTemp,Warning,TEXT("TRP_DRAPE_REJECT %s %s"),*B,*G);
            continue;
        }
        Play(Track()==TEXT("catalog")?0:1);
        float Peak=0;
        for (int32 I=0;I<336 && !Failed;++I)
        {
            Step();
            Peak=FMath::Max(Peak,Sim->TravelMm);
        }
        const bool Valid=!Failed && !Warmup && Peak>0 &&
            (Track()==TEXT("catalog")?Frame==36:Clip==INDEX_NONE);
        Good+=Valid;
        UE_LOG(LogTemp,Display,TEXT("TRP_DRAPE_PAIR %s track=%s valid=%d warmup=%d frame=%d motion=%.3f depth=%.3f"),
            *Current().File,*Track(),Valid,Warmup,Frame,Peak,Sim->DepthMm);
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_DRAPE_COMPLETE verified=%d total=%d"),Good,C->Pairs.Num());
    return Good==C->Pairs.Num();
}
#undef REQUIRE_ROOM
}
