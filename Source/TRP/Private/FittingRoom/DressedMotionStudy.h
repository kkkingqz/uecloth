#pragma once
#include "../TissueLab/TissueModel.h"

namespace TRPRoom::Free
{
// Feed the current bone transforms, base, spring and gravity from the running
// editor to the fitting worker. The socket returns anchors for this same tick.
struct FDressedMotionStudy
{
    TRPTissue::FModel Model;
    bool Begin(UWorld* World,const FString& Dir,const FString& Key,int32 Count)
    {
        if (Model.Keys.IsEmpty() && !Model.Init(World,Dir/TEXT("motion"))) return false;
        const int32 Id=Model.Keys.IndexOfByKey(Key);
        return Id!=INDEX_NONE && Model.Start(Id) && Model.Last()+1==Count;
    }

    bool Send(FFrameStudyBridge& Bridge,int32 Index,int32 Step)
    {
        using namespace TRPTissue;
        const double Start=FPlatformTime::Seconds();
        if ((Step && !Model.Advance()) || Model.Frame!=Step) return false;
        auto SpringLayer=Model.Delta;
        const auto Saved=Model.Settings;
        for (auto& V:Model.Settings.V) V[amplitude]=0;
        const bool Ok=Model.Apply();
        Model.Settings=Saved;
        if (!Ok) return false;
        double Ms=(FPlatformTime::Seconds()-Start)*1000;
        int32 Header[]={0x39624d54,Index,Step,NV,NActive,Model.Body.NBone};
        static_assert(sizeof(FMatrix34)==48);
        return Bridge.Transfer(Header,sizeof(Header),true) && Bridge.Transfer(&Ms,sizeof(Ms),true) &&
            Bridge.Transfer(Model.Body.Clips[Model.Clip].Data.GetData()+Step*Model.Body.NBone,Model.Body.NBone*sizeof(FMatrix34),true) &&
            Bridge.Transfer(Model.Base.GetData(),NV*sizeof(FVector3f),true) &&
            Bridge.Transfer(Model.Delta.GetData(),NActive*sizeof(FVector3f),true) &&
            Bridge.Transfer(SpringLayer.GetData(),NActive*sizeof(FVector3f),true);
    }
};
}
