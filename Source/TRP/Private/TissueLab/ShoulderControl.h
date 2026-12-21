#pragma once
#if WITH_EDITOR
#include "TissueModel.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Text/STextBlock.h"

namespace TRPTissue
{
inline TSharedRef<SWidget> ShoulderControl(TFunction<float()> Get,TFunction<void(float)> Set)
{
    const FLinearColor Accent(.21f,.94f,.74f);
    auto Group=SNew(SVerticalBox).ToolTipText(FText::FromString(TEXT(
        "Доля подъёма плеча относительно корпуса, передаваемая груди на той же стороне. "
        "0 — исходная поза. 0,25 — четверть подъёма. Выше 0,50 — экспериментальный диапазон.")));
    Group->AddSlot().AutoHeight()[SNew(STextBlock).ColorAndOpacity(Accent)
        .Text_Lambda([Get]{return FText::FromString(FString::Printf(TEXT("Подъём груди от плеч  ·  %.2f"),Get()));})];
    Group->AddSlot().AutoHeight().Padding(0,4)[SNew(SSlider).SliderHandleColor(Accent)
        .Value_Lambda([Get]{return Get();}).StepSize(.01f)
        .OnValueChanged_Lambda([Set](float U){Set(FMath::Clamp(FMath::RoundToFloat(U*100.f)*.01f,0.f,1.f));})];
    auto Presets=SNew(SHorizontalBox);
    for (float Gain:{0.f,FSettings::DefaultShoulderFollow,.5f})
    {
        const FString Title=Gain==0?TEXT("Выкл"):Gain==.5f?TEXT("0,50"):TEXT("0,25");
        Presets->AddSlot().FillWidth(1).Padding(1)[SNew(SButton).HAlign(HAlign_Center)
            .ButtonColorAndOpacity_Lambda([Get,Gain]{return FMath::IsNearlyEqual(Get(),Gain)?
                FLinearColor(.02f,.35f,.28f):FLinearColor(.05f,.14f,.19f);})
            .OnClicked_Lambda([Set,Gain]{Set(Gain);return FReply::Handled();})
            [SNew(STextBlock).Text(FText::FromString(Title))]];
    }
    Group->AddSlot().AutoHeight()[Presets];
    return Group;
}
}
#endif
