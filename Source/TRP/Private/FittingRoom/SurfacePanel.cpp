#include "SurfacePlayback.h"
#include "FabricLab.h"
#include "FitOrbit.h"
#include "../TissueLab/ShoulderControl.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SComboButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"

namespace TRPRoom
{
class SSurfacePanel final : public TRPNative::SFitOrbit
{
    FSurfacePlayback* P=nullptr;
    TSharedPtr<SComboButton> Selector;
    TSharedRef<SWidget> Wardrobe()
    {
        auto Menu=SNew(SVerticalBox);
        for (int32 I=0; I<P->Items.Num(); ++I)
        {
            Menu->AddSlot().AutoHeight().Padding(1)[Button(
                [this,I]{return P->Items[I]+TEXT("  ·  ")+P->Titles[I];},
                TEXT("Выбрать изделие и соответствующую форму тела в этом же кадре"),
                [this,I]{
                    Selector->SetIsOpen(false);
                    if (P->Items[I]!=P->Item && !P->ChangeItem(P->Items[I]))
                        UE_LOG(LogTemp,Error,TEXT("TRP_ITEM_FAILED %s"),*P->Items[I]);
                })];
        }
        return Menu;
    }
    const FLinearColor Ink{.90,.96,1}, Muted{.47,.61,.72}, Mint{.24,.94,.77};
    TSharedRef<STextBlock> Text(const FString& Title,FLinearColor Color,int32 Size=11)
    {
        return SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(Size>11?TEXT("Bold"):TEXT("Regular"),Size))
            .ColorAndOpacity(Color).Text(FText::FromString(Title));
    }
    TSharedRef<SWidget> Button(TFunction<FString()> Label, const FString& Tip,TFunction<void()> Action,int32 Index=-1)
    {
        return SNew(SButton).ToolTipText(FText::FromString(Tip)).HAlign(HAlign_Center)
            .ContentPadding(FMargin(5,3)).ButtonColorAndOpacity_Lambda([this,Index]{
                return Index==P->Clip?FLinearColor(.05,.32,.3):FLinearColor(.052,.092,.14);})
            .OnClicked_Lambda([Action]{Action(); return FReply::Handled();})
            [SNew(STextBlock).ColorAndOpacity(Ink).Text_Lambda([Label]{return FText::FromString(Label());})];
    }
public:
    SLATE_BEGIN_ARGS(SSurfacePanel){}
    SLATE_END_ARGS()
    void Construct(const FArguments&,FSurfacePlayback& Player)
    {
        P=&Player; State=&P->Display;
#if WITH_EDITOR
        if (FParse::Param(FCommandLine::Get(),TEXT("TRPShoulderLab")))
        {
            P->ShoulderLab=true;
            P->ShoulderGain=TRPTissue::FSettings::DefaultShoulderFollow;
            ChildSlot.HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(16)
                [SNew(SBox).WidthOverride(340)[SNew(SBorder).Padding(14)
                .BorderBackgroundColor(FLinearColor(.025,.045,.07,.95))
                [SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,10)
                [SNew(STextBlock).ColorAndOpacity(Ink).Text_Lambda([this]{
                    return FText::FromString(FString::Printf(TEXT("Anny %s  ·  %s  ·  кадр %d"),
                        *P->BodyKey,*P->Item,P->ShoulderFrame));})]
                +SVerticalBox::Slot().AutoHeight()
                [TRPTissue::ShoulderControl([this]{return P->ShoulderGain;},[this](float Gain){P->ShoulderGain=Gain;})]
                +SVerticalBox::Slot().AutoHeight().Padding(0,8)
                [SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1)[Button([this]{return P->ShoulderPaused?TEXT("Пуск"):TEXT("Пауза");},
                    TEXT("Остановить или продолжить расчёт"),[this]{P->ShoulderPaused=!P->ShoulderPaused;})]
                +SHorizontalBox::Slot().FillWidth(1)[Button([]{return TEXT("Шаг");},
                    TEXT("Применить настройку и рассчитать один кадр"),[this]{P->ShoulderPaused=P->ShoulderStep=true;})]]
                +SVerticalBox::Slot().AutoHeight()
                [Text(TEXT("Изменение действует со следующего шага"),Muted,10)]]]];
            return;
        }
#endif
        auto List=SNew(SScrollBox);
        for (int32 I=0; I<P->Clips.Num(); ++I)
        {
            const auto& C=P->Clips[I];
            if (I==0 || P->Clips[I-1].Block!=C.Block)
                List->AddSlot().Padding(0,4,0,1)[Text(FString::Printf(TEXT("Посадка %d  ·  отдельный блок"),C.Block+1),Muted,10)];
            List->AddSlot().Padding(0,1)[Button([this,I]{return P->Clips[I].Label;},
                FString::Printf(TEXT("С начала · %d кадров. В блоке %d сохранена история позы Houdini. Между блоками новая посадка."),C.Count,C.Block+1),[this,I]{P->Select(I,true);},I)];
        }
        auto Figures=SNew(SHorizontalBox);
        for (int32 I=0;I<P->BodyKeys.Num();++I)
        {
            Figures->AddSlot().FillWidth(1).Padding(0,4,2,0)[Button(
                [this,I]{return (P->BodyKey==P->BodyKeys[I]?TEXT("●  "):TEXT(""))+P->BodyKeys[I];},
                P->BodyNames[I]+TEXT(" · сменить фигуру в том же кадре, сохранив размер изделия"),
                [this,I]{
                    if (P->BodyKey!=P->BodyKeys[I] && !P->ChangePair(P->BodyKeys[I],P->Item))
                        UE_LOG(LogTemp,Error,TEXT("TRP_BODY_FAILED %s"),*P->BodyKeys[I]);
                })];
        }
        auto Modes=SNew(SVerticalBox);
        Modes->SetVisibility(TAttribute<EVisibility>::CreateLambda([this]{
            return P->Hybrid?EVisibility::Visible:EVisibility::Collapsed;
        }));
        {
            const TCHAR* Names[]={TEXT("Houdini целиком"),TEXT("Chaos  ·  граница"),TEXT("Chaos  ·  плавный переход")};
            for (int32 I=0;I<3;++I)
            {
                FString Name=Names[I];
                Modes->AddSlot().AutoHeight().Padding(0,1)[Button(
                    [this,I,Name]{return (P->Mode==I?TEXT("●  "):TEXT(""))+Name;},
                    I==0?TEXT("Воспроизвести исходную запись"):TEXT("Опора из Houdini и свободные участки Chaos. Первый расчёт до выбранного кадра занимает время."),
                    [this,I]{P->Playing=false; P->SetMode(I);})];
            }
        }
        auto Layers=SNew(SVerticalBox);
        Layers->SetVisibility(TAttribute<EVisibility>::CreateLambda([this]{
            return P->Hybrid?EVisibility::Visible:EVisibility::Collapsed;
        }));
        Layers->AddSlot().AutoHeight().Padding(0,3)[Button(
            [this]{return P->Zones?TEXT("Скрыть зоны"):TEXT("Показать зоны ткани");},
            TEXT("Карта закрепления на выкройке. Синий — запись, жёлтый — переход, зелёный — свободный участок Chaos."),
            [this]{P->ToggleZones();})];
        Layers->AddSlot().AutoHeight()[SNew(SHorizontalBox)
            .Visibility_Lambda([this]{return P->Zones?EVisibility::Visible:EVisibility::Collapsed;})
            +SHorizontalBox::Slot().FillWidth(1)[Text(TEXT("● Запись"),FLinearColor(.26,.62,1),10)]
            +SHorizontalBox::Slot().FillWidth(1)[Text(TEXT("● Переход"),FLinearColor(1,.72,.15),10)]
            +SHorizontalBox::Slot().AutoWidth()[Text(TEXT("● Chaos"),Mint,10)]];
        auto Rates=SNew(SHorizontalBox);
        for (const double Rate:{.25,.5,1.})
            Rates->AddSlot().FillWidth(1).Padding(1,0)[Button([this,Rate]{
                return FString::Printf(TEXT("%s%g×"),P->Speed==Rate?TEXT("● "):TEXT(""),Rate);
            },TEXT("Скорость просмотра. Шаг расчёта ткани остаётся 1/60 с"),[this,Rate]{P->Speed=Rate;})];
        auto Appearance=SNew(SVerticalBox);
#if WITH_EDITOR
        if (P->Fabric)
        {
            auto& Editor=*P->Fabric;
            Appearance->AddSlot().AutoHeight()[Button([&Editor]{
                return TEXT("Фактура · ")+Editor.Current().Edit.Code;
            },TEXT("Следующая ткань PR4. Только внешний вид, физика контроля прежняя."),[&Editor]{
                Editor.Preset(Editor.Tiles[(Editor.Tile(Editor.Current().Edit.Code)+1)%Editor.Tiles.Num()].Defaults.Code);
            })];
            for (int32 I=0;I<3;++I)
                Appearance->AddSlot().AutoHeight()[SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().AutoWidth()[Text(I==0?TEXT("R  "):I==1?TEXT("G  "):TEXT("B  "),Mint,10)]
                    +SHorizontalBox::Slot().FillWidth(1)[SNew(SSlider)
                        .Value_Lambda([&Editor,I]{
                            const auto C=Editor.Current().Edit.Color;
                            return (I==0?C.R:I==1?C.G:C.B)/255.f;
                        }).OnValueChanged_Lambda([&Editor,I](float X){
                            Editor.Change([&](auto& S,const auto&){
                                auto& C=S.Color;
                                (I==0?C.R:I==1?C.G:C.B)=FMath::RoundToInt(X*255);
                            });
                            Editor.Paint();
                        })]];
            Appearance->AddSlot().AutoHeight()[Button([]{return TEXT("Исходный цвет и фактура");},
                TEXT("Вернуть внешний вид ткани по PR4"),[&Editor]{Editor.Reset(true); Editor.Paint();})];
        }
#endif
        ChildSlot.HAlign(HAlign_Left).VAlign(VAlign_Fill).Padding(16)
        [
            SNew(SBox).WidthOverride(244)
            [
                SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
                .BorderBackgroundColor(FLinearColor(.012f,.023f,.04f,.965f)).Padding(15)
                [
                    SNew(SVerticalBox)
                    +SVerticalBox::Slot().AutoHeight()[Text(TEXT("UE1.4   /   ПРИМЕРОЧНАЯ   ·   L"),Mint,10)]
                    +SVerticalBox::Slot().AutoHeight()[Figures]
                    +SVerticalBox::Slot().AutoHeight()[Appearance]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,8,0,3)
                    [SAssignNew(Selector,SComboButton)
                        .Visibility(P->Items.IsEmpty()?EVisibility::Collapsed:EVisibility::Visible)
                        .ToolTipText(FText::FromString(TEXT("Сменить изделие без смены позы")))
                        .OnGetMenuContent(this,&SSurfacePanel::Wardrobe)
                        .ButtonContent()[SNew(STextBlock).Text_Lambda([this]{return FText::FromString(P->Title);})]]
                    +SVerticalBox::Slot().AutoHeight()[SNew(SBox)
                        .Visibility(P->Items.IsEmpty()?EVisibility::Visible:EVisibility::Collapsed)[Text(P->Title,Ink,15)]]
                    +SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).ColorAndOpacity(Muted).Text_Lambda([this]{
                        return FText::FromString(P->Body+TEXT("     ·     ")+P->Item+TEXT("     ·     ")+P->Size);})]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,4,0,0)
                    [SNew(STextBlock).ColorAndOpacity(Mint)
                     .Visibility_Lambda([this]{return P->Hybrid?EVisibility::Collapsed:EVisibility::Visible;})
                     .AutoWrapText(true)
                     .Text_Lambda([this]{return FText::FromString(P->FitNote.IsEmpty()?FString(TEXT("Houdini целиком")):P->FitNote);}) ]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,8,0,0)[Modes]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,10,0,6)[Text(TEXT("ДВИЖЕНИЕ    ·    запись 60 Гц"),Mint,10)]
                    +SVerticalBox::Slot().FillHeight(1)[List]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,3)[Rates]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,7)
                    [SNew(STextBlock).ColorAndOpacity(Ink).Text_Lambda([this]{return FText::FromString(
                        P->Pending && P->Hybrid?
                        FString::Printf(TEXT("Подготовка Chaos   %d / %d"),P->Hybrid->Ready,P->Frame+1):
                        FString::Printf(TEXT("%d  ·  %s   %d/%d"),P->Current().Block+1,*P->Current().Label,P->Frame+1,P->Current().Count));})]
                    +SVerticalBox::Slot().AutoHeight()
                    [SNew(SSlider).ToolTipText(FText::FromString(TEXT("Перемотка с паузой. До готовности виден предыдущий кадр."))).SliderHandleColor(Mint).Value_Lambda([this]{return float(P->Frame)/FMath::Max(1,P->Current().Count-1);})
                      .OnValueChanged_Lambda([this](float A){P->Seek(FMath::RoundToInt(A*(P->Current().Count-1)));})]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,5)
                    [
                        SNew(SHorizontalBox)
                        +SHorizontalBox::Slot().AutoWidth()[Button([]{return TEXT("−1");},TEXT("Предыдущий кадр"),[this]{P->Seek(P->Frame-1);})]
                        +SHorizontalBox::Slot().FillWidth(1).Padding(3,0)
                        [Button([this]{return P->Playing?TEXT("Пауза"):TEXT("Пуск");},TEXT("Пауза или продолжение"),[this]{P->Toggle();})]
                        +SHorizontalBox::Slot().AutoWidth()[Button([]{return TEXT("+1");},TEXT("Следующий кадр"),[this]{P->Seek(P->Frame+1);})]
                    ]
                    +SVerticalBox::Slot().AutoHeight()
                    [SNew(SHorizontalBox)
                      +SHorizontalBox::Slot().FillWidth(1)[Button([]{return TEXT("К началу");},TEXT("Остановить на первом кадре"),[this]{P->Seek(0);})]
                      +SHorizontalBox::Slot().FillWidth(1).Padding(3,0,0,0)
                      [Button([this]{return P->PingPong?TEXT("Туда-сюда"):P->Loop?TEXT("Цикл вкл"):TEXT("Цикл выкл");},TEXT("Выкл → с начала → туда и обратно. Обычный повтор может менять позу скачком. Обратный ход показывает готовые кадры."),
                       [this]{
                           const bool Off=!P->Loop && !P->PingPong;
                           P->PingPong=P->Loop;
                           P->Loop=Off;
                           P->Reverse=false;
                       })]]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,3)[Button(
                        []{return TEXT("Повторить с начала");},TEXT("Начать выбранный клип заново из той же позы"),
                        [this]{P->Select(P->Clip,true);})]
                    +SVerticalBox::Slot().AutoHeight()[Layers]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,1,0,4)
                    [Button([this]{return P->Grid?TEXT("Вернуть материал"):TEXT("Проверить UV");},TEXT("Клетка на исходных координатах"),[this]{P->ToggleGrid();})]
                    +SVerticalBox::Slot().AutoHeight()
                    [Button([]{return TEXT("Сбросить камеру");},TEXT("Вид спереди в полный рост"),[this]{State->View(false);})]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,5,0,0)
                    [SNew(STextBlock).ColorAndOpacity(Mint)
                      .ToolTipText(FText::FromString(TEXT("Сглаженный интервал кадра и время GPU в мс. Время GPU поступает с задержкой.")))
                      .Text_Lambda([this]{return FText::FromString(P->FrameMs>0?
                        FString::Printf(TEXT("Кадр %.1f   ·   GPU %.1f мс"),P->FrameMs,P->GpuMs):FString());})]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,5,0,0)
                    [Text(TEXT("ЛКМ   Орбита    ·    СКМ   Сдвиг\nКолесо   Масштаб"),Muted,10)]
                ]
            ]
        ];
    }
};
TSharedRef<SWidget> SurfacePanel(FSurfacePlayback& Player)
{
#if WITH_EDITOR
    if (Player.Fabric && !Player.Fabric->Reference) return FabricPanel(*Player.Fabric);
#endif
    return SNew(SSurfacePanel,Player);
}
}
