#include "CoreMinimal.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

#include "Garment/TissueLayer.h"
namespace HybridCloth
{
struct FWindow
{
    const FKey* Left;
    const FKey* Right;
    float T;
};
struct FState
{
    V Previous=V::ZeroVector, Speed=V::ZeroVector, Offset=V::ZeroVector, Velocity=V::ZeroVector;
    float Freedom=0;
    bool bReleased=false;
};

struct FDriver
{
    const FData& D;
    int32 Mode;
    TArray<FState> State;
    TArray<V> X,Visible,Mean;
    TArray<float> Degree;
    float Slide=0, Lift=0, Spin=0;
    int32 Changes=0, FreeCount=0;
    float Residual=0;

    FDriver(const FData& In,int32 Variant):D(In),Mode(Variant)
    {
        State.SetNum(D.N);
        X.SetNumUninitialized(D.N);
        Visible.SetNumUninitialized(D.Weld.Num());
        Mean.SetNumZeroed(D.N);
        Degree.SetNumZeroed(D.N);
        for (FLink E:D.Links) Degree[E.I]+=1;
    }

    void Tick(int32 Frame)
    {
        const FBone* M=D.Poses.GetData()+Frame*D.Bones;
        const V A=D.Angles[Frame];
        FWindow W[3];
        int32 Start=0;
        for (int32 J=0; J<3; ++J)
        {
            int32 R=Start;
            while (R+1<Start+D.Counts[J] && A[J]>D.Grid[R]) ++R;
            const float Lo=R>Start ? D.Grid[R-1]:0;
            W[J]={R>Start?&D.Keys[(R-1)*D.N]:nullptr,&D.Keys[R*D.N],
                  FMath::Clamp((A[J]-Lo)/(D.Grid[R]-Lo),0.f,1.f)};
            Start+=D.Counts[J];
        }
        // History of garment-scale degrees of freedom. Target lengths in cm.
        const float Bend=A.X/68.f;
        Slide+=(1.55f*Bend-Slide)*(1.55f*Bend>Slide?.19f:.085f);
        Spin+=(.095f*Bend-Spin)*.13f;
        Lift+=(1.25f*A.Y/22.f+.32f*A.Z/30.f-Lift)*.15f;
        Changes=FreeCount=0;
        Residual=0;
        if (Mode>=3)
        {
            FMemory::Memzero(Mean.GetData(),D.N*sizeof(V));
            for (FLink E:D.Links) Mean[E.I]+=State[E.J].Offset;
        }
        for (int32 I=0; I<D.N; ++I)
        {
            const FVertex& P=D.Map[I];
            V Guide(0);
            for (int32 K=I*8; K<I*8+8; ++K) Guide+=M[D.Ids[K]].Apply(D.Rest[I])*D.Weights[K];
            float Gap=P.Gap;
            if (Mode>=1)
            {
                for (int32 J=0; J<3; ++J)
                {
                    if (A[J]==0) continue;
                    const FWindow& Q=W[J];
                    const FKey L=Q.Left?Q.Left[I]:FKey{V(0),P.Gap};
                    const FKey R=Q.Right[I];
                    const V Delta=FMath::Lerp(L.Delta,R.Delta,Q.T);
                    Guide+=J==0?M[D.Upper].Rotate(Delta):Delta;
                    Gap+=FMath::Lerp(L.Gap,R.Gap,Q.T)-P.Gap;
                }
            }
            if (Mode>=2)
            {
                Guide+=M[D.Lower].Rotate((Spin*D.Twist[I]-Slide*D.Axis)*P.Sleeve);
                Guide+=M[D.Upper].Rotate(V(0,-.22f,1)*Lift*P.Hem);
            }
            if (Mode>=3)
            {
                FState& S=State[I];
                if (!Frame)
                {
                    S.Previous=Guide;
                    S.bReleased=P.Gap>.72f;
                    S.Freedom=P.Ease*FMath::Clamp((P.Gap-.34f)/1.2f,0.f,1.f);
                    X[I]=Guide;
                    continue; // Frame zero is the unchanged cache, before the first integration.
                }
                const bool Was=S.bReleased;
                if (Gap>.82f) S.bReleased=true;
                if (Gap<.57f) S.bReleased=false;
                Changes+=(Was!=S.bReleased);
                FreeCount+=S.bReleased;
                if (Mode==4)
                {
                    const float Target=P.Ease*FMath::Clamp((Gap-.34f)/(S.bReleased?.86f:1.56f),0.f,1.f);
                    S.Freedom+=.18f*(Target-S.Freedom);
                }
                // Semi-implicit local residual. One motion source, no blending of independent meshes.
                constexpr float Dt=1.f/60;
                const V Speed=(Guide-S.Previous)/Dt;
                const V Force=V(0,0,-981)-(Speed-S.Speed)/Dt;
                S.Previous=Guide;
                S.Speed=Speed;
                const V Neighbors=Mean[I]/FMath::Max(1.f,Degree[I]);
                S.Velocity+=Dt*(.41f*S.Freedom*Force-780*S.Offset-32*S.Velocity+1050*(Neighbors-S.Offset));
                const float Radius=FMath::Min(.95f*S.Freedom,.55f*FMath::Max(.0f,Gap-.24f));
                const V Next=(S.Offset+Dt*S.Velocity).GetClampedToMaxSize(Radius);
                S.Velocity=(Next-S.Offset)/Dt;
                S.Offset=Next;
                Residual=FMath::Max(Residual,Next.Size());
                Guide+=Next;
            }
            X[I]=Guide;
        }
    }
};

bool Run(const FString& Dir)
{
    FString Input,Track;
    int32 Mode=-1, Steps=720;
    if (!FParse::Value(FCommandLine::Get(),TEXT("HybridInput="),Input) ||
        !FParse::Value(FCommandLine::Get(),TEXT("HybridTrack="),Track) ||
        !FParse::Value(FCommandLine::Get(),TEXT("ModeTRP="),Mode) || Mode<0 || Mode>4) return false;
    FParse::Value(FCommandLine::Get(),TEXT("StepsTRP="),Steps);
    if (Steps<1 || Steps>720) return false;
    FString Log=TEXT("trace,repeat,frame,load_ms,init_ms,drive_ms,render_ms,inspect_ms,rss_mb,slide,spin,lift,changes,free_count,max_residual_cm,crc\n");
    for (int32 Trace=1; Trace>=0; --Trace)
    for (int32 Rep=1; Rep<=(Steps<720?1:3); ++Rep)
    {
        const double Start=FPlatformTime::Seconds();
        FData D;
        if (!D.Load(Input,Track)) return false;
        const double Loaded=FPlatformTime::Seconds();
        FDriver Driver(D,Mode);
        const double Ready=FPlatformTime::Seconds();
        TUniquePtr<FArchive> Writer;
        if (Trace)
        {
            Writer.Reset(IFileManager::Get().CreateFileWriter(*(Dir/FString::Printf(TEXT("trace_%d.bin"),Rep))));
            if (!Writer) return false;
        }
        const double Memory=double(FPlatformMemory::GetStats().UsedPhysical)/1048576.;
        uint32 Hash=0;
        for (int32 I=0; I<=Steps; ++I)
        {
            const double T0=FPlatformTime::Seconds();
            Driver.Tick(I);
            const double T1=FPlatformTime::Seconds();
            for (int32 J=0; J<D.Weld.Num(); ++J) Driver.Visible[J]=Driver.X[D.Weld[J]];
            const double T2=FPlatformTime::Seconds();
            for (const V& Point:Driver.X) if (Point.ContainsNaN()) return false;
            if (Trace) Writer->Serialize(Driver.X.GetData(),sizeof(V)*D.N);
            Hash=FCrc::MemCrc32(Driver.Visible.GetData(),sizeof(V)*D.Weld.Num(),Hash);
            const double T3=FPlatformTime::Seconds();
            Log+=FString::Printf(TEXT("%d,%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.2f,%.7f,%.7f,%.7f,%d,%d,%.7f,%u\n"),
                Trace,Rep,I,1000*(Loaded-Start),1000*(Ready-Loaded),1000*(T1-T0),1000*(T2-T1),1000*(T3-T2),
                Memory,Driver.Slide,Driver.Spin,Driver.Lift,Driver.Changes,Driver.FreeCount,Driver.Residual,Hash);
        }
        if (Writer && !Writer->Close()) return false;
    }
    return FFileHelper::SaveStringToFile(Log,*(Dir/TEXT("profile.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
}
#include "GarmentTransfer.inl"

#include "ReleaseSkin.h"
FReleaseStep MakeReleaseSkin(const FString& Path, int32 Mode, int32 Count, TArray<FVector3f>& Body, bool WeftOnly, const TArray<float>& InitialDepth, int32 Variant, bool Band)
{
    auto Skin=MakeShared<HybridCloth::FReleaseSkin>();
    if (!Skin->Load(Path,Mode,Count,Body.Num())) return {};
    if (Variant)
    {
        HybridCloth::FStream S;
        if (!S.Load(Path+TEXT(".zones")) || !S.Take(Skin->Zones,Body.Num()) ||
            !S.Take(Skin->BandMask,Body.Num()) || S.Offset!=S.Data.Num()) return {};
    }
    // Capture the reference surface before applying a compressed initial state.
    FReleaseStep Step=[Skin,Body,WeftOnly,Variant,Band](const TArray<FVector3f>& Cloth,FVector3f* Output,float* Depth)
    {
        auto& R=*Skin->T1;
        R.Prepare(Body.GetData(),Band || Cloth.IsEmpty());
        const auto* Zone=Variant==3 ? &Skin->Zones : nullptr;
        if (Cloth.IsEmpty())
        {
            for (int32 I:R.Active) R.Depth[I]*=.84f;
        }
        else if (Band)
        {
            const float Ramp=FMath::Min(1.f,++Skin->StepIndex/30.f);
            for (int32 I:R.Active) R.Load[I]=.86f*Ramp*R.In.Cap[I]*Skin->BandMask[I];
            R.Resolve(Variant>=2,Zone);
        }
        else
        {
            R.Gather(Body.GetData(),Cloth,false,WeftOnly);
            R.Compress(Variant>=2,Skin->PressureCap.GetData(),Zone);
        }
        for (int32 I:R.Active) R.Skin[I]-=R.Depth[I]*R.Normal[I];
        FMemory::Memcpy(Output,R.Skin.GetData(),Body.Num()*sizeof(FVector3f));
        FMemory::Memcpy(Depth,R.Depth.GetData(),Body.Num()*sizeof(float));
    };
    if (!InitialDepth.IsEmpty())
    {
        auto& R=*Skin->T1;
        if (InitialDepth.Num()!=Body.Num()) return {};
        R.Prepare(Body.GetData(),true);
        for (int32 I=0;I<Body.Num();++I)
        {
            const float D=InitialDepth[I];
            if (!FMath::IsFinite(D) || D<0 || D>R.In.Cap[I]+1.e-5f) return {};
            R.Depth[I]=D;
            Body[I]-=D*R.Normal[I];
        }
    }
    return Step;
}
#include "GarmentMotion.inl"
