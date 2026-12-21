#pragma once
#include "../TissueLab/MotionSequence.h"

namespace TRPRoom::Free
{
// Feed the current bone transforms, base, spring and gravity from the running
// editor to the fitting worker. The socket returns anchors for this same tick.
struct FDressedMotionStudy
{
    TRPTissue::FModel Model;
    TRPTissue::FSequence Route;
    TUniquePtr<TRPTissue::FModel> Reference;
    int32 Part=0,Local=0;
    bool Joined=false,Reset=false;
    bool Routed() const { return !Route.Parts.IsEmpty(); }

    bool Begin(UWorld* World,const FString& Dir,const FString& Key,int32 Count)
    {
        if (Model.Keys.IsEmpty() && !Model.Init(World,Dir/TEXT("motion"))) return false;
        Route.Parts.Reset();
        Part=Local=0;
        Reset=false;
        Joined=Key==TEXT("joined");
        if (Joined || Key==TEXT("cold"))
        {
            const FString Root=Dir/TEXT("motion");
            if (!Route.Read(Model,Root/(Key+TEXT(".txt"))) || Route.Frames!=Count) return false;
            if (!Reference)
            {
                Reference=MakeUnique<TRPTissue::FModel>();
                if (!Reference->Init(World,Root)) return false;
            }
            const int32 Whole=Reference->Keys.IndexOfByKey(TEXT("whole"));
            return Whole!=INDEX_NONE && Reference->Start(Whole) && Reference->Last()+1==Count;
        }
        const int32 Id=Model.Keys.IndexOfByKey(Key);
        return Id!=INDEX_NONE && Model.Start(Id) && Model.Last()+1==Count;
    }

    bool Send(FFrameStudyBridge& Bridge,int32 Index,int32 Step)
    {
        using namespace TRPTissue;
        const double Start=FPlatformTime::Seconds();
        if (Routed())
        {
            if (!Route.Parts.IsValidIndex(Part)) return false;
            const auto Segment=Route.Parts[Part];
            Reset=!Local && Segment.Reset;
            if (!FSequence::Step(Model,Segment,Local) || (Step && !Reference->Advance())) return false;
            if (Reference->Frame!=Step || Reference->Body.NBone!=Model.Body.NBone ||
                FMemory::Memcmp(Model.Matrices(),Reference->Matrices(),Model.Body.NBone*sizeof(FMatrix34)) ||
                FMemory::Memcmp(Model.Base.GetData(),Reference->Base.GetData(),NV*sizeof(FVector3f))) return false;
            const bool Equal=!FMemory::Memcmp(Model.Delta.GetData(),Reference->Delta.GetData(),NActive*sizeof(FVector3f));
            if (Joined && !Equal) return false;
            if (Local==0)
                UE_LOG(LogTemp,Display,TEXT("V963_PART %d %d %s %d %d"),Index,Step,*Model.Keys[Segment.Clip],int(Reset),int(Equal));
            if (++Local==Model.Body.Clips[Segment.Clip].Num()) { ++Part; Local=0; }
        }
        else if ((Step && !Model.Advance()) || Model.Frame!=Step) return false;
        auto SpringLayer=Model.Delta;
        const auto Saved=Model.Settings;
        for (auto& V:Model.Settings.V) V[amplitude]=0;
        const bool Ok=Model.Apply();
        Model.Settings=Saved;
        if (!Ok) return false;
        double Ms=(FPlatformTime::Seconds()-Start)*1000;
        int32 Header[]={Routed() ? (Reset ? 0x39634d52 : 0x39634d43) : 0x39624d54,Index,Step,NV,NActive,Model.Body.NBone};
        static_assert(sizeof(FMatrix34)==48);
        return Bridge.Transfer(Header,sizeof(Header),true) && Bridge.Transfer(&Ms,sizeof(Ms),true) &&
            Bridge.Transfer(Model.Body.Clips[Model.Clip].Data.GetData()+Model.Frame*Model.Body.NBone,Model.Body.NBone*sizeof(FMatrix34),true) &&
            Bridge.Transfer(Model.Base.GetData(),NV*sizeof(FVector3f),true) &&
            Bridge.Transfer(Model.Delta.GetData(),NActive*sizeof(FVector3f),true) &&
            Bridge.Transfer(SpringLayer.GetData(),NActive*sizeof(FVector3f),true);
    }
};
}
