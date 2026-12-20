#pragma once
#include "TissueModel.h"
#if WITH_EDITOR
namespace TRPTissue
{
// Time is measured in source frames. A paused player keeps fractional time and
// outstanding work. A manual step or seek establishes a new timeline.
struct FPlayback
{
    FModel L;
    bool Playing=false, Loop=false, Dirty=true, Failed=false;
    double Clock=0;
    float Rate=1.f;
    void Play(int Clip,bool Active)
    {
        Failed|=!L.Start(Clip);
        Playing=Active;
        Clock=0;
        Dirty=true;
    }
    void Seek(int N)
    {
        Playing=false;
        Clock=0;
        Failed|=!L.Seek(N);
        Dirty=true;
    }
    void Advance(bool Surface=true)
    {
        if (L.Frame<L.Last()) Failed|=!L.Advance(Surface);
        else if (Loop) Failed|=!L.Start(L.Clip);
        else Playing=false;
        Dirty=true;
    }
    void Step()
    {
        Playing=false;
        Clock=0;
        Advance();
    }
    int Pump(float Seconds)
    {
        if (!Playing || !(Seconds>0) || !FMath::IsFinite(Seconds)) return 0;
        Clock+=double(Seconds)*60.*Rate;
        const int Due=FMath::FloorToInt(FMath::Min(6.,Clock+1.e-5));
        int Steps=0;
        while (Steps<Due && Playing && !Failed)
        {
            ++Steps;
            // Every solver update runs, even if the display skips a pose.
            Advance(Steps==Due || L.Frame+1==L.Last());
        }
        Clock=Playing ? Clock-Steps : 0;
        return Steps;
    }
};
bool Timing(FPlayback& P,const FString& Dir);
}
#endif
