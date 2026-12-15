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
                        return FText::AsNumber(Live->DepthMode?Live->Map.Depths[I]:Live->Baseline?Live->Map.Uniform:Live->Map.Levels[I]);
                    })
                ]
            ];
        }
        return SNew(SBox).WidthOverride(300)
        [
            SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(Background).Padding(12)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()
                [
                    SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                    [
                        SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),12)).ColorAndOpacity(Accent)
                        .Text_Lambda([Live]{return FText::FromString(Live->DepthMode?TEXT("Толщина, мм"):TEXT("Жёсткость тела"));})
                    ]
                    +SHorizontalBox::Slot().AutoWidth()
                    [
                        SNew(SButton).Visibility(Live->Combined?EVisibility::Visible:EVisibility::Collapsed)
                        .OnClicked_Lambda([this,Live]{
                            Live->DepthMode=!Live->DepthMode;
                            Live->Surface.Reset();
                            Live->Status.Reset();
                            State->Rendered=INDEX_NONE;
                            return FReply::Handled();
                        })
                        [SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),10))
                            .Text_Lambda([Live]{return FText::FromString(Live->DepthMode?TEXT("К жёсткости"):TEXT("К толщине"));})]
                    ]
                ]
                +SVerticalBox::Slot().FillHeight(1).Padding(0,6)
                    [SNew(SScrollBox)+SScrollBox::Slot()[Rows]]
                +SVerticalBox::Slot().AutoHeight()
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),11))
                    .ColorAndOpacity(FLinearColor::White).Text_Lambda([Live]{
                        return FText::FromString(FString::Printf(TEXT("%s   %d"),*Live->Map.Titles[Live->Zone],
                            Live->DepthMode?Live->Map.Depths[Live->Zone]:Live->Baseline?Live->Map.Uniform:Live->Map.Levels[Live->Zone]));
                    })
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,6)
                [
                    SNew(SSlider).SliderBarColor(Muted).SliderHandleColor(Accent).StepSize(1.f/42).PreventThrottling(true)
                    .IsEnabled_Lambda([Live]{return Live->DepthMode || !Live->Baseline;})
                    .Value_Lambda([Live]{return Live->DepthMode?(Live->Map.Depths[Live->Zone]-1)/14.f:Live->Baseline?.5f:(Live->Map.Levels[Live->Zone]-9)/6.f;})
                    .OnValueChanged_Lambda([this,Live](float V){
                        const int32 Level=Live->DepthMode?1+FMath::RoundToInt(14*V):9+FMath::RoundToInt(6*V);
                        if (Level!=(Live->DepthMode?Live->Map.Depths[Live->Zone]:Live->Map.Levels[Live->Zone]))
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
                    +SHorizontalBox::Slot().FillWidth(1)[SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),10))
                        .Text_Lambda([Live]{return FText::FromString(Live->DepthMode?TEXT("1 мм"):TEXT("9   Мягче"));})]
                    +SHorizontalBox::Slot().AutoWidth()[SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),10))
                        .Text_Lambda([Live]{return FText::FromString(Live->DepthMode?TEXT("15 мм"):TEXT("Жёстче   15"));})]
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
                    +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Сброс"),[Live]{if (Live->DepthMode) Live->Map.Depths=Live->Map.DefaultDepths; else Live->Map.Levels=Live->Map.Defaults; Live->Preset(false);})]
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
    TSharedRef<SWidget> Figures()
    {
        if (!State->HasShirt() || State->Tuning->Sizes.IsEmpty()) return SNullWidget::NullWidget;
        auto* Live=State->Tuning.Get();
        auto Row=SNew(SHorizontalBox);
        for (const TCHAR Id:FString(TEXT("ABCDE")))
        {
            const FString Name=FString::Chr(Id);
            const FString Path=Live->Sizes/Name;
            if (!FPaths::FileExists(Path/TEXT("Anny.trp"))) continue;
            Row->AddSlot().AutoWidth().Padding(0,0,5,0)
            [
                SNew(SButton).ContentPadding(FMargin(13,5))
                .ButtonColorAndOpacity_Lambda([Live,Name]{
                    return FPaths::GetCleanFilename(Live->Dir)==Name?FLinearColor(.04f,.41f,.39f):FLinearColor(.095f,.145f,.20f);
                })
                .OnClicked_Lambda([Live,Path]{
                    if (Live->Dir!=Path) Live->NextBody=Path;
                    return FReply::Handled();
                })
                [Label(*Name,11,FLinearColor::White)]
            ];
        }
        return Row;
    }
    TSharedRef<SWidget> ForearmPanel()
    {
        auto* Live=State->Tuning.Get();
        if (!Live || !Live->CuffStudy) return SNullWidget::NullWidget;
        auto Choices=[this,Live](int32* Property,std::initializer_list<int32> Values)
        {
            auto Row=SNew(SHorizontalBox);
            for (int32 V:Values)
            {
                const FString Text=Property==&Live->Recovery ? FString::Printf(TEXT("%d %%"),V)
                    : V ? FString::Printf(TEXT("%d мм"),V) : FString(TEXT("Выкл"));
                Row->AddSlot().FillWidth(1).Padding(1,0)
                [
                    SNew(SButton).ContentPadding(FMargin(4,6)).HAlign(HAlign_Center)
                    .ButtonColorAndOpacity_Lambda([Property,V]{
                        return *Property==V ? FLinearColor(.04f,.41f,.39f) : FLinearColor(.095f,.145f,.20f);
                    })
                    .OnClicked_Lambda([this,Live,Property,V]{
                        if (*Property!=V)
                        {
                            State->Playing=false;
                            *Property=V;
                            // Tangential restraint alone can collapse the free skin.
                            if (Property==&Live->DepthMM && V==0) Live->SlideMM=0;
                            if (Property==&Live->SlideMM && V && !Live->DepthMM) Live->DepthMM=5;
                            State->Rendered=INDEX_NONE;
                            if (Property!=&Live->Recovery) Live->Preset(Live->Baseline);
                        }
                        return FReply::Handled();
                    })
                    [Label(*Text,11,FLinearColor::White)]
                ];
            }
            return Row;
        };
        return SNew(SBox).WidthOverride(266)
        [
            SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(Background).Padding(13)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()[Label(TEXT("Манжета на предплечье"),13,Accent)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,10,0,5)[Label(TEXT("Возврат объёма"),11,Muted)]
                +SVerticalBox::Slot().AutoHeight()[Choices(&Live->Recovery,{0,25,50})]
                +SVerticalBox::Slot().AutoHeight().Padding(0,9)
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11)).ColorAndOpacity(FLinearColor::White)
                    .Text_Lambda([Live]{return FText::FromString(FString::Printf(
                        TEXT("Потеря до коррекции   %.1f мл\nПодъём у края   %.1f мм"),Live->LostML,Live->RimMM));})
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,5)[Label(TEXT("Предел вдавливания"),11,Muted)]
                +SVerticalBox::Slot().AutoHeight()[Choices(&Live->DepthMM,{0,5,3})]
                +SVerticalBox::Slot().AutoHeight().Padding(0,10,0,5)[Label(TEXT("Предел скольжения кожи"),11,Muted)]
                +SVerticalBox::Slot().AutoHeight()[Choices(&Live->SlideMM,{0,1})]
                +SVerticalBox::Slot().AutoHeight().Padding(0,10,0,0)[Label(TEXT("1 мм включает предел глубины\nПределы меняют расчёт"),10,Muted)]
            ]
        ];
    }
    TSharedRef<SWidget> LayerOptions()
    {
        auto* Live=State->Tuning.Get();
        if (!Live || !Live->Combined) return SNullWidget::NullWidget;
        auto Stack=SNew(SVerticalBox);
        auto Option=[this,Live,Stack](TFunction<FString()> Title,TFunction<void()> Change,bool MeshOnly=false)
        {
            Stack->AddSlot().AutoHeight().Padding(0,2)
            [
                SNew(SButton).ContentPadding(FMargin(8,5)).HAlign(HAlign_Center)
                .Visibility_Lambda([Live,MeshOnly]{return !MeshOnly || Live->Core ? EVisibility::Visible:EVisibility::Collapsed;})
                .ButtonColorAndOpacity(FLinearColor(.05f,.21f,.25f))
                .OnClicked_Lambda([this,Live,Change]{
                    State->Playing=false;
                    Change();
                    State->Rendered=INDEX_NONE;
                    Live->Preset(Live->Baseline);
                    return FReply::Handled();
                })
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11))
                    .Text_Lambda([Title]{return FText::FromString(Title());})
                ]
            ];
        };
        if (!Live->Bands)
        {
            Stack->AddSlot().AutoHeight().Padding(0,0,0,4)[Label(TEXT("Ткань по пределу растяжения"),10,Muted)];
            auto Materials=SNew(SHorizontalBox);
            for (int32 J=0; J<4; ++J)
            {
                const TCHAR* Titles[]={TEXT("60%"),TEXT("30%"),TEXT("15%"),TEXT("2%")};
                Materials->AddSlot().FillWidth(1).Padding(1,0)
                [
                    SNew(SButton).ContentPadding(FMargin(1,6)).HAlign(HAlign_Center)
                    .ButtonColorAndOpacity_Lambda([Live,J]{
                        return J==Live->Material ? FLinearColor(.04f,.41f,.39f) :
                            Live->Available(J,Live->Width) ? FLinearColor(.095f,.145f,.20f) : FLinearColor(.06f,.06f,.065f);
                    })
                    .OnClicked_Lambda([this,Live,J]{
                        if (!Live->Available(J,Live->Width)) Live->Status=TEXT("Нет исходной посадки этой ткани");
                        else if (Live->Material!=J)
                        {
                            State->Playing=false;
                            Live->Material=J;
                            Live->Preset(Live->Baseline);
                        }
                        return FReply::Handled();
                    })
                    [Label(Titles[J],10,FLinearColor::White)]
                ];
            }
            Stack->AddSlot().AutoHeight().Padding(0,0,0,9)[Materials];
        }
        Stack->AddSlot().AutoHeight().Padding(0,0,0,3)[Label(TEXT("Кожа и одежда"),12,Accent)];
        Option([Live]{return Live->Core?TEXT("Упор   ·   сетка"):Live->Backstop?TEXT("Упор   ·   Backstop"):TEXT("Упор   ·   выкл");},
            [Live]{Live->CycleSupport();});
        Option([Live]{return Live->SlideMM ? FString::Printf(TEXT("Скольжение    %d мм"),Live->SlideMM):FString(TEXT("Скольжение    свободно"));},
            [Live]{Live->SlideMM=(Live->SlideMM+1)%3;},true);
        Option([Live]{
            const TCHAR* Modes[]={TEXT("Объём    выкл"),TEXT("Вид    25 %"),TEXT("Вид    50 %"),TEXT("Физика    25 %"),TEXT("Физика    50 %")};
            return FString(Modes[Live->Response]);
        },[Live]{Live->Response=(Live->Response+1)%5;},true);
        Option([Live]{
            const TCHAR* Modes[]={TEXT("Масса   ·   штатная"),TEXT("Кожа   ·   0,35 кг/м²"),TEXT("Кожа   ·   0,70 кг/м²"),TEXT("Кожа   ·   1,40 кг/м²")};
            return FString(Modes[Live->MassPreset]);
        },[Live]{Live->MassPreset=(Live->MassPreset+1)%4;});
        Option([Live]{
            const TCHAR* Modes[]={TEXT("Пружины   ·   выкл"),TEXT("Прямые   ·   K 1"),TEXT("С наклонными   ·   K 1"),
                TEXT("Прямые   ·   K 3"),TEXT("С наклонными   ·   K 10")};
            return FString(Modes[Live->SpringPreset]);
        },[Live]{Live->CycleSprings();});
        Option([Live]{return Live->Ordered?TEXT("Порядок слоёв   вкл"):TEXT("Порядок слоёв   выкл");},
            [Live]{Live->Ordered=!Live->Ordered;});
        Option([Live]{return Live->Gravity?TEXT("Гравитация    вкл"):TEXT("Гравитация    выкл");},
            [Live]{Live->Gravity=!Live->Gravity;});
        Stack->AddSlot().AutoHeight().Padding(0,9,0,0)
        [
            Button(Live->Bands?TEXT("Вернуться к кофте"):TEXT("Манжеты и пояс  ·  A"),[Live]{
                Live->NextBody=Live->Sizes/(Live->Bands?TEXT("A"):TEXT("Bands"));
            })
        ];
        return Stack;
    }
    TSharedRef<SWidget> ShirtOptions()
    {
        if (!State->HasShirt() || State->Tuning->Bust<=0)
        {
            if (State->Tuning && State->Tuning->Bands)
                return SNew(SBox).WidthOverride(240)[SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
                    .BorderBackgroundColor(Background).Padding(12)[LayerOptions()]];
            return SNullWidget::NullWidget;
        }
        auto* Live=State->Tuning.Get();
        auto Toggle=[this,Live](bool Motion)
        {
            return SNew(SButton).ContentPadding(FMargin(10,7)).HAlign(HAlign_Center)
                .ButtonColorAndOpacity_Lambda([Live,Motion]{
                    const bool Active=Motion ? Live->Carry>0 : Live->Friction>.5f;
                    return Active?FLinearColor(.04f,.41f,.39f):FLinearColor(.095f,.145f,.20f);
                })
                .OnClicked_Lambda([this,Live,Motion]{
                    State->Playing=false;
                    if (Motion) Live->Carry=Live->Carry>0?0.f:.12f;
                    else Live->Friction=Live->Friction>.5f?.5f:.75f;
                    Live->Preset(Live->Baseline);
                    return FReply::Handled();
                })
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11))
                    .ColorAndOpacity(FLinearColor::White).Text_Lambda([Live,Motion]{
                        if (Motion) return FText::FromString(Live->Carry>0?TEXT("Движение рук    12 %"):TEXT("Движение рук    0 %"));
                        return FText::FromString(FString::Printf(TEXT("Трение    %.2f"),Live->Friction));
                    })
                ];
        };
        return SNew(SBox).WidthOverride(240)
        [
            SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
            .BorderBackgroundColor(Background).Padding(12)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),13)).ColorAndOpacity(Accent)
                    .Text_Lambda([Live]{return FText::FromString(TEXT("Anny  ")+FPaths::GetCleanFilename(Live->Dir));})
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,6)
                [
                    SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11)).ColorAndOpacity(Muted)
                    .Text_Lambda([Live]{
                        return FText::FromString(FString::Printf(TEXT("Грудь      %.1f см\nТалия       %.1f см\nКофта      %.1f см"),
                            Live->Bust,Live->Waist,.8*Live->Width));
                    })
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,4)[Label(TEXT("Передача скорости"),11,Muted)]
                +SVerticalBox::Slot().AutoHeight()[Toggle(true)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,4)[Toggle(false)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,4)[LayerOptions()]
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
                        if (!Live->Available(Live->Material,Width))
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
                        if (Live->Blocked) return FText::FromString(TEXT("Расчёт остановлен. Смените настройки"));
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
    TSharedRef<SWidget> CompareBar()
    {
        if (!State->Tuning || !State->Tuning->Combined) return SNullWidget::NullWidget;
        return SNew(SHorizontalBox)
            +SHorizontalBox::Slot().AutoWidth()
            [ SNew(SBox).IsEnabled_Lambda([this]{return !State->ShowReference;})
                [Button(TEXT("Запомнить A"),[this]{State->Compare(true);})] ]
            +SHorizontalBox::Slot().AutoWidth().Padding(5,0)
            [Button(TEXT("A / B"),[this]{State->Compare(false);})]
            +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
            [
                SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),11)).ColorAndOpacity(Accent)
                .Text_Lambda([this]{
                    if (State->ReferenceFrame<0) return FText::GetEmpty();
                    return FText::FromString(FString::Printf(TEXT("%s   ·   A на %d"),
                        State->ShowReference?TEXT("Кадр A"):TEXT("Текущий B"),State->ReferenceFrame));
                })
            ];
    }
public:
    SLATE_BEGIN_ARGS(SFitPanel) {}
    SLATE_END_ARGS()
    void Construct(const FArguments&, FFitDisplay* Display)
    {
        State = Display;
        auto Current=[this]{ return State->ShowReference?EVisibility::Collapsed:EVisibility::Visible; };
        const FString ShirtTitle=TEXT("Кофта   ·   Chaos Cloth");
        const auto* White = FCoreStyle::Get().GetBrush("WhiteBrush");
        SetVisibility(EVisibility::Visible);
        ChildSlot
        [
            SNew(SOverlay)
            +SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Top).Padding(0,18)[CompareBar()]
            +SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(22,18)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()[Label(TEXT("TRP    /    ANNY"),14,Accent)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,5,0,0)[SNew(SBox).Visibility_Lambda(Current)[Figures()]]
                +SVerticalBox::Slot().AutoHeight().Padding(0,4)[Label(State->HasShirt()?*ShirtTitle:State->Tuning ? TEXT("Модель A   ·   Расчёт Chaos Cloth") : State->Replay() ? TEXT("Модель A   ·   Запись Chaos Cloth") : State->Region<0 ? TEXT("Левая рука   ·   Chaos Cloth") : TEXT("Модель A   ·   Chaos Cloth"),11,Muted)]
            ]
            +SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(22,18)
            [
                SNew(SHorizontalBox)
                +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("В полный рост"),[this]{ State->View(false); })]
                +SHorizontalBox::Slot().AutoWidth().Padding(6,0)[Button(TEXT("Крупно"),[this]{ State->View(true); })]
                +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Выход"),[]{ FPlatformMisc::RequestExit(false); })]
            ]
            +SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Fill).Padding(0,78,22,State->HasShirt()?212:172)
            [SNew(SScrollBox).Visibility_Lambda(Current)+SScrollBox::Slot()[ShirtOptions()]]
            +SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(0,82,22,0)[ForearmPanel()]
            +SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Fill).Padding(18,State->HasShirt()?112:82,0,State->HasShirt()?212:172)[SNew(SBox).Visibility_Lambda(Current)[TuningPanel()]]
            +SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Bottom).Padding(12,12)
            [
                SNew(SBox).Visibility_Lambda(Current).WidthOverride(State->Tuning?790:630)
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
