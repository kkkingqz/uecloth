// Archived ensemble results are independent of the live solve.
TSharedRef<SWidget> ComparisonPanel()
{
    auto Box=SNew(SVerticalBox);
    auto Ready=[this]{return !R->Pending();};
    auto Pick=[this,Ready](const TCHAR* Item,const TCHAR* Label)
    {
        auto B=Button(Label,[this,Item]{R->Choose(TEXT("A"),Item,TEXT("motion"));},
            [this,Item]{return R->BodyKey()==TEXT("A") && R->GarmentKey()==Item;},Ready);
        B->SetToolTipText(FText::FromString(TEXT("Переключить фигуру на A и загрузить эту кофту из серии опытов.")));
        return B;
    };
    Box->AddSlot().AutoHeight()[Row({Pick(TEXT("teagan32"),TEXT("A · Teagan 32")),Pick(TEXT("teagan34"),TEXT("A · Teagan 34"))})];
    Box->AddSlot().AutoHeight().Padding(0,6,0,2)[Text(TEXT("Колебания   /   профиль и толчок"),Accent)];
    auto Preset=[this,Ready](int32 Id,const TCHAR* Label,const TCHAR* Explanation)
    {
        auto B=Button(Label,[this,Id]{R->OscillationPreset(Id);},{},Ready);
        B->SetToolTipText(FText::FromString(FString(Explanation)+TEXT("\nВосстановить базовые параметры опыта и дать толчок вверх.")));
        return B;
    };
    if (R->GarmentKey()!=TEXT("slide"))
    {
        Box->AddSlot().AutoHeight()[Row({Preset(0,TEXT("База 2,5"),TEXT("Амплитуда 2,5. Затухание 0,45. Частота 0,85.")),
            Preset(1,TEXT("Без связи"),TEXT("Сохранить сжатие, отключить подавление колебаний прижимом."))})];
        Box->AddSlot().AutoHeight()[Row({Preset(2,TEXT("Затухание 0,25"),TEXT("Дольше сохранять остаточные колебания.")),
            Preset(3,TEXT("Амплитуда 5"),TEXT("Удвоить масштаб смещения относительно базы опыта."))})];
        Box->AddSlot().AutoHeight()[Row({Preset(4,TEXT("Частота 0,65"),TEXT("Замедлить колебания относительно базы.")),
            Preset(5,TEXT("Частота 1,15"),TEXT("Ускорить колебания относительно базы."))})];
        const FString Lookup=FString::Printf(TEXT("osc_%s_%s_%d"),*R->BodyKey(),*R->GarmentKey(),R->ArchiveOsc);
        const auto* Summary=R->Results.Find(Lookup);
        Box->AddSlot().AutoHeight().Padding(0,4)[Text(Summary?*Summary:
            FString(TEXT("Для этой пары нет замеров.\nПрофили можно пробовать вручную.")),Hint,10)];
    }
    Box->AddSlot().AutoHeight().Padding(0,6,0,2)[Text(TEXT("Тяга спинки   /   Anny A"),Accent)];
    if (R->BodyKey()!=TEXT("A") || R->Data.Mode!=TEXT("motion") ||
        (R->GarmentKey()!=TEXT("teagan32") && R->GarmentKey()!=TEXT("teagan34")))
    {
        Box->AddSlot().AutoHeight()[Text(TEXT("Выберите A · Teagan 32 или 34 выше.\nВ серии 24 сочетания с контролем."),Hint)];
        return Box;
    }
    auto Param=[this](const TCHAR* Label,int32 FRoom::*Member,int32 Value,const TCHAR* Tip)
    {
        auto B=Button(Label,[this,Member,Value]{R->*Member=Value;R->Refresh=true;},
            [this,Member,Value]{return R->*Member==Value;});
        B->SetToolTipText(FText::FromString(Tip));
        return B;
    };
    const TCHAR* K=TEXT("Жёсткость основы и утка. По косой берётся 40% этого значения.\nПрименяется при запуске опыта.");
    const TCHAR* Mu=TEXT("Чем больше трение, тем сильнее ткань цепляется за тело.\nПрименяется при запуске опыта.");
    Box->AddSlot().AutoHeight()[Row({Param(TEXT("K 20"),&FRoom::TrialK,20,K),Param(TEXT("K 100"),&FRoom::TrialK,100,K),
        Param(TEXT("K 1000"),&FRoom::TrialK,1000,K)})];
    Box->AddSlot().AutoHeight()[Row({Param(TEXT("Трение 0,05"),&FRoom::TrialMu,5,Mu),Param(TEXT("Трение 0,80"),&FRoom::TrialMu,80,Mu)})];
    Box->AddSlot().AutoHeight()[Row({Param(TEXT("Жёсткое тело"),&FRoom::TrialResponse,0,TEXT("Без сжатия кожи. Действует при запуске опыта.")),
        Param(TEXT("Мягкое тело"),&FRoom::TrialResponse,2,TEXT("Сжатие и частичный возврат объёма при запуске опыта."))})];
    const FString Key=FString::Printf(TEXT("pull_%s_%d_%d_%d"),*R->GarmentKey(),R->TrialK,R->TrialMu,R->TrialResponse);
    Box->AddSlot().AutoHeight().Padding(0,5)[Text(R->Results.FindRef(Key),Hint,10)];
    Box->AddSlot().AutoHeight()[Row({Button(TEXT("Без тяги"),[this]{R->RunPull(false);},{},Ready),
        Button(TEXT("Тянуть вверх"),[this]{R->RunPull(true);},{},Ready)})];
    Box->AddSlot().AutoHeight().Padding(0,4)[Text(TEXT("Захват движется до 300 мм.\n«Стойка» снимает захват."),Amber,10)];
    return Box;
}
