#include "FitDisplay.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Styling/CoreStyle.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"

namespace TRPNative
{
class SFitPanel : public SCompoundWidget
{
    FFitDisplay* State = nullptr;
    FKey DragButton;
    FLinearColor Accent{1.f,.45f,.15f};
    FLinearColor Muted{.59f,.70f,.79f};
    FLinearColor Background{.017f,.026f,.045f,.965f};
    TSharedRef<STextBlock> Label(const TCHAR* Text, int32 Size, FLinearColor Color)
    {
        return SNew(STextBlock).Text(FText::FromString(Text)).ColorAndOpacity(Color)
            .Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"), Size));
    }
    TSharedRef<SButton> Button(const TCHAR* Text, TFunction<void()> Click)
    {
        return SNew(SButton).ContentPadding(FMargin(13,7)).ButtonColorAndOpacity(FLinearColor(.095f,.145f,.20f))
            .OnClicked_Lambda([Click] { Click(); return FReply::Handled(); })
            [Label(Text,11,FLinearColor::White)];
    }
    TSharedRef<SWidget> Regions()
    {
        if (State->Region<0) return SNullWidget::NullWidget;
        const TCHAR* Names[]={TEXT("Плечо"),TEXT("Предплечье"),TEXT("Бедро"),TEXT("Талия"),TEXT("Живот")};
        auto Row=SNew(SHorizontalBox);
        for (int32 I=0; I<5; ++I)
        {
            Row->AddSlot().FillWidth(1).Padding(2,0)
            [
                SNew(SButton).HAlign(HAlign_Center).ContentPadding(FMargin(3,6))
                .ButtonColorAndOpacity_Lambda([this,I] {
                    return State->Region==I ? FLinearColor(.04f,.41f,.39f) : FLinearColor(.095f,.145f,.20f);
                })
                .OnClicked_Lambda([this,I] { State->Region=I; return FReply::Handled(); })
                [Label(Names[I],11,FLinearColor::White)]
            ];
        }
        return SNew(SBox).Padding(FMargin(0,0,0,9))[Row];
    }
    TSharedRef<SWidget> Softness()
    {
        if (State->Region<0) return SNullWidget::NullWidget;
        return SNew(SHorizontalBox)
            +SHorizontalBox::Slot().AutoWidth()[Label(TEXT("Плотнее"),11,Muted)]
            +SHorizontalBox::Slot().FillWidth(1).Padding(12,0)
            [
                SNew(SSlider).SliderBarColor(Muted).SliderHandleColor(FLinearColor(.21f,.85f,.78f))
                .Value_Lambda([this]{return (.90f-State->Drive)/.35f;})
                .OnValueChanged_Lambda([this](float V){State->Drive=.90f-.35f*V;})
                .PreventThrottling(true)
            ]
            +SHorizontalBox::Slot().AutoWidth()[Label(TEXT("Мягче"),11,Muted)];
    }
    TSharedRef<SWidget> LimitLabel(bool Max)
    {
        return SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11))
            .ColorAndOpacity(Muted).Text_Lambda([this,Max]{
                return FText::AsNumber(FMath::RoundToInt(10*(Max?State->Maximum():State->Minimum())));
            });
    }
    TSharedRef<SWidget> TuningPanel()
    {
        if (!State->Tuning) return SNullWidget::NullWidget;
        auto* Live=State->Tuning.Get();
        auto Rows=SNew(SVerticalBox);
        for (int32 I=0; I<Live->Map.Keys.Num(); ++I)
        {
            Rows->AddSlot().AutoHeight().Padding(0,1)
            [
                SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1)
                [
                    SNew(SButton).ContentPadding(FMargin(7,3))
                    .ButtonColorAndOpacity_Lambda([Live,I]{
                        return I==Live->Zone?FLinearColor(.04f,.41f,.39f):FLinearColor(.095f,.145f,.20f);
                    })
                    .OnClicked_Lambda([Live,I]{Live->Zone=I; return FReply::Handled();})
                    [Label(*Live->Map.Titles[I],10,FLinearColor::White)]
                ]
                +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(8,0,0,0)
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),10))
                    .ColorAndOpacity(Muted).Text_Lambda([Live,I]{
                        return FText::AsNumber(Live->Baseline?Live->Map.Uniform:Live->Map.Levels[I]);
                    })
                ]
            ];
        }
        return SNew(SBox).WidthOverride(300)
        [
            SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(Background).Padding(12)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()[Label(TEXT("Жёсткость тела"),13,Accent)]
                +SVerticalBox::Slot().FillHeight(1).Padding(0,6)
                    [SNew(SScrollBox)+SScrollBox::Slot()[Rows]]
                +SVerticalBox::Slot().AutoHeight()
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),11))
                    .ColorAndOpacity(FLinearColor::White).Text_Lambda([Live]{
                        return FText::FromString(FString::Printf(TEXT("%s   %d"),*Live->Map.Titles[Live->Zone],
                            Live->Baseline?Live->Map.Uniform:Live->Map.Levels[Live->Zone]));
                    })
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,6)
                [
                    SNew(SSlider).SliderBarColor(Muted).SliderHandleColor(Accent).StepSize(1.f/6).PreventThrottling(true)
                    .IsEnabled_Lambda([Live]{return !Live->Baseline;})
                    .Value_Lambda([Live]{return Live->Baseline?.5f:(Live->Map.Levels[Live->Zone]-9)/6.f;})
                    .OnValueChanged_Lambda([this,Live](float V){
                        const int32 Level=9+FMath::RoundToInt(6*V);
                        if (Level!=Live->Map.Levels[Live->Zone])
                        {
                            State->Playing=false;
                            Live->Target=FMath::Max(90,Live->Target);
                            Live->Edit(Level);
                        }
                    })
                ]
                +SVerticalBox::Slot().AutoHeight()
                [
                    SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().FillWidth(1)[Label(TEXT("9   Мягче"),10,FLinearColor(.25f,.6f,1.f))]
                    +SHorizontalBox::Slot().AutoWidth()[Label(TEXT("Жёстче   15"),10,FLinearColor(1.f,.24f,.13f))]
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,6)
                [
                    SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Сохранить"),[Live]{Live->Store(true);})]
                    +SHorizontalBox::Slot().FillWidth(1).Padding(4,0,0,0)[Button(TEXT("Загрузить"),[Live]{Live->Store(false);})]
                ]
                +SVerticalBox::Slot().AutoHeight()
                [
                    SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Сброс"),[Live]{Live->Map.Levels=Live->Map.Defaults; Live->Preset(false);})]
                    +SHorizontalBox::Slot().FillWidth(1).Padding(4,0,0,0)[Button(TEXT("Карта"),[Live]{Live->ShowMap=!Live->ShowMap;})]
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,4,0,0)
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),9))
                    .ColorAndOpacity(Muted).Text_Lambda([Live]{
                        return FText::FromString(Live->Status.IsEmpty() ? TEXT("Серый — закреплённые области") : Live->Status);
                    })
                ]
            ]
        ];
    }
    TSharedRef<SWidget> ShirtSizes()
    {
        auto* Live=State->Tuning.Get();
        if (!State->HasShirt() || Live->Sizes.IsEmpty()) return SNullWidget::NullWidget;
        auto Row=SNew(SHorizontalBox);
        Row->AddSlot().FillWidth(1).VAlign(VAlign_Center)[Label(TEXT("Обхват кофты по груди, см"),11,Muted)];
        for (int32 Width:{94,100,108,116})
        {
            Row->AddSlot().AutoWidth().Padding(2,0)
            [
                SNew(SButton).ContentPadding(FMargin(12,5))
                .ButtonColorAndOpacity_Lambda([Live,Width]{
                    return Live->Width==Width?FLinearColor(.04f,.41f,.39f):FLinearColor(.095f,.145f,.20f);
                })
                .OnClicked_Lambda([this,Live,Width]{
                    if (Live->Width!=Width)
                    {
                        if (!FPaths::FileExists(Live->Dir/FString::Printf(TEXT("fit-width-%d.bin"),Width)))
                        {
                            Live->Status=TEXT("Нет допустимой посадки");
                            return FReply::Handled();
                        }
                        State->Playing=false;
                        Live->Width=Width;
                        Live->Target=FMath::Max(90,Live->Target);
                        Live->Preset(Live->Baseline);
                    }
                    return FReply::Handled();
                })
                [Label(*FString::Printf(TEXT("%.1f"),.8*Width),11,FLinearColor::White)]
            ];
        }
        Row->AddSlot().AutoWidth().Padding(5,0,0,0)
            [Button(TEXT("Руки вверх"),[this,Live]{State->Playing=false; Live->Target=675;})];
        return SNew(SBox).Padding(FMargin(0,0,0,5))[Row];
    }
    TSharedRef<SWidget> TuningControls()
    {
        auto* Live=State->Tuning.Get();
        return SNew(SVerticalBox)
            +SVerticalBox::Slot().AutoHeight()[ShirtSizes()]
            +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,5)
            [
                SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),12))
                    .ColorAndOpacity(Accent).Text_Lambda([Live]{
                        const TCHAR* Mode=Live->Baseline?TEXT("Равномерно"):TEXT("По зонам");
                        return FText::FromString(FString::Printf(TEXT("%s   ·   %d / %d"),Mode,Live->Frame,Live->Target));
                    })
                ]
                +SHorizontalBox::Slot().AutoWidth()
                [
                    SNew(SButton).ContentPadding(FMargin(11,7)).ButtonColorAndOpacity(FLinearColor(.04f,.41f,.39f))
                    .OnClicked_Lambda([this,Live]{
                        State->Playing=false;
                        Live->Target=FMath::Max(90,Live->Target);
                        Live->Preset(!Live->Baseline);
                        return FReply::Handled();
                    })
                    [
                        SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11))
                        .ColorAndOpacity(FLinearColor::White).Text_Lambda([Live]{
                            return FText::FromString(Live->Baseline?TEXT("Мои зоны"):TEXT("Везде 0,74"));
                        })
                    ]
                ]
                +SHorizontalBox::Slot().AutoWidth().Padding(4,0)[Button(TEXT("Посадка"),[this,Live]{State->Playing=false; Live->Target=90;})]
                +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Сгиб"),[this,Live]{State->Playing=false; Live->Target=540;})]
                +SHorizontalBox::Slot().AutoWidth().Padding(4,0,0,0)[Button(TEXT("Возврат"),[this,Live]{State->Playing=false; Live->Target=630;})]
            ];
    }
    TSharedRef<SWidget> Controls()
    {
        if (!State->Replay())
        {
            return SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()[Regions()]
                +SVerticalBox::Slot().AutoHeight()
                [
                    SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                    [
                        SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),13))
                        .ColorAndOpacity(Accent).Text_Lambda([this] {
                            return FText::FromString(FString::Printf(TEXT("Без растяжения   %.0f мм"),State->Target*10));
                        })
                    ]
                    +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(12,0)
                    [
                        SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),12))
                        .ColorAndOpacity(FLinearColor::White).Text_Lambda([this] {
                            return FText::FromString(FString::Printf(TEXT("На теле   %.0f мм"),State->Measured*10));
                        })
                    ]
                    +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Сброс"),[this]{ State->ResetFit(); })]
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,8)
                [
                    SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().AutoWidth()[LimitLabel(false)]
                    +SHorizontalBox::Slot().Padding(12,0).FillWidth(1)
                    [
                        SNew(SSlider).SliderHandleColor(Accent).SliderBarColor(Muted)
                        .PreventThrottling(true)
                        .Value_Lambda([this]{return (State->Target-State->Minimum())/(State->Maximum()-State->Minimum());})
                        .OnValueChanged_Lambda([this](float V){
                            State->Target=FMath::RoundToFloat(10*FMath::Lerp(State->Minimum(),State->Maximum(),V))/10;
                        })
                    ]
                    +SHorizontalBox::Slot().AutoWidth()[LimitLabel(true)]
                ]
                +SVerticalBox::Slot().AutoHeight()[Softness()];
        }
        auto Focus=[this](int32 Index){ State->Selected=Index; State->View(true); };
        return SNew(SVerticalBox)
            +SVerticalBox::Slot().AutoHeight()[State->Tuning?TuningControls():SNullWidget::NullWidget]
            +SVerticalBox::Slot().AutoHeight()
            [
                SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),13))
                    .ColorAndOpacity(Accent).Text_Lambda([this]{
                        const double T=State->Playhead;
                        const TCHAR* Phase=T<=105?TEXT("Посадка"):T<270?TEXT("Наклон"):
                            T<450?TEXT("Поворот"):T<=630?TEXT("Сгибание"):State->HasShirt()?TEXT("Подъём рук"):TEXT("Ослабление");
                        return FText::FromString(FString::Printf(TEXT("%s   %.2f с"),Phase,T/60.));
                    })
                ]
                +SHorizontalBox::Slot().AutoWidth()[Button(State->HasShirt()?TEXT("Грудь"):TEXT("Пояс"),[Focus]{Focus(0);})]
                +SHorizontalBox::Slot().AutoWidth().Padding(5,0)[Button(State->HasShirt()||State->HasSleeve()?TEXT("Рукав"):TEXT("Предплечье"),[Focus]{Focus(1);})]
                +SHorizontalBox::Slot().AutoWidth()[Button(State->HasShirt()?TEXT("Талия"):TEXT("Бедро"),[Focus]{Focus(2);})]
                +SHorizontalBox::Slot().AutoWidth().Padding(5,0,0,0)
                [
                    SNew(SButton).ContentPadding(FMargin(13,7)).ButtonColorAndOpacity(FLinearColor(.04f,.41f,.39f))
                    .OnClicked_Lambda([this]{ State->Playing=!State->Playing; if (State->Tuning) State->Tuning->Target=State->Tuning->Frame; return FReply::Handled(); })
                    [
                        SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11))
                        .ColorAndOpacity(FLinearColor::White)
                        .Text_Lambda([this]{return FText::FromString(State->Playing?TEXT("Пауза"):TEXT("Пуск"));})
                    ]
                ]
            ]
            +SVerticalBox::Slot().AutoHeight().Padding(0,10)
            [
                SNew(SSlider).SliderHandleColor(Accent).SliderBarColor(Muted).PreventThrottling(true)
                .Value_Lambda([this]{return float(State->Playhead/State->Last);})
                .OnValueChanged_Lambda([this](float V){if (State->Tuning) { State->Playing=false; State->Tuning->Target=FMath::RoundToInt(V*State->Last); }
                    else State->Seek(V*State->Last);})
            ];
    }
public:
    SLATE_BEGIN_ARGS(SFitPanel) {}
    SLATE_END_ARGS()
    void Construct(const FArguments&, FFitDisplay* Display)
    {
        State = Display;
        const FString ShirtTitle=State->HasShirt()?FString::Printf(TEXT("Кофта   ·   Anny %s   ·   Chaos Cloth"),
            *FPaths::GetCleanFilename(State->Tuning->Dir)):FString();
        const auto* White = FCoreStyle::Get().GetBrush("WhiteBrush");
        SetVisibility(EVisibility::Visible);
        ChildSlot
        [
            SNew(SOverlay)
            +SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(22,18)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()[Label(TEXT("TRP    /    ANNY"),14,Accent)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,4)[Label(State->HasShirt()?*ShirtTitle:State->Tuning ? TEXT("Модель A   ·   Расчёт Chaos Cloth") : State->Replay() ? TEXT("Модель A   ·   Запись Chaos Cloth") : State->Region<0 ? TEXT("Левая рука   ·   Chaos Cloth") : TEXT("Модель A   ·   Chaos Cloth"),11,Muted)]
            ]
            +SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(22,18)
            [
                SNew(SHorizontalBox)
                +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("В полный рост"),[this]{ State->View(false); })]
                +SHorizontalBox::Slot().AutoWidth().Padding(6,0)[Button(TEXT("Крупно"),[this]{ State->View(true); })]
                +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Выход"),[]{ FPlatformMisc::RequestExit(false); })]
            ]
            +SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Fill).Padding(18,82,0,State->HasShirt()?212:172)[TuningPanel()]
            +SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Bottom).Padding(12,12)
            [
                SNew(SBox).WidthOverride(State->Tuning?790:630)
                [
                    SNew(SBorder).BorderImage(White).BorderBackgroundColor(Background).Padding(FMargin(20,12))
                    [
                        SNew(SVerticalBox)
                        +SVerticalBox::Slot().AutoHeight()[Controls()]
                        +SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
                        [Label(TEXT("ЛКМ — поворот     ·     Зажатое колесо — сдвиг     ·     Прокрутка — масштаб"),10,Muted)]
                    ]
                ]
            ]
        ];
    }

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

TSharedPtr<SWidget> AddFitPanel(UWorld* World, FFitDisplay* Display)
{
    auto* Viewport = World->GetGameViewport();
    if (!Viewport) return {};
    auto Panel = SNew(SFitPanel,Display);
    Viewport->AddViewportWidgetContent(Panel,10);
    auto* Player = World->GetFirstPlayerController();
    Player->SetShowMouseCursor(true);
    Player->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false).SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock));
    Player->SetIgnoreMoveInput(true);
    Player->SetIgnoreLookInput(true);
    return Panel;
}
}
