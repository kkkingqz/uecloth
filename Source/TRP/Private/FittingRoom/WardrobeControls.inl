// Part of SFabricPanel. The two outer items currently have distinct motion inputs.
void OutfitControls()
{
    auto Figures=SNew(SHorizontalBox);
    for (const FString& Body:{FString(TEXT("B")),FString(TEXT("S")),FString(TEXT("T"))})
        Figures->AddSlot().FillWidth(1).Padding(1,0)[Button(TEXT("Anny ")+Body,[this,Body]{
            Lab->Switch(Body,Lab->P.Item.Left(3),Lab->HasOuter(),Lab->HasInner());
        })];
    Row(Figures);
    if (Lab->Mira)
        Row(SNew(SButton).HAlign(HAlign_Center).ContentPadding(FMargin(3,5))
            .ToolTipText(FText::FromString(TEXT("Idle для тела и лица. Пуск движения выключает Idle.")))
            .ButtonColorAndOpacity_Lambda([this]{
                return Lab->Mira->Enabled ? FLinearColor(.02,.35,.28) : FLinearColor(.05,.14,.19); })
            .OnClicked_Lambda([this]{
                Lab->ToggleIdle();
                return FReply::Handled();
            })[Label([this]{return Lab->Mira->Enabled ? TEXT("Idle тела и лица · вкл") : TEXT("Idle тела и лица · выкл");},Ink)]);
    auto Items=SNew(SHorizontalBox);
    for (const FString& Code:{FString(TEXT("W21")),FString(TEXT("W44")),FString(TEXT("W09"))})
    {
        Items->AddSlot().FillWidth(1).Padding(1,0)
        [SNew(SButton).HAlign(HAlign_Center).ContentPadding(FMargin(3,5))
            .ButtonColorAndOpacity_Lambda([this,Code]{
                return (Code==TEXT("W09")?Lab->HasInner():Lab->HasOuter() && Lab->P.Item.StartsWith(Code))
                    ?FLinearColor(.02,.35,.28):FLinearColor(.05,.14,.19);})
            .OnClicked_Lambda([this,Code]{
                const auto& Item=Lab->P.Item;
                const bool Top=Code==TEXT("W09");
                Lab->Switch(Item.Mid(4,1),Top?Item.Left(3):Code,
                    Top?Lab->HasOuter():!(Lab->HasOuter() && Item.StartsWith(Code)),Top?!Lab->HasInner():Lab->HasInner());
                return FReply::Handled();
            })[Label([Code]{return Code==TEXT("W09")?TEXT("Топ"):Code==TEXT("W21")?TEXT("Майка"):TEXT("Юбка");},Ink)]];
    }
    Row(Items);
    Row(Label([]{return TEXT("Повторное нажатие снимает вещь");},Muted));
    Row(SNew(SHorizontalBox)
        +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Сохранить"),[this]{Lab->SaveOutfit();})]
        +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Загрузить"),[this]{
            if (!Lab->ReadOutfit()) Lab->Note=TEXT("Комплект недоступен");
        })]);
    Row(Label([]{return TEXT("ДВИЖЕНИЕ");},Mint,11),4);
    Row(SNew(SHorizontalBox)
        +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Наклон · W21"),[this]{
            Lab->StopIdle();
            Lab->Switch(Lab->P.Item.Mid(4,1),TEXT("W21"),Lab->HasOuter(),Lab->HasInner());
        })]
        +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("Присед · W44"),[this]{
            Lab->StopIdle();
            Lab->Switch(Lab->P.Item.Mid(4,1),TEXT("W44"),Lab->HasOuter(),Lab->HasInner());
        })]);
    Row(Label([]{return TEXT("Движение связано с верхней вещью");},Muted));
    Row(Label([this]{return FString::Printf(TEXT("%s    %d / %d"),Lab->P.Item.StartsWith(TEXT("W44"))?TEXT("Присед"):TEXT("Наклон"),
        Lab->P.Frame-36,Lab->P.Current().Count-37);},Ink));
    Row(SNew(SSlider).Value_Lambda([this]{return float(Lab->P.Frame-36)/(Lab->P.Current().Count-37);})
        .OnValueChanged_Lambda([this](float T){Lab->SeekView(36+FMath::RoundToInt(T*(Lab->P.Current().Count-37)));}));
    Row(SNew(SHorizontalBox)
        +SHorizontalBox::Slot().FillWidth(1)[SNew(SButton).HAlign(HAlign_Center)
            .ButtonColorAndOpacity(FLinearColor(.05,.14,.19))
            .OnClicked_Lambda([this]{
            if (Lab->P.Frame==Lab->P.Current().Count-1) Lab->SeekView(36);
            Lab->P.Toggle();
            return FReply::Handled();
        })[Label([this]{return Lab->P.Playing?TEXT("Пауза"):TEXT("Пуск");},Ink)]]
        +SHorizontalBox::Slot().FillWidth(1)[Button(TEXT("В начало"),[this]{Lab->SeekView(36);})]
        +SHorizontalBox::Slot().FillWidth(1)[SNew(SButton).HAlign(HAlign_Center)
            .ButtonColorAndOpacity(FLinearColor(.05,.14,.19))
            .OnClicked_Lambda([this]{Lab->P.Loop=!Lab->P.Loop;return FReply::Handled();})
            [Label([this]{return Lab->P.Loop?TEXT("Цикл вкл"):TEXT("Цикл выкл");},Ink)]]);
    Row(SNew(SBox).Visibility_Lambda([this]{return Lab->HasOuter()?EVisibility::Visible:EVisibility::Collapsed;})
        .ToolTipText(FText::FromString(TEXT("Новый расчёт Chaos с осадкой. Складки могут измениться. Сохранённая версия останется доступна.")))
        [Button(TEXT("Сбросить динамику · новый расчёт"),[this]{Lab->Fit(true);})]);
    Row(Label([this]{
        if (Lab->Pieces.IsEmpty()) return FString(TEXT("Тело без нагрузки одежды"));
        return Lab->HasOuter()?FString(TEXT("ТКАНЬ  ·  посадка и Chaos")):FString(TEXT("ТКАНЬ  ·  облегающий топ"));
    },Mint,11),5);
}
