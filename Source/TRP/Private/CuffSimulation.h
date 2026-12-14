#pragma once
#include "NativeCuff.h"

namespace TRPNative
{
class FCuffSimulation
{
public:
    explicit FCuffSimulation(const FTrial& Trial);
    ~FCuffSimulation();
    bool IsReady() const;
    TConstArrayView<FVector3f> Positions() const;
    void SetDrive(float Strength);
    void Step(float RequestedCm);
    float SizeCm() const { return Size; }
    float PerimeterCm() const;
private:
    struct FImpl;
    TUniquePtr<FImpl> Impl;
    float Size;
};
}
