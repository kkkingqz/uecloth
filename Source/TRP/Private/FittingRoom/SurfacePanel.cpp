#include "SurfacePlayback.h"
#include "FitOrbit.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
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
    const FLinearColor Ink{.90,.96,1}, Muted{.47,.61,.72}, Mint{.24,.94,.77};
    TSharedRef<STextBlock> Text(const FString& Title,FLinearColor Color,int32 Size=11)
    {
        return SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(Size>11?TEXT("Bold"):TEXT("Regular"),Size))
            .ColorAndOpacity(Color).Text(FText::FromString(Title));
    }
    TSharedRef<SWidget> Button(TFunction<FString()> Label, const FString& Tip,TFunction<void()> Action,int32 Index=-1)
    {
        return SNew(SButton).ToolTipText(FText::FromString(Tip)).HAlign(HAlign_Center)
            .ContentPadding(FMargin(6,5)).ButtonColorAndOpacity_Lambda([this,Index]{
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
        auto List=SNew(SScrollBox);
        for (int32 I=0; I<P->Clips.Num(); ++I)
        {
            const auto& C=P->Clips[I];
            List->AddSlot().Padding(0,1)[Button([this,I]{return P->Clips[I].Label;},
                FString::Printf(TEXT("Воспроизвести с начала · %d кадров"),C.Count),[this,I]{P->Select(I,true);},I)];
        }
        auto Modes=SNew(SVerticalBox);
        if (P->Hybrid)
        {
            const TCHAR* Names[]={TEXT("Houdini целиком"),TEXT("Chaos  ·  граница"),TEXT("Chaos  ·  переход 4 см")};
            for (int32 I=0;I<3;++I)
            {
                FString Name=Names[I];
                Modes->AddSlot().AutoHeight().Padding(0,1)[Button(
                    [this,I,Name]{return (P->Mode==I?TEXT("●  "):TEXT(""))+Name;},
                    I==0?TEXT("Воспроизвести исходную запись"):TEXT("Записанный верх и свободный низ Chaos. Первый расчёт до выбранного кадра занимает время."),
                    [this,I]{P->Playing=false; P->SetMode(I);})];
            }
        }
        ChildSlot.HAlign(HAlign_Left).VAlign(VAlign_Fill).Padding(16)
        [
            SNew(SBox).WidthOverride(244)
            [
                SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
                .BorderBackgroundColor(FLinearColor(.012f,.023f,.04f,.965f)).Padding(15)
                [
                    SNew(SVerticalBox)
                    +SVerticalBox::Slot().AutoHeight()[Text(TEXT("SF7    /    WARDROBE     •     60 Гц"),Mint,10)]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,8,0,1)[Text(P->Title,Ink,15)]
                    +SVerticalBox::Slot().AutoHeight()[Text(P->Body+TEXT("     ·     ")+P->Item+TEXT("     ·     ")+P->Size,Muted)]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,8,0,0)[Modes]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,10,0,6)[Text(TEXT("ДВИЖЕНИЕ"),Mint,10)]
                    +SVerticalBox::Slot().FillHeight(1)[List]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,7)
                    [SNew(STextBlock).ColorAndOpacity(Ink).Text_Lambda([this]{return FText::FromString(
                        FString::Printf(TEXT("%s    %d / %d"),*P->Current().Label,P->Frame+1,P->Current().Count));})]
                    +SVerticalBox::Slot().AutoHeight()
                    [SNew(SSlider).SliderHandleColor(Mint).Value_Lambda([this]{return float(P->Frame)/FMath::Max(1,P->Current().Count-1);})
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
                      [Button([this]{return P->Loop?TEXT("Цикл вкл"):TEXT("Цикл выкл");},TEXT("Повторять выбранное движение"),[this]{P->Loop=!P->Loop;})]]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,12,0,4)
                    [Button([this]{return P->Grid?TEXT("Вернуть материал"):TEXT("Проверить UV");},TEXT("Клетка на исходных координатах"),[this]{P->ToggleGrid();})]
                    +SVerticalBox::Slot().AutoHeight()
                    [Button([]{return TEXT("Сбросить камеру");},TEXT("Вид спереди в полный рост"),[this]{State->View(false);})]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,10,0,0)
                    [Text(TEXT("ЛКМ   Орбита    ·    СКМ   Сдвиг\nКолесо   Масштаб"),Muted,10)]
                ]
            ]
        ];
    }
};
TSharedRef<SWidget> SurfacePanel(FSurfacePlayback& Player) {return SNew(SSurfacePanel,Player);}
}
