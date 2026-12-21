#include "TissuePlayback.h"
#if WITH_EDITOR
#include "../FitOrbit.h"
#include "ShoulderControl.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInterface.h"
#include "ProceduralMeshComponent.h"
#include "Styling/CoreStyle.h"
#include "UnrealClient.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"
#include "Widgets/SOverlay.h"

namespace TRPTissue
{
struct FStudio : FPlayback
{
    TRPNative::FFitDisplay Display;
    TRPNative::FSceneModel Model;
    TWeakObjectPtr<UGameViewportClient> Viewport;
    TSharedPtr<SWidget> Panel;
    FString Preview,Notice,File;
    int32 Slot=0;
    bool Reapply=false;
    void SetSlot(int N)
    {
        Slot=N;
        Notice.Reset();
        const TCHAR* Files[]={TEXT("TissueLab.json"),TEXT("TissueLab_B.json"),TEXT("TissueLab_C.json")};
        File=FPaths::ConvertRelativePathToFull((Preview.IsEmpty()?FPaths::ProjectSavedDir():Preview)/Files[N]);
    }
    int32 Zone=0, Ticks=0, Preset=2;
    bool Highlight=true, Rebind=true, All=false;
    void Camera()
    {
        Display.View(false);
        FBox Bounds(ForceInit);
        for (auto V:L.Body.Rest) Bounds+=FVector(V);
        Display.StudioHeight=Bounds.GetSize().Z*1.21;
        Model.Center=FVector(0,Bounds.GetCenter().Y,Bounds.GetCenter().Z+Display.StudioHeight*.049);
    }
    void Focus()
    {
        FBox Bounds(ForceInit);
        for (int I=0;I<NV;++I)
            if (L.Body.Dominant[I]==Zone) Bounds+=Display.Points[I];
        if (!Bounds.IsValid) return;
        Display.PanOffset=FVector::ZeroVector;
        Display.Zoom=1;
        Display.StudioHeight=FMath::Max(52.,Bounds.GetSize().GetMax()*1.25);
        Model.Center=Bounds.GetCenter()+FVector(0,0,Display.StudioHeight*.049);
    }
    void Edit()
    {
        Notice.Reset();
        Dirty=true;
        Reapply=true;
        Preset=-1;
    }
    void Switch(int B)
    {
        const int Old=L.Clip;
        if (!L.Select(B)) { Failed=true; return; }
        Play(Old,Playing);
        Camera();
        Rebind=true;
    }
    void Choose(int P)
    {
        L.Settings.Preset(P);
        Edit();
        Preset=P;
    }
    void Follow(float Gain)
    {
        if (L.Settings.ShoulderFollow==Gain) return;
        L.Settings.ShoulderFollow=Gain;
        // Rebuild the pose and its history even when the player is paused.
        Failed|=!L.Seek(L.Frame);
        Dirty=true;
        Notice.Reset();
    }
    void Parameter(int I,float Value)
    {
        for (int Z=0;Z<NZone;++Z)
            if (All || Z==Zone) L.Settings.V[Z][I]=FMath::Clamp(Value,Spec[I].Min,Spec[I].Max);
        Edit();
    }
    void Draw()
    {
        Display.Points.SetNumUninitialized(NV);
        for (int I=0;I<NV;++I)
        {
            const auto& P=L.Points[I];
            // Anny +X is anatomical left. Reflection also converts face winding for UE.
            Display.Points[I]=FVector(-P.X,P.Y,P.Z);
        }
        if (Rebind)
        {
            TArray<int32> Groups[7];
            const auto& Body=L.Body;
            for (int I=0;I<Body.Faces.Num();I+=3)
            {
                int Hits=0;
                for (int J=0;J<3;++J) Hits+=Body.Dominant[Body.Faces[I+J]]==Zone;
                Groups[Highlight && Hits>=2?5:4].Append(Body.Faces.GetData()+I,3);
            }
            auto* Mat=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
            const FLinearColor Colors[]={{.10f,.28f,.39f},{.12f,.88f,.64f},{.18f,.25f,.31f}};
            Display.Mesh->ClearAllMeshSections();
            Display.BindSections(Groups,Mat,Colors);
        }
        Display.Publish(Rebind);
        Rebind=Dirty=false;
    }
};

class STissuePanel final : public TRPNative::SFitOrbit
{
    FStudio* P=nullptr;
    const FLinearColor Accent{.21f,.94f,.74f}, Subtle{.55f,.72f,.82f}, White{.94f,.97f,1};
    TSharedRef<SWidget> Text(TFunction<FString()> Value,FLinearColor Color,int Size=10)
    {
        return SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(Size>10?TEXT("Bold"):TEXT("Regular"),Size))
            .ColorAndOpacity(Color).Text_Lambda([Value]{return FText::FromString(Value());});
    }
    TSharedRef<SWidget> Button(const FString& Title,const FString& Tip,TFunction<void()> Click,
                               TFunction<bool()> Selected=[] {return false;})
    {
        return SNew(SButton).ToolTipText(FText::FromString(Tip)).HAlign(HAlign_Center)
            .ContentPadding(FMargin(4,5)).ButtonColorAndOpacity_Lambda([Selected]{
                return Selected()?FLinearColor(.16f,.78f,.62f):FLinearColor(.22f,.33f,.44f);})
            .OnClicked_Lambda([Click]{Click(); return FReply::Handled();})
            [SNew(STextBlock).Font(FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),10))
                .ColorAndOpacity_Lambda([this,Selected]{return FSlateColor(Selected()?Accent:White);})
                .Text(FText::FromString(Title))];
    }
    TSharedRef<SHorizontalBox> Row(TSharedRef<SVerticalBox> Box)
    {
        auto R=SNew(SHorizontalBox);
        Box->AddSlot().AutoHeight().Padding(0,1)[R];
        return R;
    }
    void Heading(TSharedRef<SVerticalBox> Box,FString Title)
    {
        Box->AddSlot().AutoHeight().Padding(2,9,0,4)[Text([Title]{return Title;},Accent,11)];
    }
    TSharedRef<SWidget> Controls()
    {
        auto Box=SNew(SVerticalBox);
        Heading(Box,TEXT("Мягкие ткани"));
        auto Profiles=Row(Box);
        for (int I=0;I<P->L.Profiles.Num();++I)
            Profiles->AddSlot().Padding(1)[Button(TEXT("Anny ")+P->L.Profiles[I],TEXT("Сменить тело и начать текущее движение заново"),
                [this,I]{P->Switch(I);},[this,I]{return P->L.Profile==I;})];
        Box->AddSlot().AutoHeight().Padding(2,6)
            [SNew(SBox).Visibility_Lambda([this]{return P->L.Body.Shoulders.Spine==INDEX_NONE ?
                EVisibility::Collapsed:EVisibility::Visible;})
            [ShoulderControl([this]{return P->L.Settings.ShoulderFollow;},[this](float Gain){P->Follow(Gain);})]];
        auto Drivers=Row(Box);
        for (int I=0;I<3;++I)
        {
            const TCHAR* Titles[]={TEXT("Пружина"),TEXT("Усиление"),TEXT("Морфы")};
            const TCHAR* Help[]={TEXT("Spring Controller с прямым смещением поверхности"),
                TEXT("Отклик на ускорение и усиление от таза с прямым переносом"),
                TEXT("Тот же усиленный привод с направленными полями вместо прямого переноса")};
            Drivers->AddSlot().Padding(1)[Button(Titles[I],Help[I],[this,I]{P->L.Settings.Mode=I; P->Dirty=P->Reapply=true;},
                [this,I]{return P->L.Settings.Mode==I;})];
        }
        Heading(Box,TEXT("Пресет для всего тела"));
        auto R=Row(Box);
        for (int I=0;I<4;++I)
        {
            const TCHAR* Titles[]={TEXT("Скелет"),TEXT("Тихо"),TEXT("База"),TEXT("Сильно")};
            R->AddSlot().Padding(1)[Button(Titles[I],TEXT("Заменяет параметры всех областей, сохраняя привод"),
                [this,I]{P->Choose(I);},[this,I]{return P->Preset==I;})];
        }
        Heading(Box,TEXT("Область"));
        for (int I=0;I<NZone;++I)
        {
            if (!(I%3)) R=Row(Box);
            R->AddSlot().Padding(1)[Button(Labels[I],TEXT("Показать настройки этой области"),
                [this,I]{P->Zone=I; P->Rebind=true; P->All=false;},[this,I]{return P->Zone==I;})];
        }
        R=Row(Box);
        R->AddSlot().Padding(1)[Button(TEXT("Подсветка"),TEXT("Выделить область по преобладающему весу"),
            [this]{P->Highlight=!P->Highlight; P->Rebind=true;},[this]{return P->Highlight;})];
        R->AddSlot().Padding(1)[Button(TEXT("Все зоны"),TEXT("Дальнейшие изменения ползунков применяются ко всем областям"),
            [this]{P->All=!P->All;},[this]{return P->All;})];
        Box->AddSlot().AutoHeight().Padding(2,8,0,4)[Text([this]{
            return FString(P->All?TEXT("Все зоны"):Labels[P->Zone])+TEXT("    /    параметры");},Accent,11)];
        for (int I=0;I<count;++I)
        {
            auto Group=SNew(SVerticalBox).IsEnabled_Lambda([this,I]{return I!=extra || P->L.Settings.Mode!=Spring;})
                .ToolTipText(FText::FromString(Spec[I].Tip));
            auto Title=Row(Group);
            Title->AddSlot().FillWidth(1)[Text([I]{return FString(Spec[I].Label);},White)];
            Title->AddSlot().AutoWidth()[Text([this,I]{
                float V=P->L.Settings.V[P->Zone][I];
                if (P->All) for (auto& Values:P->L.Settings.V) if (V!=Values[I]) return FString(TEXT("разные"));
                return FString::Printf(TEXT("%.2f"),V);},Accent)];
            Group->AddSlot().AutoHeight()[SNew(SSlider).SliderHandleColor(Accent)
                .Value_Lambda([this,I]{return (P->L.Settings.V[P->Zone][I]-Spec[I].Min)/(Spec[I].Max-Spec[I].Min);})
                .OnValueChanged_Lambda([this,I](float U){P->Parameter(I,FMath::Lerp(Spec[I].Min,Spec[I].Max,U));})];
            Box->AddSlot().AutoHeight().Padding(2,2)[Group];
        }
        Heading(Box,TEXT("Профиль настроек"));
        R=Row(Box);
        for (int I=0;I<3;++I)
        {
            const TCHAR* Slots[]={TEXT("A"),TEXT("B"),TEXT("C")};
            R->AddSlot().Padding(1)[Button(Slots[I],TEXT("Выбрать файл. Запись и чтение выполняются отдельными кнопками."),
                [this,I]{P->SetSlot(I);},[this,I]{return P->Slot==I;})];
        }
        R=Row(Box);
        R->AddSlot().Padding(1)[Button(TEXT("Сброс"),TEXT("Сбросить область или все области, если включено общее редактирование"),
            [this]{P->L.Settings.Reset(P->All?-1:P->Zone); P->Edit();})];
        R->AddSlot().Padding(1)[Button(TEXT("Сохранить"),TEXT("Заменить выбранный профиль в Saved • привод и параметры всех зон"),[this]{
            P->Notice=P->L.Settings.Save(P->File)?TEXT("Профиль сохранён"):TEXT("Ошибка записи");})];
        R->AddSlot().Padding(1)[Button(TEXT("Загрузить"),TEXT("Прочитать выбранный профиль из Saved без смены тела и движения"),[this]{
            if (P->L.Settings.Load(P->File)) { P->Failed|=!P->L.Seek(P->L.Frame); P->Edit(); P->Notice=TEXT("Профиль загружен"); }
            else P->Notice=TEXT("Нет подходящего профиля");})];
        Box->AddSlot().AutoHeight().Padding(2,6)[Text([this]{return P->Notice;},Subtle)];
        return Box;
    }

    TSharedRef<SWidget> Animation()
    {
        auto Box=SNew(SVerticalBox);
        Heading(Box,TEXT("Анимация"));
        const TCHAR* Names[]={TEXT("Стойка"),TEXT("Поднять руки"),TEXT("Наклон"),TEXT("Наклон с руками"),
            TEXT("Согнуть локоть"),TEXT("Присед"),TEXT("Быстрый присед"),TEXT("Поворот"),
            TEXT("Резкий разворот"),TEXT("Ходьба"),TEXT("Широкий шаг"),TEXT("Сесть"),TEXT("Нога в сторону"),
            TEXT("Смена опоры и переворот"),TEXT("Контрольная серия")};
        for (int I=0;I<P->L.Keys.Num();++I)
        {
            FString Title=I<UE_ARRAY_COUNT(Names)?FString(Names[I]):P->L.Keys[I];
            if (P->L.Keys[I]==TEXT("reach")) Title=TEXT("Потянуться с разворотом");
            Box->AddSlot().AutoHeight().Padding(1)[Button(Title,TEXT("Начать с первого кадра и сбросить историю"),
                [this,I]{P->Play(I,I!=0);},[this,I]{return P->L.Clip==I;})];
        }
        Box->AddSlot().AutoHeight().Padding(2,8)[Text([this]{return FString::Printf(TEXT("%d / %d    ·    %.2f×"),
            P->L.Frame,P->L.Last(),P->Rate);},White,11)];
        Box->AddSlot().AutoHeight().Padding(2,2)[SNew(SSlider).SliderHandleColor(Accent)
            .ToolTipText(FText::FromString(TEXT("Перейти к кадру с пересчётом истории при текущих настройках")))
            .Value_Lambda([this]{return float(P->L.Frame)/FMath::Max(1,P->L.Last());})
            .OnValueChanged_Lambda([this](float U){P->Seek(FMath::RoundToInt(U*P->L.Last()));})];
        auto R=Row(Box);
        R->AddSlot().Padding(1)[Button(TEXT("Пуск"),TEXT("Продолжить с сохранением скорости тканей"),[this]{
            if (P->L.Frame==P->L.Last()) P->Play(P->L.Clip,true); else P->Playing=true;},[this]{return P->Playing;})];
        R->AddSlot().Padding(1)[Button(TEXT("Пауза"),TEXT("Остановить время"),[this]{P->Playing=false;},[this]{return !P->Playing;})];
        R->AddSlot().Padding(1)[Button(TEXT("+1"),TEXT("Один шаг в 1/60 с"),[this]{P->Step();})];
        R=Row(Box);
        R->AddSlot().Padding(1)[Button(TEXT("Цикл"),TEXT("Сбросить историю на границе. Если позы различаются, будет скачок"),
            [this]{P->Loop=!P->Loop;},[this]{return P->Loop;})];
        R->AddSlot().Padding(1)[Button(TEXT("С начала"),TEXT("Очистить историю и вернуться в начало"),
            [this]{P->Play(P->L.Clip,false);})];
        R=Row(Box);
        for (const float V:{.25f,.5f,1.f})
            R->AddSlot().Padding(1)[Button(FString::Printf(TEXT("%g×"),V),TEXT("Скорость просмотра без смены шага расчёта"),
                [this,V]{P->Rate=V;},[this,V]{return P->Rate==V;})];
        Box->AddSlot().AutoHeight().Padding(1)[Button(TEXT("Пересчитать кадр"),
            TEXT("Повторить с начала до этого кадра с новыми жёсткостью и затуханием"),[this]{P->Seek(P->L.Frame);})];
        Heading(Box,TEXT("Смещение · мм"));
        Box->AddSlot().AutoHeight().Padding(2,2)[Text([this]{return FString::Printf(TEXT("%s    %.2f"),Labels[P->Zone],
            P->L.PeakZone[P->Zone]);},White)];
        Box->AddSlot().AutoHeight().Padding(2,2)[Text([this]{return FString::Printf(TEXT("Всё тело    %.2f"),P->L.Peak);},White)];
        Heading(Box,TEXT("Камера"));
        R=Row(Box);
        R->AddSlot().Padding(1)[Button(TEXT("Область"),TEXT("Приблизить выбранную область в текущей позе"),
            [this]{P->Focus();})];
        R->AddSlot().Padding(1)[Button(TEXT("Вся фигура"),TEXT("Сбросить масштаб и поворот"),[this]{P->Camera();})];
        Box->AddSlot().AutoHeight().Padding(2,8)[Text([]{return FString(TEXT("ЛКМ   вращать\nСКМ   перемещать\nКолесо   масштаб"));},Subtle)];
        return Box;
    }
    TSharedRef<SWidget> Card(float Width,TSharedRef<SWidget> Body)
    {
        return SNew(SBox).WidthOverride(Width)[SNew(SBorder).Padding(12)
            .BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(FLinearColor(.013f,.024f,.043f,.96f))
            [SNew(SScrollBox)+SScrollBox::Slot()[Body]]];
    }
public:
    SLATE_BEGIN_ARGS(STissuePanel) {}
    SLATE_END_ARGS()
    void Construct(const FArguments&,FStudio& Studio)
    {
        P=&Studio;
        State=&P->Display;
        ChildSlot[SNew(SOverlay)
            +SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Fill).Padding(16)[Card(370,Controls())]
            +SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Fill).Padding(16)[Card(265,Animation())]];
    }
};

static TSharedPtr<FStudio> Current;
bool Tick(UWorld* World,const FString& Path,float Seconds)
{
    if (!Current)
    {
        Current=MakeShared<FStudio>();
        auto& P=*Current;
        if (!P.L.Init(World,Path)) return false;
        FString Dir;
        if (FParse::Value(FCommandLine::Get(),TEXT("TRPTissueTiming="),Dir))
        {
            if (!Timing(P,Dir)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_TISSUE_TIMING_COMPLETE"));
            FPlatformMisc::RequestExitWithStatus(false,0);
            return true;
        }
        if (FParse::Value(FCommandLine::Get(),TEXT("TRPTissueCheck="),Dir))
        {
            if (!Check(P.L,Dir)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_TISSUE_CHECK_COMPLETE"));
            FPlatformMisc::RequestExitWithStatus(false,0);
            return true;
        }
        FParse::Value(FCommandLine::Get(),TEXT("TRPTissuePreview="),P.Preview);
        P.SetSlot(0);
        P.Viewport=World->GetGameViewport();
        if (!P.Viewport.IsValid() || !P.Display.SetupStudio(World,true)) return false;
        P.Camera();
        P.Display.Mesh->SetCastShadow(false);
        P.Viewport->EngineShowFlags.SetStaticMeshes(false);
        P.Panel=SNew(STissuePanel,P);
        P.Viewport->AddViewportWidgetContent(P.Panel.ToSharedRef(),10);
        auto* PC=World->GetFirstPlayerController();
        PC->SetShowMouseCursor(true);
        PC->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false).SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock));
        PC->SetIgnoreMoveInput(true);
        PC->SetIgnoreLookInput(true);
        UE_LOG(LogTemp,Display,TEXT("TRP_TISSUE_READY profiles=%d clips=%d"),P.L.Profiles.Num(),P.L.Keys.Num());
    }
    auto& P=*Current;
    if (!P.Preview.IsEmpty())
    {
        ++P.Ticks;
        if (P.Ticks==70) FScreenshotRequest::RequestScreenshot(P.Preview/TEXT("start.png"),true,false);
        if (P.Ticks==85)
        {
            P.L.Settings.Mode=Boost;
            P.Choose(3);
            P.Play(6,false);
            P.Display.Angle=65;
            for (int K=0;K<45;++K) P.Advance();
            auto Before=P.L.Delta;
            P.Seek(45);
            if (Before!=P.L.Delta) return false;
            P.SetSlot(1);
        }
        if (P.Ticks==100) FScreenshotRequest::RequestScreenshot(P.Preview/TEXT("squat.png"),true,false);
        if (P.Ticks==110)
        {
            P.Switch(1); P.Play(1,true); P.Display.Angle=-25;
            if (P.L.Body.Shoulders.Spine!=INDEX_NONE)
            {
                P.Seek(69);
                P.Follow(0);
                const auto Before=P.L.Points;
                P.Follow(.5f);
                if (Before==P.L.Points) return false;
                P.Follow(0);
                if (Before!=P.L.Points) return false;
                P.Follow(.5f);
                P.Playing=true;
                UE_LOG(LogTemp,Display,TEXT("TRP_SHOULDER_PREVIEW paused=1 restored=1"));
            }
            P.Zone=6; P.Parameter(amplitude,1.75f);
            if (!P.L.Settings.Save(P.File)) return false;
        }
        if (P.Ticks==175)
        {
            P.Switch(2); P.Play(8,true); P.Zone=4;
            P.L.Settings.Reset();
            P.L.Settings.ShoulderFollow=0;
            if (!P.L.Settings.Load(P.File) || P.L.Settings.V[6][amplitude]!=1.75f) return false;
            if (P.L.Body.Shoulders.Spine!=INDEX_NONE && P.L.Settings.ShoulderFollow!=.5f) return false;
            P.L.Settings.Mode=Morph;
            P.Parameter(limit,8);
            P.Loop=true;
        }
        if (P.Ticks==203) FScreenshotRequest::RequestScreenshot(P.Preview/TEXT("turn.png"),true,false);
        if (P.Ticks==209) { P.Playing=false; P.Focus(); }
        if (P.Ticks==217) FScreenshotRequest::RequestScreenshot(P.Preview/TEXT("focus.png"),true,false);
        const int Reach=P.L.Keys.IndexOfByKey(TEXT("reach"));
        if (Reach!=INDEX_NONE && P.Ticks==220)
        {
            P.Switch(0); P.L.Settings.Mode=Spring; P.Choose(2);
            P.Play(Reach,true); P.Display.Angle=25;
        }
        if (Reach!=INDEX_NONE && P.Ticks==245) P.Seek(30);
        if (Reach!=INDEX_NONE && P.Ticks==252) FScreenshotRequest::RequestScreenshot(P.Preview/TEXT("reach.png"),true,false);
        if (P.Ticks==(Reach==INDEX_NONE ? 230 : 260))
        {
            UE_LOG(LogTemp,Display,TEXT("TRP_TISSUE_PREVIEW_COMPLETE"));
            FPlatformMisc::RequestExitWithStatus(false,0);
            return true;
        }
    }
    P.Pump(Seconds);
    if (P.Failed || (P.Reapply && !P.L.Apply())) return false;
    P.Reapply=false;
    if (P.Dirty || P.Rebind) P.Draw();
    P.Display.UpdateCamera(World,P.Model);
    return true;
}
void End()
{
    if (Current && Current->Viewport.IsValid() && Current->Panel)
        Current->Viewport->RemoveViewportWidgetContent(Current->Panel.ToSharedRef());
    Current.Reset();
}
}
#endif
