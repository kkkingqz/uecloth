#include "TissuePlayback.h"
#if WITH_EDITOR
#include "Misc/Crc.h"
#include "Misc/FileHelper.h"

namespace TRPTissue
{
namespace TimingTest
{
uint32 Signature(const FModel& L)
{
    uint32 C=FCrc::MemCrc32(L.Points.GetData(),NV*sizeof(FVector3f));
    C=FCrc::MemCrc32(L.Delta.GetData(),NActive*sizeof(FVector3f),C);
    C=FCrc::MemCrc32(L.Raw,sizeof(L.Raw),C);
    C=FCrc::MemCrc32(L.Accel,sizeof(L.Accel),C);
    return FCrc::MemCrc32(L.Extra,sizeof(L.Extra),C);
}

float Jump(const TArray<FVector3f>& A,const TArray<FVector3f>& B)
{
    float Max=0;
    for (int I=0;I<A.Num();++I) Max=FMath::Max(Max,(A[I]-B[I]).SizeSquared());
    return 10*FMath::Sqrt(Max);
}

bool Cycles(FPlayback& P,FString& Rows)
{
    auto& L=P.L;
    P.Loop=true;
    P.Rate=1;
    L.Settings=FSettings();
    for (int C=0;C<L.Keys.Num();++C)
    {
        P.Play(C,true);
        if (P.Failed) return false;
        auto Base=L.Base, Delta=L.Delta, Points=L.Points;
        const uint32 First=Signature(L);
        const int Target=FMath::Min(19,L.Last());
        P.Seek(Target);
        const uint32 Later=Signature(L);
        P.Seek(L.Last());
        const float A=Jump(Base,L.Base), B=Jump(Delta,L.Delta), D=Jump(Points,L.Points);
        for (int R=0;R<2;++R)
        {
            P.Playing=true;
            if (P.Pump(Dt)!=1 || L.Frame!=0 || Signature(L)!=First) return false;
            for (int I=0;I<Target;++I) P.Pump(Dt);
            if (P.Failed || L.Frame!=Target || Signature(L)!=Later) return false;
            P.Seek(L.Last());
        }
        Rows+=FString::Printf(TEXT("%s,%s,%d,%.6f,%.6f,%.6f,%u,%u\n"),
            *L.Profiles[L.Profile],*L.Keys[C],L.Last(),A,B,D,First,Later);
    }
    P.Loop=false;
    return !P.Failed;
}

// Compare displayed states against a sequential reference. Inject the same
// float seconds as the world tick, including a single long tick or sustained load.
bool Pacing(FPlayback& P,const FString& Key,FString& Rows,FString& Controls)
{
    auto& L=P.L;
    const int C=L.Keys.IndexOfByKey(Key);
    const bool Reach=Key==TEXT("reach"), Roll=Key==TEXT("roll");
    const int At=Roll ? 190 : 18;
    L.Settings=FSettings();
    if (Reach) { L.Settings.Mode=Boost; L.Settings.Preset(3); }
    P.Play(C,true);
    if (P.Failed) return false;
    const int N=Roll ? 216 : FMath::Min(L.Last(),120);
    TArray<uint32> Ref;
    TArray<float> Peaks;
    for (int I=0;I<=N;++I)
    {
        if (I && !L.Advance()) return false;
        Ref.Add(Signature(L));
        Peaks.Add(L.Peak);
    }
    auto Run=[&](int FPS,int Spike,float Speed)
    {
        P.Play(C,true);
        P.Rate=Speed;
        double Time=0, OldClock=0, Worst=0;
        int Old=0, Count=0, Catch=-1, Fired=-1, Largest=0, Displayed=0;
        float Visible=0, Expected=0;
        // The 5 FPS case deliberately accumulates debt. Stop at 2 s of input.
        const int Ticks=FMath::FloorToInt((N*FPS/60.)/Speed);
        for (int I=0;I<Ticks;++I)
        {
            const bool Inject=Spike && I==At;
            const int Duration=Inject ? Spike : 1;
            if (Inject) Fired=I;
            const float Seconds=float(Duration)/FPS;
            const double Next=Time+double(Duration)*60*Speed/FPS;
            if (Next>N+.00001) break;
            Time=Next;
            OldClock+=FMath::Min(Seconds,.1f)*Speed;
            while (OldClock>=Dt) { OldClock-=Dt; ++Old; }
            const int Before=L.Frame;
            P.Pump(Seconds);
            const int Ideal=FMath::FloorToInt(Time+1.e-5);
            if (P.Failed || !Ref.IsValidIndex(L.Frame) || L.Frame>Ideal || Signature(L)!=Ref[L.Frame]) return false;
            if (L.Frame!=Before) ++Displayed;
            Largest=FMath::Max(Largest,L.Frame-Before);
            const int Behind=Ideal-L.Frame;
            if (FPS>=10 && Spike==0 && Behind!=0) return false;
            Worst=FMath::Max(Worst,double(Behind));
            if (Fired>=0 && !Behind && Catch<0) Catch=I-Fired;
            Visible=FMath::Max(Visible,L.Peak);
            ++Count;
        }
        const int Ideal=FMath::FloorToInt(Time+1.e-5);
        for (int I=1;I<=Ideal;++I) Expected=FMath::Max(Expected,Peaks[I]);
        Rows+=FString::Printf(TEXT("%s,%s,%d,%d,%.2f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.5f,%.5f\n"),
            *L.Profiles[L.Profile],*Key,FPS,Spike,Speed,Count,Ideal,Old,L.Frame,int(Worst),Catch,Largest,Displayed,
            Ideal-L.Frame,Expected,Visible);
        return FPS<10 || Ideal==L.Frame;
    };
    if (!Run(30,0,1) || !Run(60,15,1)) return false;
    if (Reach)
    {
        P.Loop=true;
        P.Play(C,true);
        for (int I=1;I<=3*(L.Last()+1);++I)
        {
            P.Pump(Dt);
            if (P.Failed || L.Frame!=I%(L.Last()+1) || (L.Frame<=N && Signature(L)!=Ref[L.Frame])) return false;
        }
        P.Loop=false;
        for (int Hz:{5,10,24,60,90,120,144}) if (!Run(Hz,0,1)) return false;
        for (int Duration:{3,6,30}) if (!Run(60,Duration,1)) return false;
        for (float Scale:{.25f,.5f}) if (!Run(30,0,Scale)) return false;
    }
    P.Rate=1;
    P.Play(C,true);
    for (int I=0;I<At;++I) P.Pump(Dt);
    P.Pump(.25f);
    P.Playing=false;
    const double Debt=P.Clock;
    for (int I=0;I<60;++I) P.Pump(Dt);
    if (P.Clock!=Debt || L.Frame!=At+6 || Signature(L)!=Ref[At+6]) return false;
    P.Playing=true;
    P.Pump(Dt); P.Pump(Dt);
    if (L.Frame!=At+17 || Signature(L)!=Ref[At+17]) return false;
    P.Pump(.25f); P.Step();
    if (P.Playing || P.Clock!=0 || L.Frame!=At+24 || Signature(L)!=Ref[At+24]) return false;
    P.Seek(At);
    if (Signature(L)!=Ref[At]) return false;
    P.Playing=true;
    P.Pump(.5f);
    P.Play(C,false);
    if (P.Playing || P.Clock!=0 || Signature(L)!=Ref[0]) return false;
    P.Seek(L.Last()-2);
    P.Playing=true;
    P.Pump(.25f);
    const uint32 End=Signature(L);
    if (P.Playing || P.Clock!=0 || L.Frame!=L.Last()) return false;
    P.Seek(L.Last());
    if (Signature(L)!=End) return false;
    Controls+=FString::Printf(TEXT("%s,%s,%d,%.5f,%u,%u,%u,%u,%u\n"),*L.Profiles[L.Profile],*Key,
        At,Debt,Ref[At+6],Ref[At+17],Ref[At+24],Ref[0],End);
    return !P.Failed;
}

bool Response(FModel& L,const FString& Dir,FString& Rows)
{
    const int C=L.Keys.IndexOfByKey(TEXT("reach"));
    for (int Mode=Spring;Mode<=Morph;++Mode) for (int S=0;S<10;++S)
    {
        L.Settings.Mode=Mode;
        L.Settings.Preset(S<4?S:2);
        if (S>=4) for (auto& V:L.Settings.V)
        {
            // Two joint extremes, then each parameter on its own.
            if (S==4 || S==6) V[frequency]=1.f;
            if (S==5 || S==7) V[frequency]=10.f;
            if (S==4 || S==8) V[damping]=.04f;
            if (S==5 || S==9) V[damping]=1.5f;
        }
        if (!L.Start(C) || L.Last()!=180) return false;
        auto Last=L.Delta;
        const auto Initial=L.Delta;
        for (int I=0;I<=L.Last();++I)
        {
            if (I && !L.Advance()) return false;
            const auto D=L.Delta;
            const float Peak=L.Peak;
            int Capped=0;
            for (auto V:D) if (V.Size()>=9.99999f) ++Capped;
            const float Gain=L.Settings.V[0][amplitude];
            for (auto& V:L.Settings.V) V[amplitude]=0;
            if (!L.Apply()) return false;
            const float Dynamic=Jump(D,L.Delta);
            for (auto& V:L.Settings.V) V[amplitude]=Gain;
            Rows+=FString::Printf(TEXT("%s,%d,%d,%d,%.6f,%.6f,%.6f,%d,%.6f\n"),
                *L.Profiles[L.Profile],Mode,S,I,Peak,Dynamic,Jump(D,Last),Capped,Jump(D,Initial));
            Last=D;
        }
    }
    // Save identical skeletal inputs for the external triangle-pair diagnostic.
    TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(Dir/(L.Profiles[L.Profile]+TEXT(".bin")))));
    if (!Out) return false;
    L.Settings=FSettings();
    for (const auto* Key:{TEXT("reach"),TEXT("roll"),TEXT("fast"),TEXT("yaw")})
    {
        int Clip=L.Keys.IndexOfByKey(Key);
        if (!L.Start(Clip)) return false;
        const bool S=L.Profiles[L.Profile]==TEXT("S");
        TArray<int> Frames;
        if (Clip==C) Frames={30,42,48,51,108};
        else if (L.Keys[Clip]==TEXT("roll")) Frames={200};
        else if (L.Keys[Clip]==TEXT("fast")) Frames=S ? TArray<int>{45,66} : TArray<int>{16,37};
        else Frames=S ? TArray<int>{16,86} : TArray<int>{15,30};
        for (int F:Frames)
        {
            if (!L.Seek(F)) return false;
            *Out << Clip << F;
            Out->Serialize(L.Body.Clips[Clip].Data.GetData()+F*L.Body.NBone,sizeof(FMatrix34)*L.Body.NBone);
            Out->Serialize(L.Base.GetData(),sizeof(FVector3f)*NV);
            for (int Mode=Spring;Mode<=Morph;++Mode) for (int Level:{2,3})
            {
                L.Settings.Mode=Mode;
                L.Settings.Preset(Level);
                if (!L.Apply()) return false;
                Out->Serialize(L.Delta.GetData(),sizeof(FVector3f)*NActive);
            }
        }
    }
    return Out->Close() && !Out->IsError();
}
}

bool Timing(FPlayback& P,const FString& Dir)
{
    auto& L=P.L;
    if (!L.Keys.Contains(TEXT("reach"))) return false;
    FString Boundaries=TEXT("body,clip,last,base_jump_mm,delta_jump_mm,skin_jump_mm,start_crc,later_crc\n");
    FString Rows=TEXT("body,clip,hz,long_tick_in_60ths,rate,ticks,ideal,old,actual,max_lag_frames,recovery_ticks,max_step,distinct,end_lag_frames,peak_mm,shown_peak_mm\n");
    FString Controls=TEXT("body,clip,at,paused_debt,pause_crc,resumed_crc,manual_crc,reset_crc,end_crc\n");
    FString Trace=TEXT("body,mode,preset,frame,total_mm,dynamic_mm,step_mm,capped,from_first_mm\n");
    for (int B=0;B<L.Profiles.Num();++B)
    {
        if (!L.Select(B) || !TimingTest::Cycles(P,Boundaries)) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_CYCLES %s"),*L.Profiles[B]);
        for (const auto* Key:{TEXT("reach"),TEXT("fast"),TEXT("yaw"),TEXT("roll")})
        {
            if (!TimingTest::Pacing(P,Key,Rows,Controls)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_PACING %s %s"),*L.Profiles[B],Key);
        }
        if (!TimingTest::Response(L,Dir,Trace)) return false;
    }
    return FFileHelper::SaveStringToFile(Boundaries,*(Dir/TEXT("cycles.csv"))) &&
        FFileHelper::SaveStringToFile(Rows,*(Dir/TEXT("pacing.csv"))) &&
        FFileHelper::SaveStringToFile(Controls,*(Dir/TEXT("controls.csv"))) &&
        FFileHelper::SaveStringToFile(Trace,*(Dir/TEXT("trace.csv")));
}
}
#endif
