#pragma once
#include "FitDisplay.h"
#include "Widgets/SCompoundWidget.h"

namespace TRPNative
{
class SFitOrbit : public SCompoundWidget
{
protected:
    FFitDisplay* State=nullptr;
    FKey DragButton;
    FReply OnMouseButtonDown(const FGeometry&, const FPointerEvent& E) override
    {
        const FKey Key=E.GetEffectingButton();
        if (Key!=EKeys::LeftMouseButton && Key!=EKeys::MiddleMouseButton) return FReply::Unhandled();
        if (HasMouseCapture()) return FReply::Handled();
        DragButton=Key;
        return FReply::Handled().CaptureMouse(SharedThis(this)).PreventThrottling();
    }
    FReply OnMouseMove(const FGeometry&, const FPointerEvent& E) override
    {
        if (!HasMouseCapture()) return FReply::Unhandled();
        if (DragButton==EKeys::MiddleMouseButton)
        {
            State->Pan(E.GetCursorDelta().X,E.GetCursorDelta().Y);
            return FReply::Handled();
        }
        State->Angle += E.GetCursorDelta().X*.35;
        State->Elevation = FMath::Clamp<float>(State->Elevation+E.GetCursorDelta().Y*.24,-65,65);
        return FReply::Handled();
    }
    FReply OnMouseButtonUp(const FGeometry&, const FPointerEvent& E) override
    {
        if (!HasMouseCapture() || E.GetEffectingButton()!=DragButton) return FReply::Unhandled();
        return FReply::Handled().ReleaseMouseCapture();
    }
    FReply OnMouseWheel(const FGeometry&, const FPointerEvent& E) override
    {
        State->Scroll(E.GetWheelDelta());
        return FReply::Handled();
    }
};
}
