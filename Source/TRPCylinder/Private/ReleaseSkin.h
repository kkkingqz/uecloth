#pragma once
#include "CoreMinimal.h"

// Stages 8.3 and 8.4. Empty cloth removes the load. Return the next kinematic surface and normal depths in cm.
using FReleaseStep = TFunction<void(const TArray<FVector3f>&, FVector3f*, float*)>;
FReleaseStep MakeReleaseSkin(const FString& Path, int32 Mode, int32 Count, TArray<FVector3f>& Body, bool WeftOnly, const TArray<float>& InitialDepth, int32 Variant, bool Band);
