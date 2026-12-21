#if WITH_EDITOR
#include "FabricLab.h"
#include "FitOrbit.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Input/SNumericEntryBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"

namespace TRPRoom
{
class SFabricPanel final : public TRPNative::SFitOrbit
{
    FFabricLab* Lab=nullptr;
    const FLinearColor Ink{.87,.94,1}, Muted{.5,.63,.74}, Mint{.19,.89,.73};
    TSharedRef<SVerticalBox> List=SNew(SVerticalBox);
    TSharedRef<SWidget> Label(TFunction<FString()> Value,FLinearColor Tint,int32 Size=10)
    {
        return SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(Size>10?TEXT("Bold"):TEXT("Regular"),Size))
            .ColorAndOpacity(Tint).Text_Lambda([Value]{return FText::FromString(Value());});
    }
    TSharedRef<SWidget> Button(const FString& Text,TFunction<void()> Click)
    {
        return SNew(SButton).ContentPadding(FMargin(6,4)).HAlign(HAlign_Center)
            .ButtonColorAndOpacity(FLinearColor(.05,.14,.19))
            .OnClicked_Lambda([Click]{Click(); return FReply::Handled();})
            [Label([Text]{return Text;},Ink)];
    }
    void Row(TSharedRef<SWidget> Child,float Padding=2)
    {
        List->AddSlot().AutoHeight().Padding(0,Padding)[Child];
    }
    void Stepper(TFunction<FString()> Text,TFunction<void(int32)> Step)
    {
        Row(SNew(SHorizontalBox)
            +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("‹"),[Step]{Step(-1);})]
            +SHorizontalBox::Slot().FillWidth(1).HAlign(HAlign_Center).VAlign(VAlign_Center)[Label(Text,Ink,11)]
            +SHorizontalBox::Slot().AutoWidth()[Button(TEXT("›"),[Step]{Step(1);})]);
    }
    void Number(int32 I,FString Name,float Low,float High,const FString& Hint)
    {
        auto Box=SNew(SNumericEntryBox<float>).AllowSpin(true).MinValue(Low).MaxValue(High)
            .MinSliderValue(Low).MaxSliderValue(High).MaxFractionalDigits(3)
            .Value_Lambda([this,I]()->TOptional<float>{return Lab->Current().Edit.Values[I];})
            .OnValueChanged_Lambda([this,I,Low,High](float X){
                if (FMath::IsFinite(X)) Lab->Change([&](auto& S,const auto&){S.Values[I]=FMath::Clamp(X,Low,High);});
            });
        Row(SNew(SHorizontalBox).ToolTipText(FText::FromString(Hint))
            .Visibility_Lambda([this,I]{return Lab->Current().Inner() && I<8 && I!=6?EVisibility::Collapsed:EVisibility::Visible;})
            +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[Label([Name]{return Name;},Ink)]
            +SHorizontalBox::Slot().AutoWidth().Padding(4,0).VAlign(VAlign_Center)[Label([this,I]{
                auto& Q=Lab->Current();
                return FString::Printf(TEXT("%.3g → %.3g"),Q.Source.Values[I],Q.Applied.Values[I]);},Muted)]
            +SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(76)[Box]],1);
    }
#include "WardrobeControls.inl"
public:
    SLATE_BEGIN_ARGS(SFabricPanel){}
    SLATE_END_ARGS()
    void Construct(const FArguments&,FFabricLab& Editor)
    {
        Lab=&Editor; State=&Lab->P.Display;
        Row(Label([this]{return Lab->P.Body+TEXT("   /   ")+(Lab->Shared?Lab->OutfitTitle():Lab->P.Item)+TEXT("     L");},Mint,13));
        Row(Label([this]{return Lab->Note;},Ink));
        auto Main=List;
        List=SNew(SVerticalBox);
        auto Controls=List;
        if (Lab->Shared)
        {
            OutfitControls();
            List=SNew(SVerticalBox);
        }
        Stepper([this]{return Lab->Selection<0?TEXT("Вся вещь  ·  ")+Lab->Current().Key.Left(3):Lab->Current().Label;},
            [this](int32 D){const int32 N=Lab->Pieces.Num()+1; Lab->Selection=(Lab->Selection+1+D+N)%N-1;});
        Stepper([this]{
            const auto& E=Lab->Current().Edit;
            for (int32 I=0;I<Lab->Pieces.Num();++I) if (Lab->Selected(I) && Lab->Pieces[I].Edit.Code!=E.Code) return FString(TEXT("Разные ткани"));
            return Lab->Tiles[Lab->Tile(E.Code)].Label;
        },[this](int32 D){
            const int32 N=Lab->Tiles.Num();
            Lab->Preset(Lab->Tiles[(Lab->Tile(Lab->Current().Edit.Code)+D+N)%N].Defaults.Code);
        });
        Row(SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).Padding(4)
            .BorderBackgroundColor_Lambda([this]{return FLinearColor::FromSRGBColor(Lab->Current().Edit.Color);}));
        for (int32 I=0;I<3;++I)
        {
            Row(SNew(SHorizontalBox)
                +SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(52)[Label([this,I]{
                    auto C=Lab->Current().Edit.Color;
                    return FString::Printf(TEXT("%c  %d"),TEXT("RGB")[I],I==0?C.R:(I==1?C.G:C.B));},Muted)]]
                +SHorizontalBox::Slot().FillWidth(1)[SNew(SSlider).ToolTipText(FText::FromString(TEXT("Цвет sRGB · без сброса движения")))
                .Value_Lambda([this,I]{auto C=Lab->Current().Edit.Color;return (I==0?C.R:(I==1?C.G:C.B))/255.f;})
                .OnValueChanged_Lambda([this,I](float X){
                    Lab->Change([&](auto& S,const auto&){auto& C=S.Color;(I==0?C.R:(I==1?C.G:C.B))=FMath::RoundToInt(X*255);});
                    Lab->Paint();
                })],0);
        }
        Row(Label([this]{return Lab->Dirty()?TEXT("Есть изменения  ·  нужна примерка"):TEXT("Физика применена");},Mint,11));
        Row(Label([this]{return Lab->Selection<0?TEXT("Показана спинка · правка всей вещи"):TEXT("Правка выбранной детали");},Muted));
        Row(Label([]{return TEXT("Параметр           Исходное → сейчас       Ввод");},Muted));
        const FString Local=TEXT("Карта на вершинах Chaos. Повторить примерку. Диапазон экспериментальный");
        const FString Global=TEXT("Общее значение Chaos по площади наружных деталей. Повторить примерку");
        Number(0,TEXT("Основа"),1,20000,Local);
        Number(1,TEXT("Уток"),1,20000,Local);
        Number(2,TEXT("Косая"),1,20000,Local);
        Number(3,TEXT("Изгиб"),.001f,1,Local);
        Number(4,TEXT("Масса, г/м²"),10,1500,Local);
        Number(5,TEXT("Демпфирование"),0,.99f,Global);
        Number(6,TEXT("Толщина, мм"),.1f,10,Global+TEXT(". Зазор посадки меняется локально"));
        Number(7,TEXT("Трение о тело"),0,1,Global);
        Number(8,TEXT("Прижим, ×"),0,1,TEXT("Доля прижима V08 на коже. Повторить примерку"));
        Row(Label([]{return TEXT("Рабочее удлинение · лёгкая нагрузка");},Mint));
        for (int32 I=0;I<3;++I) Number(12+I,I==0?TEXT("Основа, %"):I==1?TEXT("Уток, %"):TEXT("Косая, %"),0,300,
            TEXT("Из каталога. Влияет на натяжение и посадку. Жёсткость Chaos задаётся отдельно"));
        Row(Label([]{return TEXT("Пределы · 0 означает «неизвестен»");},Mint));
        for (int32 I=0;I<3;++I) Number(9+I,I==0?TEXT("Основа, %"):I==1?TEXT("Уток, %"):TEXT("Косая, %"),0,300,
            TEXT("Опытный предел для посадки и карты. Превышение возможно. Рабочее удлинение каталога задаётся отдельно"));
        Row(Label([this]{
            const auto& A=Lab->Current();
            return FString::Printf(TEXT("Пик на детали  %.1f / %.1f / %.1f %%"),A.Peak[0],A.Peak[1],A.Peak[2]);
        },Muted));
        Row(Label([this]{
            for (const auto& A:Lab->Pieces)
                for (int32 I=0;I<3;++I)
                    if (A.Applied.Values[9+I]>0 && A.Peak[I]>A.Applied.Values[9+I])
                        return FString::Printf(TEXT("Выше предела · %s · %.1f > %.1f %%"),*A.Label,A.Peak[I],A.Applied.Values[9+I]);
            return FString(TEXT("Основа / уток / косая · текущий кадр"));
        },FLinearColor(1,.62,.28)));
        if (Lab->Shared) Row(Button(TEXT("Отменить правки физики"),[this]{Lab->CancelChanges();}));
        Row(Button(TEXT("Повторить примерку"),[this]{Lab->Fit();}));
        Row(SNew(SHorizontalBox)
            +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Записать ткань"),[this]{Lab->Save();})]
            +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Читать ткань"),[this]{if (!Lab->Restore()) Lab->Note=TEXT("Проверьте файл пресета");})]);
        Row(SNew(SHorizontalBox)
            +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Сброс выбора"),[this]{Lab->Reset(false);})]
            +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Сброс всего"),[this]{Lab->Reset(true);})]);
        Stepper([this]{
            const TCHAR* Names[]={TEXT("Фактура ткани"),TEXT("Карта · основа"),TEXT("Карта · уток"),TEXT("Карта · косая +"),TEXT("Карта · косая −")};
            return FString(Names[Lab->Direction+1]);
        },[this](int32 D){Lab->Direction=(Lab->Direction+1+D+5)%5-1; Lab->P.Shown=-1;});
        Row(Label([]{return TEXT("Без предела 0–100% · красный выше предела");},Muted));
        if (Lab->Shared)
        {
            List->SetVisibility(TAttribute<EVisibility>::CreateLambda([this]{
                return Lab->Pieces.IsEmpty()?EVisibility::Collapsed:EVisibility::Visible;
            }));
            Controls->AddSlot().AutoHeight()[List];
            List=Controls;
        }
        else
        {
            Row(Label([this]{return FString::Printf(TEXT("%s    %d / %d"),Lab->P.Item.StartsWith(TEXT("W44"))?TEXT("Присед"):TEXT("Наклон"),
                Lab->P.Frame-36,Lab->P.Current().Count-37);},Mint));
            Row(SNew(SSlider).Value_Lambda([this]{return float(Lab->P.Frame)/(Lab->P.Current().Count-1);})
                .OnValueChanged_Lambda([this](float T){Lab->P.Seek(FMath::RoundToInt(T*(Lab->P.Current().Count-1)));}));
            Row(SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Пуск / пауза"),[this]{Lab->P.Toggle();})]
                +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("В начало"),[this]{Lab->P.Seek(36);})]);
        }
        Row(Label([]{return TEXT("ЛКМ · орбита     СКМ · сдвиг     Колесо · зум");},Muted));
        Main->AddSlot().FillHeight(1)[SNew(SScrollBox).IsEnabled_Lambda([this]{return !Lab->Busy();})+SScrollBox::Slot()[List]];
        ChildSlot.HAlign(HAlign_Left).VAlign(VAlign_Fill).Padding(12)
            [SNew(SBox).WidthOverride(337)[SNew(SBorder).Padding(12)
            .BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
            .BorderBackgroundColor(FLinearColor(.012,.023,.04,.97))[Main]]];
    }
};
TSharedRef<SWidget> FabricPanel(FFabricLab& Lab){return SNew(SFabricPanel,Lab);}
}
#endif
