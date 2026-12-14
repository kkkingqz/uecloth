#pragma once
#include "CoreMinimal.h"

namespace TRPNative
{
constexpr int32 Sides = 32;
constexpr int32 SkinRows = 13;
constexpr int32 BandRows = 5;
constexpr int32 SkinCount = SkinRows * Sides;
constexpr int32 BandCount = BandRows * Sides;
constexpr float ArmRadius = 5.f;
constexpr float StartRadius = 5.25f;
constexpr float Dt = 1.f / 60;
constexpr int32 Steps = 120;

inline FVector3f Point(int32 I, int32 Rows, float Radius, int32 Columns = Sides)
{
    const float A = 2 * UE_PI * (I % Columns) / Columns;
    return FVector3f(Radius * FMath::Cos(A), Radius * FMath::Sin(A), I / Columns - Rows / 2);
}

struct FTrial
{
    FString Name;
    float RestCm;
    bool Contact;
    FString& Data;
    const TArray<FVector3f>& Pose;
    bool Region = false;
    FVector3f ArmPoint(int32 I) const
    {
        return Pose.IsEmpty() ? Point(I, SkinRows, ArmRadius) : Pose[I];
    }
    FVector3f BandPoint(int32 I) const
    {
        return Pose.IsEmpty() ? Point(I, BandRows, StartRadius) : Pose[SkinCount + I];
    }
    int32 Columns() const { return Region ? Pose.Num()/SkinRows : Sides; }
    float Radius() const { return RestCm / (2 * Columns() * FMath::Sin(UE_PI / Columns())); }

    template<typename TGet>
    bool Record(int32 Step, TGet Get) const
    {
        if (Step != 0 && Step != 1 && Step != 5 && Step % 15 != 0) return true;
        for (int32 I = 0; I < SkinCount + BandCount; ++I)
        {
            const FVector3f X(Get(I));
            if (X.ContainsNaN()) return false;
            Data.Appendf(TEXT("%s,%.0f,%d,%d,%d,%.7f,%.7f,%.7f\n"),
                *Name, RestCm, int(Contact), Step, I, X.X, X.Y, X.Z);
        }
        return true;
    }
};
TRP_API bool RunCloth(const FTrial& Trial);
bool RunFlesh(const FTrial& Trial);
}
