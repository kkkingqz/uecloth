// Inside SControls. All controls below select verified inputs or change the active calculation.
TSharedRef<SWidget> Studies()
{
    auto Box=SNew(SVerticalBox);
    auto Line=SNew(SHorizontalBox);
    for (int32 I=0;I<R->Labs.Num();++I)
    {
        if (I%2==0)
        {
            Line=SNew(SHorizontalBox);
            Box->AddSlot().AutoHeight()[Line];
        }
        const auto& Lab=R->Labs[I];
        Line->AddSlot().FillWidth(1).Padding(2)[Button(Lab.Title,
            [this,Lab]{if (!R->Switch(Lab.Key)) R->Message=TEXT("Проверьте файлы раздела");},
            [this,Lab]{return R->Data.Mode==Lab.Key;},[this]{return !R->Pending();})];
    }
    return Box;
}

TSharedRef<SWidget> MapDetails()
{
    const TCHAR* Titles[]={TEXT("Тканая  2 / 2"),TEXT("Хлопок  15 / 10"),TEXT("Стрейч  30 / 20"),TEXT("Спорт  60 / 40")};
    auto Box=SNew(SVerticalBox);
    Box->AddSlot().AutoHeight().Padding(0,10)[Text(TEXT("Пределы по утку и основе, %"),Accent,11)];
    for (int32 I=0;I<4;++I)
    {
        Box->AddSlot().AutoHeight().Padding(0,2)[Button(Titles[I],[this,I]{
            auto O=R->Options; O.Material=I; R->Configure(O);
        },[this,I]{return R->Options.Material==I;})];
    }
    Box->AddSlot().AutoHeight().Padding(0,12)[Text(TEXT("Карта стартов   /   320 проверок"),Ink,12)];
    Box->AddSlot().AutoHeight()[Text(TEXT("Здесь показан поиск размещения.\nДо отпускания ткани.\n\nЕсли старт не найден, видна\nтолько фигура. Это не доказывает,\nчто размер заведомо мал."),Hint)];
    return Box;
}

TSharedRef<SWidget> OptionsPanel()
{
    auto Box=SNew(SVerticalBox);
    auto CanChange=[this]{return !R->Pending();};
    if (R->Data.Static())
    {
        auto Line=SNew(SHorizontalBox);
        const TCHAR* Titles[]={TEXT("T1 · сжатие"),TEXT("T2 · рядом"),TEXT("По зоне")};
        for (int32 J=1;J<=(R->Data.Mode==TEXT("volume")?3:1);++J)
        {
            Line->AddSlot().FillWidth(1).Padding(2)[Button(Titles[J-1],
                [this,J]{auto O=R->Options;O.Response=J;R->Configure(O);},
                [this,J]{return R->Options.Response==J;},CanChange)];
        }
        Box->AddSlot().AutoHeight().Padding(0,4)[Line];
        Box->AddSlot().AutoHeight()[Button(TEXT("Глубокая карта тела"),[this]{
            auto O=R->Options; O.Deep=!O.Deep; R->Configure(O);
        },[this]{return R->Options.Deep;},CanChange)];
        if (R->Sim->Kind==TEXT("band"))
            Box->AddSlot().AutoHeight().Padding(0,5)[Text(TEXT("Заданный прижим на плече и талии.\nПосле 330-го шага нагрузка снята."),Hint)];
    }
    else if (R->Data.Upper())
    {
        if (R->Sim->Cloth.Num())
        {
            if (R->Current().File==TEXT("combo_teagan32_L"))
                Box->AddSlot().AutoHeight().Padding(0,3)[Button(TEXT("Контроль · прямой локоть"),[this]{
                    auto O=R->Options; O.Straight=!O.Straight; R->Configure(O);
                },[this]{return R->Options.Straight;},CanChange)];
            Box->AddSlot().AutoHeight()[Button(TEXT("Связь прижима с движением"),[this]{
                auto O=R->Options; O.Coupled=!O.Coupled; R->Configure(O);
            },[this]{return R->Options.Coupled;},CanChange)];
            Box->AddSlot().AutoHeight().Padding(0,4)[Row({
                Button(TEXT("Из кэша"),[this]{auto O=R->Options;O.Fresh=false;R->Configure(O);},
                    [this]{return !R->Options.Fresh;},CanChange),
                Button(TEXT("С начала"),[this]{auto O=R->Options;O.Fresh=true;R->Configure(O);},
                    [this]{return R->Options.Fresh;},CanChange)
            })];
        }
        else if (R->Sim->Kind==TEXT("slide"))
            Box->AddSlot().AutoHeight()[Text(TEXT("Заданный прижим. Для смещения\nвыберите «Сдвиг и стоп»."),Hint)];
        else
        {
            const TCHAR* Modes[]={TEXT("Полное движение"),TEXT("Только гравитация"),TEXT("Только инерция")};
            for (int32 I=0;I<3;++I)
                Box->AddSlot().AutoHeight().Padding(0,2)[Button(Modes[I],[this,I]{
                    auto O=R->Options; O.Kinematics=I; R->Configure(O);
                },[this,I]{return R->Options.Kinematics==I;},CanChange)];
            Box->AddSlot().AutoHeight()[Text(TEXT("Свободное движение мягких тканей.\nНулевая величина отклика даёт\nконтроль по скелету."),Hint)];
        }
    }
    return Box;
}

TSharedRef<SWidget> Views()
{
    auto Full=Button(TEXT("В полный рост"),[this]{R->Camera(false);});
    auto Hide=Button(TEXT("Скрыть ткань"),[this]{R->HideCloth=!R->HideCloth; R->ShowCloth();},
        [this]{return R->HideCloth;},[this]{return R->Sim->Cloth.Num()>0;});
    if (R->Data.Mode==TEXT("catalog"))
        return Row({Full,Button(TEXT("Пояс и низ"),[this]{R->Camera(true);}),Hide});
    return Row({Full,Button(TEXT("Торс"),[this]{R->Aim(0);}),Button(TEXT("Локоть"),[this]{R->Aim(1);}),
        Button(TEXT("Талия"),[this]{R->Aim(2);}),Hide});
}

FString Measurement() const
{
    auto& S=*R->Sim;
    if (R->Data.Grid())
        return FString::Printf(TEXT("%s   /   Пик %.1f%% лимита   /   Пересечений %d   /   Контуров %d из 4"),
            S.Placed?TEXT("Старт найден"):TEXT("Нет старта"),S.Ratio*100,S.Hits,S.Rings);
    FString Mode=S.Substeps?FString::Printf(TEXT("Chaos  %d × 4"),S.Substeps):TEXT("Тело");
    return FString::Printf(TEXT("%s   /   CPU %.1f мс   /   Внутрь %.2f мм   ·   Наружу %.2f мм   ·   Сдвиг %.2f мм"),
        *Mode,S.StepMs,S.DepthMm,S.RiseMm,S.TravelMm);
}
