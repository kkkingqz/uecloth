#pragma once
#include "TissueModel.h"
#if WITH_EDITOR
#include "Misc/FileHelper.h"

namespace TRPTissue
{
// One fixed tick consumes one pose. Only an explicit discontinuity starts a new drive.
struct FSequence
{
    struct FPart { int32 Clip; bool Reset; };
    TArray<FPart> Parts;
    int32 Frames=0;
    bool Read(const FModel& Model,const FString& Path)
    {
        Parts.Reset();
        Frames=0;
        TArray<FString> Lines;
        if (!FFileHelper::LoadFileToStringArray(Lines,*Path) || Lines.IsEmpty()) return false;
        TSet<FString> Keys;
        for (const auto& Key:Model.Keys)
        {
            if (Key.IsEmpty() || Keys.Contains(Key)) return false;
            Keys.Add(Key);
        }
        for (const auto& Line:Lines)
        {
            TArray<FString> Token;
            if (Line.ParseIntoArrayWS(Token)!=2) return false;
            const bool Reset=Token[0]==TEXT("reset");
            const int32 C=Model.Keys.IndexOfByKey(Token[1]);
            if (C==INDEX_NONE || (!Reset && (Parts.IsEmpty() || Token[0]!=TEXT("continue")))) return false;
            const int32 N=Model.Body.Clips[C].Num();
            if (N<1 || N>MAX_int32-Frames) return false;
            Frames+=N;
            Parts.Add({C,Reset});
        }
        return true;
    }
    static bool Step(FModel& Model,FPart Part,int32 Local)
    {
        if (!Model.Body.Clips.IsValidIndex(Part.Clip)) return false;
        if (Local==0)
        {
            if (Part.Reset) return Model.Start(Part.Clip);
            Model.Clip=Part.Clip;
            Model.Frame=0;
            return Model.Pose(false);
        }
        return Model.Clip==Part.Clip && Model.Frame+1==Local && Model.Advance();
    }
};
}
#endif
