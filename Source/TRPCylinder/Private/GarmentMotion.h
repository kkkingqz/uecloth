#pragma once
#include "CoreMinimal.h"

using FMotionStep = TFunction<void(int32,const TArray<FVector3f>&,FVector3f*,float*,float*)>;
FMotionStep MakeGarmentMotion(const FString& Path,int32 Count,const TArray<FVector3f>& Body,int32 BandMode,bool Coupled,const TArray<float>& StartDepth);
