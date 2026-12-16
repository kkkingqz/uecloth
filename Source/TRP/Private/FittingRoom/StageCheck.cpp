#include "Room.h"
#include "Widgets/SWidget.h"

namespace TRPRoom
{
#define STAGE_CHECK(X) do { if (!(X)) { UE_LOG(LogTemp,Error,TEXT("TRP_STAGE_FAILURE line=%d mode=%s pair=%d"),__LINE__,*Data.Mode,Pair); return false; } } while(0)
bool FRoom::CheckStage8()
{
    const bool All=FParse::Param(FCommandLine::Get(),TEXT("TRPAllPairs"));
    for (auto& Lab:Labs)
    {
        if (Lab.Key==TEXT("catalog")) continue;
        STAGE_CHECK(Switch(Lab.Key));
        auto UI=Panel(*this);
        UI->SlatePrepass(1);
        int32 Tested=0, Valid=0;
        TSet<FString> Cuts;
        for (int32 I=0;I<Data.Pairs.Num();++I)
        {
            const FString Cut=Data.Garments[Data.Pairs[I].Garment].Key;
            if (!Data.Grid() && !All && Cuts.Contains(Cut)) continue;
            Cuts.Add(Cut);
            for (int32 K=0;K<(Data.Grid()?4:1);++K)
            {
                Options.Material=K;
                STAGE_CHECK(Load(I,{}));
                if (Data.Grid())
                {
                    Valid+=Sim->Placed;
                    STAGE_CHECK(Sim->Placed==bool(Sim->Cloth.Num()));
                }
                else
                {
                    Step();
                    STAGE_CHECK(!Failed && Sim->StepMs>0);
                }
                for (const auto& X:Display.Points) STAGE_CHECK(!X.ContainsNaN());
                ++Tested;
            }
        }
        if (Data.Grid()) STAGE_CHECK(Tested==320 && Valid==270);
        UE_LOG(LogTemp,Display,TEXT("TRP_STAGE_PAIRS %s checked=%d placed=%d"),*Lab.Key,Tested,Valid);
        if (Data.Grid()) continue;
        if (Lab.Key==TEXT("volume"))
        {
            for (int32 Method=1;Method<=3;++Method)
            {
                Options.Response=Method;
                Options.Deep=Method==3;
                STAGE_CHECK(Load(0,{}));
                Play(0);
                for (int32 K=0;K<330;++K) Step();
                const float Peak=Sim->DepthMm, Edge=Sim->RiseMm;
                for (int32 K=0;K<120;++K) Step();
                STAGE_CHECK(!Failed && Ended && Peak>0 && Sim->DepthMm<Peak*.01f);
                UE_LOG(LogTemp,Display,TEXT("TRP_STAGE_VOLUME mode=%d depth=%.3f rise=%.3f"),Method,Peak,Edge);
            }
        }
        if (Data.Upper())
        {
            STAGE_CHECK(Load(0,{}));
            for (int32 I=0;I<Data.Clips.Num();++I)
            {
                Play(I);
                float Peak=0;
                for (int32 K=Data.Clips[I].Start;K<Data.Clips[I].End;++K)
                {
                    Step();
                    Peak=FMath::Max(Peak,Sim->TravelMm);
                }
                STAGE_CHECK(!Failed && Peak>0);
            }
            const int32 Top=Data.Pairs.IndexOfByPredicate([](const FPair& P){return P.File.Contains(TEXT("teagan32_A"));});
            STAGE_CHECK(Load(Top,{}));
            auto First=Sim->Cloth;
            Play(1);
            for (int32 K=0;K<36;++K) Step();
            STAGE_CHECK(!Failed && First!=Sim->Cloth && Load(Top,{}) && First==Sim->Cloth);
            if (Lab.Key==TEXT("motion"))
            {
                STAGE_CHECK(Load(1,{}) && Sim->Kind==TEXT("slide"));
                Play(5);
                for (int32 K=0;K<456;++K) Step();
                STAGE_CHECK(!Failed && Ended && Sim->DepthMm<.001f);
            }
            else
            {
                const int32 L=Data.Pairs.IndexOfByPredicate([](const FPair& P){return P.File==TEXT("combo_teagan32_L");});
                Options.Straight=true;
                STAGE_CHECK(Load(L,{}) && Options.Straight);
                Play(2);
                for (int32 K=0;K<78;++K) Step();
                STAGE_CHECK(!Failed && Frame==78);
                Options.Straight=false;
            }
            if (All && Lab.Key==TEXT("combo"))
            {
                Options.Fresh=true;
                STAGE_CHECK(Load(Top,{}) && Warmup==300);
                for (int32 K=0;K<300;++K) Step();
                STAGE_CHECK(!Failed && Warmup==0);
            }
        }
        else if (Lab.Key==TEXT("search") || Lab.Key==TEXT("bounded"))
        {
            STAGE_CHECK(Load(0,{}));
            Play(0);
            for (int32 K=0;K<330;++K) Step();
            STAGE_CHECK(!Failed && Ended && Sim->DepthMm>0);
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_STAGE_OK %s"),*Lab.Key);
    }
    STAGE_CHECK(CheckWardrobe());
    UE_LOG(LogTemp,Display,TEXT("TRP_STAGE_COMPLETE"));
    return true;
}
#undef STAGE_CHECK
}
