#include "Room.h"
#include "FitOrbit.h"
#include "Styling/CoreStyle.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Input/SSpinBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"
#include "Widgets/Notifications/SProgressBar.h"

namespace TRPRoom
{
class SControls final : public TRPNative::SFitOrbit
{
    FRoom* R=nullptr;
#if !UE_BUILD_SHIPPING
    TMap<FString,TWeakPtr<SButton>> Buttons;
#endif
    FLinearColor Paper{.012f,.022f,.037f,.965f}, Ink{.89f,.94f,.98f}, Hint{.49f,.63f,.74f};
    FLinearColor Accent{.19f,.87f,.74f}, Amber{1.f,.62f,.27f};
    FButtonStyle Style;
    using FAction=TFunction<void()>;
    using FTest=TFunction<bool()>;
    using FCaption=TFunction<FString()>;
    TSharedRef<STextBlock> Text(const FString& S,FLinearColor Color,int Size=11)
    {
        return SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(Size>11?TEXT("Bold"):TEXT("Regular"),Size))
            .ColorAndOpacity(Color).Text(FText::FromString(S));
    }
    TSharedRef<STextBlock> Readout(FCaption Fn,FLinearColor Color,int Size=11)
    {
        return SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),Size))
            .ColorAndOpacity(Color).Text_Lambda([Fn]{return FText::FromString(Fn());});
    }
#include "SettingHelp.inl"
    TSharedRef<SButton> Button(const FString& Label,FAction Fn,FTest On={},FTest Enabled={})
    {
        auto B=SNew(SButton).ButtonStyle(&Style).HAlign(HAlign_Center).VAlign(VAlign_Center).ContentPadding(FMargin(5,6))
            .ButtonColorAndOpacity_Lambda([On]{return On && On()?FLinearColor(.012f,.29f,.244f):FLinearColor(.052f,.087f,.13f);})
            .IsEnabled_Lambda([Enabled]{return !Enabled || Enabled();})
            .OnClicked_Lambda([Fn]{Fn();return FReply::Handled();})[Text(Label,Ink)];
#if !UE_BUILD_SHIPPING
        Buttons.Add(Label,B);
#endif
        if (const auto* Tip=ButtonHelp(Label)) B->SetToolTipText(FText::FromString(Tip));
        return B;
    }
    TSharedRef<SWidget> Row(std::initializer_list<TSharedRef<SWidget>> Items)
    {
        auto Line=SNew(SHorizontalBox);
        for (auto W:Items) Line->AddSlot().FillWidth(1).Padding(2,1)[W];
        return Line;
    }
    TSharedRef<SWidget> Field(int32 I)
    {
        const auto& F=Fields[I];
        const FString Tip=SettingHelp(I);
        auto Reset=Button(TEXT("R"),[this,I]{R->Adjust(I,Fields[I].Default);},
            [this,I]{return R->Edit.V[I]!=Fields[I].Default;});
        Reset->SetToolTipText(FText::FromString(TEXT("Вернуть базовое значение")));
        return SNew(SVerticalBox).ToolTipText(FText::FromString(Tip))
            +SVerticalBox::Slot().AutoHeight()
            [
                SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                [
                    Readout([this,I]{
                        FString S=Fields[I].Label;
                        if (R->Active.V[I]!=R->Edit.V[I]) S+=FString::Printf(TEXT("  ·  %.3g"),R->Active.V[I]);
                        return S;
                    },Ink)
                ]
                +SHorizontalBox::Slot().AutoWidth().Padding(2,0)
                [
                    SNew(SBox).WidthOverride(72)
                    [
                        SNew(SSpinBox<float>).MinValue(F.Min).MaxValue(F.Max)
                        .Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),11))
                        .MaxFractionalDigits(3).ToolTipText(FText::FromString(Tip)).Value_Lambda([this,I]{return R->Edit.V[I];})
                        .OnValueChanged_Lambda([this,I](float X){R->Adjust(I,X);})
                        .OnValueCommitted_Lambda([this,I](float X,ETextCommit::Type){R->Adjust(I,X);})
                    ]
                ]
                +SHorizontalBox::Slot().AutoWidth()[Reset]
            ]
            +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,7)
            [
                SNew(SSlider).ToolTipText(FText::FromString(Tip)).PreventThrottling(true).SliderBarColor(Hint).SliderHandleColor(Accent)
                .Value_Lambda([this,I]{return Fields[I].ToSlider(R->Edit.V[I]);})
                .OnValueChanged_Lambda([this,I](float X){R->Adjust(I,Fields[I].FromSlider(X));})
            ];
    }
    TSharedRef<SWidget> Card(TSharedRef<SWidget> Child)
    {
        return SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
            .BorderBackgroundColor(Paper).Padding(14)[Child];
    }
    TSharedRef<SWidget> Sidebar(TSharedRef<SVerticalBox> Box)
    {
        return SNew(SBox).WidthOverride(332)[Card(SNew(SScrollBox)+SScrollBox::Slot()[Box])];
    }
#include "StudyControls.inl"
#include "ComparisonControls.inl"
    TSharedRef<SWidget> Garment()
    {
        auto Box=SNew(SVerticalBox);
        Box->AddSlot().AutoHeight()[Text(TEXT("TRP   /   Примерочная"),Ink,15)];
        Box->AddSlot().AutoHeight().Padding(0,10,0,4)[Text(TEXT("01    Одежда и размер"),Accent,12)];
        Box->AddSlot().AutoHeight()[WardrobePanel()];
        if (R->Data.Animated() && !R->Results.IsEmpty())
        {
            Box->AddSlot().AutoHeight().Padding(0,5)[Button(R->Comparisons?TEXT("Настройки материала"):TEXT("Сравнения OpenRouter"),
                [this]{R->Comparisons=!R->Comparisons;R->Refresh=true;},{},[this]{return !R->Pending();})];
            if (R->Comparisons)
            {
                Box->AddSlot().AutoHeight()[ComparisonPanel()];
                return Sidebar(Box);
            }
        }
        if (R->Data.Grid())
        {
            Box->AddSlot().AutoHeight()[MapDetails()];
            return Sidebar(Box);
        }
        if (!R->Sim->Cloth.Num())
        {
            Box->AddSlot().AutoHeight().Padding(0,8)[Button(TEXT("Базовые параметры"),[this]{R->Load(R->Pair,{});})];
            return Sidebar(Box);
        }
        Box->AddSlot().AutoHeight().Padding(0,5)[Readout([this]{
            return FString::Printf(TEXT("%s   /   %.1f г"),R->Sim->Pins?TEXT("С опорой"):TEXT("Подвижная ткань"),R->Sim->Mass);},Hint)];
        Box->AddSlot().AutoHeight().Padding(0,6)[Text(TEXT("Материал   /   с перезапуском"),Amber,11)];
        for (int32 I=Warp;I<Pressure;++I)
        {
            if (I==Friction) Box->AddSlot().AutoHeight().Padding(0,6)[Text(TEXT("Контакт"),Accent,11)];
            Box->AddSlot().AutoHeight()[Field(I)];
        }
        Box->AddSlot().AutoHeight().Padding(0,4)[Row({
            Button(TEXT("Применить"),[this]{R->Load(R->Pair,R->Edit);},[this]{return R->Pending();}),
            Button(TEXT("Отменить"),[this]{R->Edit=R->Active;},{},[this]{return R->Pending();})
        })];
        Box->AddSlot().AutoHeight()[Button(TEXT("Базовые параметры тела и ткани"),[this]{R->Load(R->Pair,{});})];
        Box->AddSlot().AutoHeight().Padding(0,8)[Text(TEXT("Диапазоны шире проверенных.\nR возвращает значение поля."),Hint)];
        return Sidebar(Box);
    }
    TSharedRef<SWidget> Body()
    {
        auto Box=SNew(SVerticalBox);
        Box->AddSlot().AutoHeight().Padding(0,0,0,5)[Text(TEXT("02    Фигура"),Accent,12)];
        auto List=SNew(SHorizontalBox);
        const int32 Columns=5;
        for (int32 I=0;I<R->Figures.Num();++I)
        {
            if (I%Columns==0)
            {
                List=SNew(SHorizontalBox);
                Box->AddSlot().AutoHeight()[List];
            }
            const FString Key=R->Figures[I].Key;
            const auto Mode=R->Resolve(Key,R->GarmentKey());
            auto B=Button(Key,[this,Key]{R->Choose(Key,R->GarmentKey());},
                [this,Key]{return R->BodyKey()==Key;},
                [this,Mode]{return !R->Pending() && !Mode.IsEmpty();});
            B->SetToolTipText(FText::FromString(Mode.IsEmpty()?TEXT("Снимите вещь, чтобы выбрать эту фигуру"):
                R->Figures[I].Title+TEXT("   ·   ")+R->Figures[I].Sizes+
                (R->Source(Mode)->Animated()?TEXT("   ·   движение"):TEXT("   ·   статика"))));
            List->AddSlot().FillWidth(1).Padding(2)[B];
        }
        const auto* Figure=R->Figures.FindByPredicate([this](auto& F){return F.Key==R->BodyKey();});
        Box->AddSlot().AutoHeight().Padding(0,6)[Text(Figure->Title+TEXT("    /    ")+Figure->Sizes+TEXT(" см"),Hint)];
        if (R->Figures.ContainsByPredicate([this](const auto& F){return R->Resolve(F.Key,R->GarmentKey()).IsEmpty();}))
            Box->AddSlot().AutoHeight()[Text(TEXT("Для всех фигур снимите вещь"),Hint,10)];
        if (R->Data.Still()) return Sidebar(Box);
        Box->AddSlot().AutoHeight()[TissuePanel()];
        Box->AddSlot().AutoHeight().Padding(0,6)[Text(TEXT("Коэффициенты   /   со следующего шага"),Accent,10)];
        for (int32 I=Pressure;I<FieldCount;++I)
        {
            if (I>=Gain && (R->Data.Static() || R->Options.Kinematics==3)) continue;
            if (I<Gain && (R->Sim->Kind==TEXT("bare") || !R->Options.Response)) continue;
            if (I==Volume && R->Options.Response==1) continue;
            if (I==Gain || I==Drag || (I==InertiaScale && R->Options.Kinematics==1)) continue;
            if (I==Frequency) Box->AddSlot().AutoHeight().Padding(0,6)[Text(TEXT("Колебания   /   все зоны"),Accent,11)];
            if (I==Chest) Box->AddSlot().AutoHeight().Padding(0,6)[Text(TEXT("Амплитуда по зонам"),Accent,11)];
            Box->AddSlot().AutoHeight()[Field(I)];
        }
        Box->AddSlot().AutoHeight().Padding(0,6)[Text(TEXT("Наборы параметров"),Accent,11)];
        for (FString Name:{FString(TEXT("A")),FString(TEXT("B"))})
        {
            Box->AddSlot().AutoHeight()[Row({
                Button(TEXT("Записать ")+Name,[this,Name]{R->Profile(Name,true);},{},[this]{return !R->Pending();}),
                Button(TEXT("Загрузить ")+Name,[this,Name]{R->Profile(Name,false);},{},[this]{return !R->Pending();})
            })];
        }
        Box->AddSlot().AutoHeight().Padding(0,8)[Text(TEXT("A и B хранят коэффициенты.\nФигура и одежда остаются текущими."),Hint)];
        return Sidebar(Box);
    }
    TSharedRef<SWidget> Animation()
    {
        if (R->Data.Still()) return Card(Text(R->Data.Grid()?TEXT("Статическая примерка   /   выберите посадку для расчёта ткани"):
            TEXT("Стойка   /   анимация для этой фигуры пока недоступна"),Hint));
        auto Box=SNew(SVerticalBox);
        Box->AddSlot().AutoHeight().Padding(2,0,2,4)
        [
            SNew(SHorizontalBox)
            +SHorizontalBox::Slot().FillWidth(1)[Text(R->Data.Static()?TEXT("03    Нагрузка"):TEXT("03    Анимация"),Accent,12)]
            +SHorizontalBox::Slot().AutoWidth()[Readout([this]{
                if (R->Sim->Options.PullBack) return FString::Printf(TEXT("%s   ·   %d / 420"),
                    R->Sim->Drive?TEXT("Тяга спинки"):TEXT("Контроль без тяги"),R->Sim->PullStep);
                if (R->Warmup) return FString::Printf(TEXT("Посадка   %d / 300"),300-R->Warmup);
                if (R->Ended) return FString(TEXT("Завершено"));
                FString S=R->Clip<0?(R->Settle?(R->Sim->Moving?TEXT("Затухание"):TEXT("Усадка")):TEXT("Стойка")):
                    FString::Printf(TEXT("%s   ·   %d / %d"),*R->Data.Clips[R->Clip].Title,R->Frame,
                        R->Data.Clips[R->Clip].End-R->Data.Clips[R->Clip].Start);
                return R->Paused ? TEXT("Пауза   /   ")+S : S;
            },Ink,11)]
        ];
        auto List=SNew(SHorizontalBox);
        const auto Moves=R->Moves();
        for (int32 I=0;I<Moves.Num();++I)
        {
            if (I%4==0)
            {
                List=SNew(SHorizontalBox);
                Box->AddSlot().AutoHeight()[List];
            }
            const auto Move=Moves[I];
            List->AddSlot().FillWidth(1).Padding(2)[Button(Move.Title,[this,Move]{R->PlayFrom(Move);},
                [this,Move]{return R->Track()==Move.Track && R->Clip==Move.Index;},[this]{return !R->Pending();})];
        }
        Box->AddSlot().AutoHeight().Padding(2,4)
        [
            SNew(SBox).HeightOverride(3)[SNew(SProgressBar).FillColorAndOpacity(Accent)
            .Percent_Lambda([this]()->TOptional<float>{
                if (R->Sim->Options.PullBack) return float(R->Sim->PullStep)/420;
                return R->Clip<0?0.f:float(R->Frame)/(R->Data.Clips[R->Clip].End-R->Data.Clips[R->Clip].Start);
            })]
        ];
        Box->AddSlot().AutoHeight()[Row({
            Button(R->Data.Static()?TEXT("Сброс"):TEXT("Стойка"),[this]{R->Load(R->Pair,R->Active);},{},[this]{return !R->Pending();}),
            Button(TEXT("Пауза / ход"),[this]{R->Pause();},[this]{return R->Paused;}),
            Button(TEXT("+1 шаг"),[this]{R->Paused=true;R->Step();}),
            Button(TEXT("Цикл"),[this]{R->Loop=!R->Loop;},[this]{return R->Loop;}),
            Button(TEXT("¼×"),[this]{R->Rate=.25f;},[this]{return R->Rate==.25f;}),
            Button(TEXT("½×"),[this]{R->Rate=.5f;},[this]{return R->Rate==.5f;}),
            Button(TEXT("1×"),[this]{R->Rate=1;},[this]{return R->Rate==1;})
        })];
        return Card(Box);
    }
public:
#if !UE_BUILD_SHIPPING
    bool CheckComparisons()
    {
        if (R->Results.Num()!=78 || R->GarmentKey()!=TEXT("teagan34") || R->BodyKey()!=TEXT("A")) return false;
        for (int32 I=0;I<FieldCount;++I)
            if (!Field(I)->GetToolTip().IsValid()) return false;
        auto Click=[this](const TCHAR* Key)
        {
            auto B=Buttons.FindRef(Key).Pin();
            if (!B || !B->IsEnabled() || !B->GetToolTip().IsValid()) return false;
            B->SimulateClick();
            return true;
        };
        for (int32 I=0;I<6;++I)
        {
            const TCHAR* Labels[]={TEXT("База 2,5"),TEXT("Без связи"),TEXT("Затухание 0,25"),TEXT("Амплитуда 5"),
                TEXT("Частота 0,65"),TEXT("Частота 1,15")};
            if (!Click(Labels[I]) || R->ArchiveOsc!=I || R->Options.Coupled!=(I!=1) ||
                R->Active.V[Gain]!=(I==3?5.f:2.5f) || R->Active.V[Drag]!=(I==2?.25f:.45f) ||
                R->Active.V[Frequency]!=(I==4?.65f:I==5?1.15f:.85f)) return false;
            R->Step();
            if (R->Failed || !(R->Sim->TravelMm>0)) return false;
        }
        if (!Click(TEXT("K 1000")) || !Click(TEXT("Трение 0,05")) || !Click(TEXT("Мягкое тело"))) return false;
        for (int32 Arm=0;Arm<2;++Arm)
        {
            if (!Click(Arm?TEXT("Тянуть вверх"):TEXT("Без тяги")) || R->Active.V[Warp]!=1000 ||
                !R->Sim->Options.PullBack || R->Sim->Drive!=(Arm==1) || R->Sim->Pins<4) return false;
            for (int32 I=0;I<420;++I) R->Step();
            if (R->Failed || !R->Ended || R->Sim->PullStep!=420 || R->Sim->GripMm!=300*Arm ||
                !FMath::IsFinite(R->Sim->RearMm)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_COMPARE arm=%d grip=%.2f rear=%.2f"),Arm,R->Sim->GripMm,R->Sim->RearMm);
        }
        if (!Click(TEXT("Стойка")) || R->Sim->Pins || R->Sim->Options.PullBack || R->Ended) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_COMPARE_COMPLETE tooltips=%d profiles=6 archived=%d"),FieldCount,R->Results.Num());
        return true;
    }
    bool CheckActions()
    {
        auto Click=[this](const FString& Key)
        {
            auto B=Buttons.FindRef(Key).Pin();
            if (!B || !B->IsEnabled()) return false;
            B->SimulateClick();
            return true;
        };
        if (!Click(TEXT("Сильно")) || R->Active.V[Gain]!=2.5f || !Click(TEXT("Толчок вверх"))) return false;
        R->Step();
        if (!R->Sim->Moving || R->Sim->TravelMm<=0 || !Click(TEXT("Обычно")) || !Click(TEXT("Стойка"))) return false;
        return Click(TEXT("Пояс и низ")) && State->Arm && Click(TEXT("В полный рост")) && !State->Arm &&
            Click(TEXT("Скрыть ткань")) && R->HideCloth && Click(TEXT("Скрыть ткань")) && !R->HideCloth &&
            Click(TEXT("Цикл")) && R->Loop && Click(TEXT("Цикл")) && !R->Loop &&
            Click(R->Data.Clips[0].Title) && Click(TEXT("Пауза / ход")) && R->Paused && Click(TEXT("+1 шаг")) &&
            R->Frame==1 && Click(TEXT("Стойка")) && !R->Busy() && !R->Paused &&
            Click(TEXT("Без одежды")) && R->Sim->Cloth.IsEmpty() && Click(TEXT("Teagan 32")) &&
            R->GarmentKey()==TEXT("teagan32") && Click(TEXT("Юбка узкая 70")) && R->Switch(TEXT("catalog"));
    }
#endif
    SLATE_BEGIN_ARGS(SControls) {}
    SLATE_END_ARGS()
    void Construct(const FArguments&,FRoom* Room)
    {
        Style.SetNormal(FSlateRoundedBoxBrush(FLinearColor::White,4.f))
            .SetHovered(FSlateRoundedBoxBrush(FLinearColor(1.6f,1.6f,1.6f),4.f))
            .SetPressed(FSlateRoundedBoxBrush(FLinearColor(.65f,.65f,.65f),4.f));
        R=Room;
        State=&R->Display;
        ChildSlot.Padding(12)
        [
            SNew(SHorizontalBox)
            +SHorizontalBox::Slot().AutoWidth()[Garment()]
            +SHorizontalBox::Slot().FillWidth(1).Padding(12,0)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight()
                [
                    Card(SNew(SVerticalBox)
                        +SVerticalBox::Slot().AutoHeight()[Views()]
                        +SVerticalBox::Slot().AutoHeight().Padding(0,6,0,0).HAlign(HAlign_Center)
                        [Readout([this]{return Measurement();},Hint,10)]
                        +SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
                        [Readout([this]{
                            if (!R->Hardware) return FString(TEXT("Без аппаратного GPU   /   замер бюджета кадров отключён"));
                            return R->Adapter+(R->GpuMs>0?FString::Printf(TEXT("   /   GPU %.2f мс"),R->GpuMs):FString(TEXT("   /   GPU —")));
                        },Hint,10)])
                ]
                +SVerticalBox::Slot().AutoHeight().Padding(0,6).HAlign(HAlign_Center)
                [
                    Readout([this]{
                        if (R->Failed) return R->Message;
                        if (R->Pending()) return FString(TEXT("Нажмите «Применить». Рядом с названием — текущее значение"));
                        return R->Message;
                    },Amber)
                ]
                +SVerticalBox::Slot().FillHeight(1)[SNullWidget::NullWidget]
                +SVerticalBox::Slot().AutoHeight().Padding(0,5).HAlign(HAlign_Center)
                [Text(TEXT("ЛКМ  ·  вращать      СКМ  ·  двигать      Колесо  ·  масштаб"),Hint)]
                +SVerticalBox::Slot().AutoHeight()[Animation()]
            ]
            +SHorizontalBox::Slot().AutoWidth()[Body()]
        ];
    }
};
bool CheckPanel(TSharedRef<SWidget> Widget)
{
#if !UE_BUILD_SHIPPING
    Widget->SlatePrepass(1);
    UE_LOG(LogTemp,Display,TEXT("TRP_ROOM_LAYOUT desired=%s"),*Widget->GetDesiredSize().ToString());
    if (FParse::Param(FCommandLine::Get(),TEXT("TRPComparisonCheck")))
        return StaticCastSharedRef<SControls>(Widget)->CheckComparisons();
    return StaticCastSharedRef<SControls>(Widget)->CheckActions();
#else
    return false;
#endif
}
TSharedRef<SWidget> Panel(FRoom& Room)
{
    return SNew(SControls,&Room);
}
}
