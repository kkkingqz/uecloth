#include "WardrobeStudio.h"
#include "../FitOrbit.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Layout/SWidgetSwitcher.h"
#include "Widgets/Text/STextBlock.h"
#include "Widgets/SOverlay.h"
#include "RHI.h"

namespace TRPRoom::Studio
{
class SWardrobeStudio : public TRPNative::SFitOrbit
{
    FStudio* S=nullptr;
    int Tab=0;
    bool Hidden=false;
    using Box=TSharedRef<SVerticalBox>;
    using Row=TSharedRef<SHorizontalBox>;
    using Action=TFunction<void()>;
    using Check=TFunction<bool()>;
    const FLinearColor Mint{.22f,.9f,.72f}, Ink{.89f,.94f,1}, Faint{.54f,.69f,.77f};
    TSharedRef<SWidget> Label(TFunction<FString()> Get,FLinearColor Color,int Size=10)
    {
        return SNew(STextBlock).ColorAndOpacity(Color).AutoWrapText(true)
            .Font(FCoreStyle::GetDefaultFontStyle(Size>10?TEXT("Bold"):TEXT("Regular"),Size))
            .Text_Lambda([Get]{return FText::FromString(Get());});
    }
    void Heading(Box B,const FString& Name)
    {
        B->AddSlot().AutoHeight().Padding(3,10,3,4)[Label([Name]{return Name;},Mint,11)];
    }
    Row Line(Box B)
    {
        auto R=SNew(SHorizontalBox);
        B->AddSlot().AutoHeight()[R];
        return R;
    }
    void Button(Row R,const FString& Name,const FString& Tip,Action Click,Check On={},Check Show={})
    {
        R->AddSlot().FillWidth(1).Padding(2)[SNew(SButton)
            .Visibility_Lambda([Show]{return !Show || Show()?EVisibility::Visible:EVisibility::Collapsed;})
            .ContentPadding(FMargin(3,5)).HAlign(HAlign_Center).ToolTipText(FText::FromString(Tip))
            .ButtonColorAndOpacity_Lambda([On]{return On && On()?FLinearColor(.025,.32,.265):FLinearColor(.056,.098,.145);})
            .OnClicked_Lambda([Click]{Click();return FReply::Handled();})
            [SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),10)).ColorAndOpacity(Ink)
            .Text(FText::FromString(Name))]];
    }
    void Slider(Box B,FString Name,FString Tip,float Lo,float Hi,TFunction<float()> Read,TFunction<void(float)> Set,bool Log=false)
    {
        auto R=Line(B);
        R->AddSlot().FillWidth(1).Padding(4,4,2,0)[Label([Name]{return Name;},Ink)];
        R->AddSlot().AutoWidth().Padding(0,4,4,0)[SNew(STextBlock).ColorAndOpacity(Mint)
            .Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),10))
            .Text_Lambda([Read,Hi]{return FText::FromString(Hi>=1000?FString::Printf(TEXT("%.1f"),Read()):FString::Printf(TEXT("%.2f"),Read()));})];
        B->AddSlot().AutoHeight().Padding(3,0)[SNew(SSlider).ToolTipText(FText::FromString(Tip))
            .SliderBarColor(FLinearColor(.12f,.28f,.36f)).SliderHandleColor(Mint)
            .Value_Lambda([Read,Lo,Hi,Log]{float V=FMath::Clamp(Read(),Lo,Hi);
                return Log?FMath::Loge(V/Lo)/FMath::Loge(Hi/Lo):(V-Lo)/(Hi-Lo);})
            .OnValueChanged_Lambda([Set,Lo,Hi,Log](float T){Set(FMath::Clamp(Log?Lo*FMath::Pow(Hi/Lo,T):FMath::Lerp(Lo,Hi,T),Lo,Hi));})];
    }
    void Left(Box B)
    {
        using namespace TRPTissue;
        Heading(B,TEXT("TRP    /    В12       ПРИМЕРОЧНАЯ"));
        auto R=Line(B);
        for (int I=0;I<5;++I)
            Button(R,S->Figures[I],TEXT("Выбрать подготовленное тело MakeHuman 104"),[this,I]{Change(I,S->Outfit);},[this,I]{return S->Figure==I;});
        Heading(B,TEXT("Гардероб   ·   размер L"));
        const TCHAR* Titles[]={TEXT("Топ  W09"),TEXT("Майка  W21"),TEXT("Юбка  W44"),TEXT("Шорты  W13"),TEXT("Топ + майка"),TEXT("Топ + юбка"),TEXT("Только тело")};
        for (int I=0;I<7;++I)
        {
            if (I%2==0) R=Line(B);
            Button(R,Titles[I],TEXT("Сменить готовую посадку. Защитное покрытие не участвует в контактах."),
                [this,I]{Change(S->Figure,I);},[this,I]{return S->Outfit==I;});
        }
        B->AddSlot().AutoHeight().Padding(4)[Label([this]()->FString{
            if (S->Outfit==3) return TEXT("W13 · задний шов перерастягивается, особенно в приседе.");
            if ((S->Outfit==1 || S->Outfit==4) && S->Figure==2) return TEXT("W21 · на T возможна перегрузка лямок уже в стойке.");
            if (S->Outfit==4) return TEXT("Два слоя · возможны пересечения на груди.");
            if (S->Outfit==2 || S->Outfit==5) return TEXT("W44 · в глубоком приседе возможны складки с пересечениями.");
            return TEXT("Техническое покрытие не влияет на расчёт.");
        },Faint)];
        Heading(B,TEXT("Режим"));
        R=Line(B);
        Button(R,TEXT("Расчёт UE"),TEXT("Живая динамика тела и свободных участков через Chaos"),[this]{S->Live();},[this]{return !S->Reference;});
        Button(R,TEXT("Запись В11"),TEXT("Показать сохранённый результат с коррекциями В11 на том же кадре"),[this]{
            if (!S->Available()) {S->Note=TEXT("Для этого сочетания нет записи В11");return;}
            int Old=S->Frame; S->Reference=true;
            if (!S->Select(S->Move,false)) S->Live();
            S->Seek(Old);
        },[this]{return S->Reference;});
        Heading(B,TEXT("Движение"));
        R=Line(B);
        Button(R,TEXT("Стойка"),TEXT("Вернуться к начальной позе"),[this]{S->Select(0,false);},[this]{return S->Move==0;});
        Button(R,TEXT("Весь маршрут"),TEXT("Руки, наклон, присед, подъём, разворот и остановка без сброса"),[this]{S->Select(8,true);},[this]{return S->Move==8;});
        const TCHAR* Moves[]={TEXT("Подъём рук"),TEXT("Наклон"),TEXT("Выпрямление"),TEXT("Присед"),TEXT("Встать"),TEXT("Разворот"),
            TEXT("Остановка"),TEXT("Скручивание"),TEXT("Руки вверх"),TEXT("Руки + наклон"),TEXT("Локоть"),TEXT("Приседание"),
            TEXT("Быстрый присед"),TEXT("Поворот"),TEXT("Ходьба"),TEXT("Широкий шаг"),TEXT("Сесть"),TEXT("Нога в сторону")};
        for (int J=0;J<18;++J)
        {
            const int I=J<7?J+1:J+2;
            if (J%2==0) R=Line(B);
            Button(R,Moves[J],I>=10?TEXT("Дополнительная дорожка B/S/T. Переключает на расчёт UE."):TEXT("Начать движение"),
                [this,I]{S->Select(I,true);},[this,I]{return S->Move==I;},[this,I]{return S->Body.Keys.IsValidIndex(I);});
        }
        Slider(B,TEXT("Кадр"),TEXT("Перейти к позе. При скачке вперёд Chaos начинает с этой позы."),0,1,
            [this]{return float(S->Frame)/FMath::Max(1,S->Last);},[this](float V){S->Play=false;S->Seek(FMath::RoundToInt(V*S->Last));});
        R=Line(B);
        Button(R,TEXT("−1"),TEXT("Назад на кадр"),[this]{S->Play=false; S->Seek(S->Frame-1);});
        Button(R,TEXT("Пуск"),TEXT("Продолжить с текущей позы"),[this]{
            if ((!S->Reverse && S->Frame==S->Last) || (S->Reverse && S->Frame==0)) S->Seek(S->Reverse?S->Last:0);
            S->Play=true;},[this]{return S->Play;});
        Button(R,TEXT("Пауза"),TEXT("Остановить время"),[this]{S->Play=false;},[this]{return !S->Play;});
        Button(R,TEXT("+1"),TEXT("Вперёд на кадр"),[this]{S->Play=false; S->Seek(S->Frame+1);});
        R=Line(B);
        Button(R,TEXT("Цикл"),TEXT("Повторять выбранный отрезок"),[this]{S->Loop=!S->Loop;},[this]{return S->Loop;});
        Button(R,TEXT("Назад"),TEXT("Развернуть воспроизведение. Для пройденных кадров используется кэш ткани."),
            [this]{S->Reverse=!S->Reverse;},[this]{return S->Reverse;});
        Slider(B,TEXT("Скорость  ×"),TEXT("Целевая скорость. Живой расчёт может идти медленнее."),.05f,2,
            [this]{return S->Speed;},[this](float V){S->Speed=V;});
        Heading(B,TEXT("Камера"));
        R=Line(B);
        Button(R,TEXT("Сбросить"),TEXT("Вернуть общий план"),[this]{State->View(false);});
        Button(R,TEXT("Сзади"),TEXT("Повернуть на 180°"),[this]{State->Angle+=180;});
        Button(R,TEXT("Сбоку"),TEXT("Повернуть на 90°"),[this]{State->Angle+=90;});
        B->AddSlot().AutoHeight().Padding(4)[Label([]{return TEXT("ЛКМ — вращение. Колесо — зум. Зажатое колесо — перемещение.");},Faint)];
    }
    void Change(int B,int O)
    {
        if (!S->Equip(B,O)) {S->Note=TEXT("Ошибка загрузки. Проверьте целостность Room.");S->Play=S->Dirty=false;}
    }

    void Tissue(Box B)
    {
        using namespace TRPTissue;
        Heading(B,TEXT("Мягкие ткани"));
        Row R=Line(B);
        Button(R,TEXT("Все зоны"),TEXT("Применять изменения ко всем зонам. Показаны значения первой зоны."),
            [this]{S->Zone=-1;},[this]{return S->Zone==-1;});
        for (int I=0;I<NZone;++I)
        {
            if (I%2) R=Line(B);
            Button(R,Labels[I],TEXT("Изменить параметры этой области"),[this,I]{S->Zone=I;},[this,I]{return S->Zone==I;});
        }
        R=Line(B);
        const TCHAR* Modes[]={TEXT("Пружина"),TEXT("Усиление"),TEXT("Морф")};
        for (int I=0;I<3;++I)
            Button(R,Modes[I],TEXT("Выбрать привод В02 для всего тела"),[this,I]{S->Body.Settings.Mode=I;S->Live();},[this,I]{return S->Body.Settings.Mode==I;});
        for (int I=0;I<count;++I)
        {
            const auto& K=Spec[I];
            Slider(B,K.Label,K.Tip,K.Min,K.Max,[this,I]{return S->Body.Settings.V[FMath::Max(0,S->Zone)][I];},
                [this,I](float V){
                    for (int Z=0;Z<NZone;++Z) if (S->Zone<0 || Z==S->Zone) S->Body.Settings.V[Z][I]=V;
                    S->Live();});
        }
        Slider(B,TEXT("Следование за плечом"),TEXT("Доля подъёма плеча, переданная костям груди. В В11 использовался 0."),0,1,
            [this]{return S->Body.Settings.ShoulderFollow;},[this](float V){S->Body.Settings.ShoulderFollow=V;S->Live();});
        Slider(B,TEXT("Сдавливание  ×"),TEXT("Масштаб поля готовой посадки, включая вытеснение. Новое давление не вычисляется."),0,3,
            [this]{return S->Compression;},[this](float V){S->Compression=V;S->Live();});
        R=Line(B);
        Button(R,TEXT("База"),TEXT("Вернуть базовые значения В02"),[this]{S->Body.Settings.Preset(2);S->Live();});
        Button(R,TEXT("Сильно"),TEXT("Амплитуда 2,5 для всего тела"),[this]{S->Body.Settings.Preset(3);S->Live();});
        Button(R,TEXT("Зона ↺"),TEXT("Сбросить параметры выбранных зон"),[this]{S->Body.Settings.Reset(S->Zone);S->Live();});
    }
    void Cloth(Box B)
    {
        Heading(B,TEXT("Слой и фактура"));
        auto R=Line(B);
        Button(R,TEXT("Внешний"),TEXT("Выбрать основное изделие"),[this]{S->Layer=0;},[this]{return S->Layer==0;});
        Button(R,TEXT("Нижний топ"),TEXT("Изменить цвет и фактуру топа под верхним слоем"),
            [this]{S->Layer=1;},[this]{return S->Layer==1;},[this]{return S->Layers.Num()>1;});
        const TCHAR* Titles[]={TEXT("Рибана"),TEXT("Спорт"),TEXT("Поплин"),TEXT("Деним"),TEXT("Лён"),TEXT("Атлас"),TEXT("Джерси"),TEXT("Лента")};
        for (int I=0;I<8;++I)
        {
            if (I%2==0) R=Line(B);
            Button(R,Titles[I],TEXT("Только фактура PR4. Физические свойства применяются отдельно."),
                [this,I]{S->Fabric().Texture=I;S->Paint();},[this,I]{return S->Fabric().Texture==I;});
        }
        const TCHAR* Channels[]={TEXT("Красный"),TEXT("Зелёный"),TEXT("Синий")};
        for (int I=0;I<3;++I)
            Slider(B,Channels[I],TEXT("Цвет выбранной вещи в линейном RGB"),0,1,[this,I]{return S->Fabric().Color.Component(I);},
                [this,I](float V){S->Fabric().Color.Component(I)=V;S->Paint();});
        R=Line(B);
        Button(R,TEXT("Карта растяжения"),TEXT("Удлинение рёбер в сравнении с исходным лекалом"),[this]{S->Heat=!S->Heat; S->Paint();},[this]{return S->Heat;});
        B->AddSlot().AutoHeight().Padding(3)[Label([]{return TEXT("До 5% — синий, от 5% — зелёный, от 15% — жёлтый, от 30% — красный.");},Faint)];
        Heading(B,TEXT("Свободная ткань"));
        B->AddSlot().AutoHeight().Padding(3)[Label([this]()->FString{
            if (S->Layers.IsEmpty()) return TEXT("Сначала выберите изделие.");
            if (S->Layer || !S->Free()) return TEXT("Топ полностью закреплён. Расчёт свободной ткани недоступен.");
            return TEXT("Пресет меняет свойства Chaos. Посадка размера L остаётся прежней.");
        },Faint)];
        auto F=SNew(SVerticalBox).Visibility_Lambda([this]{return !S->Layer && S->Free()?EVisibility::Visible:EVisibility::Collapsed;});
        B->AddSlot().AutoHeight()[F];
        R=Line(F);
        Button(R,TEXT("Chaos"),TEXT("Включить или отключить расчёт свободных участков"),
            [this]{S->ChaosOn=!S->ChaosOn; S->Live();},[this]{return S->ChaosOn;});
        Button(R,TEXT("Пресет ткани"),TEXT("Применить к внешней вещи восемь свойств выбранного материала из каталога L"),
            [this]{
                static const float Presets[8][8]={
                    {150,30,24,.277f,220,.1f,1.96f,.42f},{37.5f,27.3f,13.3f,.238f,240,.1f,1.72f,.42f},
                    {3000,375,100,.345f,120,.1f,1.26f,.38f},{3000,1000,150,1,400,.14f,2.08f,.4f},
                    {3000,1000,120,.564f,180,.12f,1.42f,.42f},{3000,1000,48,.185f,95,.07f,1.24f,.25f},
                    {300,100,40,.244f,150,.1f,1.6f,.4f},{25,600,60,.352f,400,.1f,2.2f,.45f}};
                auto& A=S->Fabric();
                FMemory::Memcpy(A.Fields,Presets[A.Texture],sizeof(A.Fields));
                S->Live();
            });
        Slider(F,TEXT("Вклад Chaos"),TEXT("0 — только привязка, 1 — полный вес свободных вершин"),0,1,
            [this]{return S->Mix;},[this](float V){S->Mix=V;S->Live();});
        const TCHAR* Names[]={TEXT("Основа"),TEXT("Уток"),TEXT("Сдвиг"),TEXT("Изгиб"),TEXT("Плотность · г/м²"),TEXT("Затухание"),TEXT("Толщина · мм"),TEXT("Трение")};
        const TCHAR* Tips[]={TEXT("Жёсткость вдоль основы"),TEXT("Жёсткость поперёк основы"),TEXT("Сопротивление диагональной деформации"),
            TEXT("Сопротивление образованию складок"),TEXT("Масса квадратного метра"),TEXT("Потери при движении ткани"),
            TEXT("Толщина для самоконтакта и кинематического коллайдера"),TEXT("Трение ткани и коллайдера")};
        const float Lo[]={1,1,1,.001f,10,0,.1f,0},Hi[]={20000,20000,20000,1,1500,.99f,10,1};
        for (int I=0;I<8;++I) Slider(F,Names[I],Tips[I],Lo[I],Hi[I],[this,I]{return S->Fabric().Fields[I];},
            [this,I](float V){S->Fabric().Fields[I]=V;S->Live();},I<3);
        auto Band=SNew(SVerticalBox).Visibility_Lambda([this]{
            return !S->Layers.IsEmpty() && S->Layers[0].Band.Contains(1)?EVisibility::Visible:EVisibility::Collapsed;});
        F->AddSlot().AutoHeight()[Band];
        Slider(Band,TEXT("Жёсткость пояса  ×"),TEXT("Множитель основы, утка и сдвига только для пояса. Длина и закрепление сохраняются."),.1f,10.f,
            [this]{return S->Fabric().BandScale;},[this](float V){S->Fabric().BandScale=V;S->Live();},true);
        Button(Line(F),TEXT("Вернуть исходную ткань"),TEXT("Сбросить настройки выбранного изделия"),
            [this]{S->Fabric()=S->Layers[S->Layer].Original;S->Live();S->Paint();});
    }
    void Right(Box B)
    {
        Heading(B,TEXT("Настройки"));
        auto R=Line(B);
        Button(R,TEXT("Тело"),TEXT("Динамика девяти зон"),[this]{Tab=0;},[this]{return Tab==0;});
        Button(R,TEXT("Ткань"),TEXT("Цвет, материал и Chaos Cloth"),[this]{Tab=1;},[this]{return Tab==1;});
        B->AddSlot().AutoHeight().Padding(4)[Label([this]{return S->Reference?
            TEXT("Запись В11. Правка физики включает расчёт UE."):TEXT("Посадка из кэша. Без коррекции контактов Python / CUDA.");},Faint)];
        auto A=SNew(SVerticalBox),C=SNew(SVerticalBox);
        Tissue(A); Cloth(C);
        B->AddSlot().AutoHeight()[SNew(SWidgetSwitcher).WidgetIndex_Lambda([this]{return Tab;})
            +SWidgetSwitcher::Slot()[A]+SWidgetSwitcher::Slot()[C]];
        Heading(B,TEXT("Пресет сцены"));
        R=Line(B);
        for (int I=0;I<3;++I)
            Button(R,FString::Printf(TEXT("%d"),I+1),TEXT("Выбрать слот сохранения"),[this,I]{S->Slot=I;},[this,I]{return S->Slot==I;});
        R=Line(B);
        Button(R,TEXT("Сохранить"),TEXT("Записать настройки, экипировку и позу в Saved/V12"),[this]{S->Save(false);});
        Button(R,TEXT("Открыть"),TEXT("Восстановить пресет. Скорости Chaos не сохраняются."),[this]{S->Save(true);});
        Button(R,TEXT("Сброс"),TEXT("Вернуть исходные параметры тела и текущей одежды"),[this]{S->Reset();});
    }
    TSharedRef<SWidget> Side(Box B)
    {
        return SNew(SBox).WidthOverride(286).Visibility_Lambda([this]{return Hidden?EVisibility::Collapsed:EVisibility::Visible;})
            [SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(FLinearColor(.012,.023,.04,.965))
            .Padding(FMargin(10,5,7,12))[SNew(SScrollBox)+SScrollBox::Slot()[B]]];
    }
public:
    SLATE_BEGIN_ARGS(SWardrobeStudio){}
    SLATE_END_ARGS()
    void Construct(const FArguments&,FStudio& In)
    {
        S=&In; State=&S->View;
        auto A=SNew(SVerticalBox),B=SNew(SVerticalBox);
        Left(A); Right(B);
        auto Bar=SNew(SVerticalBox);
        auto R=Line(Bar);
        Button(R,TEXT("Панели"),TEXT("Скрыть или вернуть настройки"),[this]{Hidden=!Hidden;});
        Button(R,TEXT("Метрики"),TEXT("Текущее время кадра и память процесса"),[this]{S->Technical=!S->Technical;},[this]{return S->Technical;});
        Button(R,TEXT("Выход"),TEXT("Закрыть сцену"),[]{FPlatformMisc::RequestExit(false);});
        auto Info=SNew(SVerticalBox);
        Info->AddSlot().AutoHeight()[Label([this]{return S->Status();},Mint,11)];
        Info->AddSlot().AutoHeight()[Label([this]{return S->Note;},Ink)];
        Info->AddSlot().AutoHeight()[Label([this]()->FString{
            if (!S->Technical) return {};
            const double GPU=FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
            const double Mem=FPlatformMemory::GetStats().UsedPhysical/1048576.;
            return FString::Printf(TEXT("Кадр %.1f мс   ·   сцена %.1f мс\nGPU %.1f мс   ·   RAM %.0f МиБ"),S->FrameMs,S->Ms,GPU,Mem);
        },Faint)];
        ChildSlot[SNew(SOverlay)
            +SOverlay::Slot().HAlign(HAlign_Left)[Side(A)]
            +SOverlay::Slot().HAlign(HAlign_Right)[Side(B)]
            +SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Top).Padding(0,8)
                [SNew(SBox).WidthOverride(290)[Bar]]
            +SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Bottom).Padding(0,6)
                [SNew(SBox).WidthOverride(380)[SNew(SBorder).Padding(8)
                .BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(FLinearColor(.012,.023,.04,.93))[Info]]]];
    }
};
TSharedRef<SWidget> Panel(FStudio& Studio) { return SNew(SWardrobeStudio,Studio); }
}
