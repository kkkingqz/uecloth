#pragma once
#if WITH_EDITOR
#include "CoreMinimal.h"

namespace TRPRoom
{
struct FSurfacePlayback;

// Поза показа поверх кадра осадки текущего комплекта, в метрах Anny.
struct FAnnyIdle
{
    FString Root;
    bool Bind(FSurfacePlayback& P);
    void Evaluate(double Phase);
    void SwapPose(FSurfacePlayback& P);
    FVector3f NeckPoint(const FVector3f& X) const;
private:
    struct FMatrix3x4
    {
        FVector4f Row[3];
        FVector3f Point(const FVector3f& P) const
        {
            const FVector4f V(P,1);
            return FVector3f(Dot4(Row[0],V),Dot4(Row[1],V),Dot4(Row[2],V));
        }
    };
    struct FBinding
    {
        struct FEntry { int32 Joint; float Weight; };
        TArray<int32> Offsets;
        TArray<FEntry> Entries;
        TArray<FVector3f> Rest, Pose;
        bool Load(FArchive& In,int32 Count,int32 Joints);
        void Evaluate(const TArray<FMatrix3x4>& Bones);
    };
    FBinding Skin, Cloth;
    TArray<FMatrix3x4> Keys, Current;
    int32 Frames=0, Lower=0, Upper=0;
    FString Body, Item;
};
}
#endif
