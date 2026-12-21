#pragma once
#include "SurfacePlayback.h"

namespace TRPRoom
{
struct FMiraSurface
{
    FRecordedPart Mesh;
    int32 Count = 0, Ring = 0;
    int32 Anchors[3];
    FVector3f Rest[3], Shift;
    float Scale = 1;
    TArray<FIntPoint> Source, Cut;
    TArray<int32> Nearest;
    TArray<float> Blend, Follow, Fraction;
    TArray<FVector3f> Neutral;
    // Только для кадров каталога, записанных до смены B/S/T.
    TArray<int32> ShapePoints;
    TArray<FIntPoint> ShapeEdges;
    TArray<FVector3f> ShapeOffsets;
    bool NeutralPose(const TArray<FVector3f>& Skin);
    bool Load(const FString& Path, int32 FaceCount);
};
}
