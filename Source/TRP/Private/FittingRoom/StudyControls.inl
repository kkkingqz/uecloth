// UI selects independent resources. Fixture names never appear as research stages.
TSharedRef<SWidget> WardrobePanel()
{
    auto Box=SNew(SVerticalBox);
    auto Line=SNew(SHorizontalBox);
    auto Ready=[this]{return !R->Pending();};
    for (int32 I=0;I<R->Wardrobe.Num();++I)
    {
        auto G=R->Wardrobe[I];
        if (I==0)
        {
            Box->AddSlot().AutoHeight().Padding(2)[Button(G.Title,
                [this,G]{R->Choose(R->BodyKey(),G.Key);},[this]{return R->GarmentKey()==TEXT("bare");},Ready)];
            continue;
        }
        if (I%2==1)
        {
            Line=SNew(SHorizontalBox);
            Box->AddSlot().AutoHeight()[Line];
        }
        if (G.Key==TEXT("narrow70")) G.Title=TEXT("Юбка узкая 70");
        if (G.Key==TEXT("flare70")) G.Title=TEXT("Юбка клёш 70");
        Line->AddSlot().FillWidth(1).Padding(2)[Button(G.Title,
            [this,G]{R->Choose(R->BodyKey(),G.Key);},[this,G]{return R->GarmentKey()==G.Key;},
            [this,G]{return !R->Pending() && !R->Resolve(R->BodyKey(),G.Key).IsEmpty();})];
    }
    Box->AddSlot().AutoHeight().Padding(0,7,0,3)[Text(TEXT("Посадка и нагрузка"),Accent,11)];
    auto Method=[this](FString Mode,FString Title)
    {
        return Button(Title,[this,Mode]{R->Choose(R->BodyKey(),R->GarmentKey(),Mode);},
            [this,Mode]{return R->Data.Mode==Mode;},
            [this,Mode]{return !R->Pending() && R->Lookup(Mode,R->BodyKey(),R->GarmentKey())>=0;});
    };
    const auto Key=R->GarmentKey();
    if (Key==TEXT("bare") || Key==TEXT("band") || Key==TEXT("slide"))
    {
        auto Load=[this](FString Kind,FString Title)
        {
            return Button(Title,[this,Kind]{R->Choose(R->BodyKey(),Kind);},
                [this,Kind]{return R->GarmentKey()==Kind;},
                [this,Kind]{return !R->Pending() && !R->Resolve(R->BodyKey(),Kind).IsEmpty();});
        };
        Box->AddSlot().AutoHeight()[Row({Load(TEXT("bare"),TEXT("Нет")),Load(TEXT("band"),TEXT("Полосы")),
            Load(TEXT("slide"),TEXT("Сдвиг"))})];
        if (Key==TEXT("band")) Box->AddSlot().AutoHeight()[Text(TEXT("Прижим на плече и талии.\nСнятие после шага 330."),Hint)];
        if (Key==TEXT("slide")) Box->AddSlot().AutoHeight()[Text(TEXT("Включите «Сдвиг и стоп»."),Hint)];
    }
    else if (R->Data.Mode==TEXT("catalog"))
    {
        const bool Shoulders=Key==TEXT("tank") || Key==TEXT("crop") || Key==TEXT("tee");
        const TCHAR* Support=Key==TEXT("summer")?TEXT("Опора на плечах и поясе"):
            Shoulders?TEXT("Опора на плечах"):TEXT("Опора по верхнему краю");
        Box->AddSlot().AutoHeight()[Text(Support,Hint)];
    }
    else
    {
        const bool CanAnimate=!R->Resolve(R->BodyKey(),Key,TEXT("animated")).IsEmpty();
        Box->AddSlot().AutoHeight()[Button(TEXT("В движении"),
            [this]{R->Choose(R->BodyKey(),R->GarmentKey(),TEXT("animated"));},
            [this]{return R->Data.Animated();},
            [this,CanAnimate]{return !R->Pending() && CanAnimate;})];
        Box->AddSlot().AutoHeight()[Row({Method(TEXT("search"),TEXT("Поиск")),Method(TEXT("bounded"),TEXT("Раскрытие"))})];
        Box->AddSlot().AutoHeight()[Row({Method(TEXT("volume"),TEXT("Прижим и снятие")),Method(TEXT("map"),TEXT("Карта размеров"))})];
    }
    if (R->Data.FreshOnly())
        Box->AddSlot().AutoHeight().Padding(0,4)[Text(TEXT("Без кэша   ·   300 шагов усадки"),Hint)];
    else if (R->Data.Upper() && R->Sim->Cloth.Num())
    {
        Box->AddSlot().AutoHeight().Padding(0,4)[Row({
            Button(TEXT("Из кэша"),[this]{auto O=R->Options;O.Fresh=false;R->Configure(O);},
                [this]{return !R->Options.Fresh;},Ready),
            Button(TEXT("С начала"),[this]{auto O=R->Options;O.Fresh=true;R->Configure(O);},
                [this]{return R->Options.Fresh;},Ready)
        })];
    }
    return Box;
}

TSharedRef<SWidget> TissuePanel()
{
    auto Box=SNew(SVerticalBox);
    auto Ready=[this]{return !R->Pending();};
    if (R->Data.Animated())
    {
        Box->AddSlot().AutoHeight().Padding(0,7,0,3)[Text(TEXT("Кинематика мягких тканей"),Accent,11)];
        auto Move=[this,Ready](int32 Kind,FString Title)
        {
            auto B=Button(Title,[this,Kind]{auto O=R->Options; O.Kinematics=Kind; R->Configure(O);},
                [this,Kind]{return R->Options.Kinematics==Kind;},Ready);
            if (Title==TEXT("Выкл.")) B->SetToolTipText(FText::FromString(TEXT("Отключить колебания мягких тканей. Скелет продолжит двигаться.")));
            return B;
        };
        Box->AddSlot().AutoHeight()[Row({Move(3,TEXT("Выкл.")),Move(0,TEXT("Полная"))})];
        Box->AddSlot().AutoHeight()[Row({Move(1,TEXT("Гравитация")),Move(2,TEXT("Инерция"))})];
        if (R->Options.Kinematics!=3)
        {
            auto Level=[this](int32 I,const TCHAR* Label)
            {
                auto B=Button(Label,[this,I]{R->Strength(I);},[this,I]{return R->Active.V[Gain]==FRoom::Levels[I];});
                B->SetToolTipText(FText::FromString(FString::Printf(TEXT("Изменить только амплитуду на %.3g."),FRoom::Levels[I])));
                return B;
            };
            Box->AddSlot().AutoHeight().Padding(0,6,0,1)[Text(TEXT("Амплитуда   /   сравнение"),Accent,10)];
            Box->AddSlot().AutoHeight()[Row({Level(0,TEXT("Едва")),Level(1,TEXT("Обычно")),
                Level(2,TEXT("Сильно")),Level(3,TEXT("Макс."))})];
            Box->AddSlot().AutoHeight()[Field(Gain)];
            Box->AddSlot().AutoHeight()[Field(Drag)];
            auto Kickable=[this]{return !R->Sim->Options.PullBack && !R->Failed && !R->Ended && !R->Warmup;};
            Box->AddSlot().AutoHeight()[Row({
                Button(TEXT("Толчок вверх"),[this]{R->Kick(false);},{},Kickable),
                Button(TEXT("Вбок"),[this]{R->Kick(true);},{},Kickable)})];
        }
        if (R->Current().File.EndsWith(TEXT("_teagan32_L")))
            Box->AddSlot().AutoHeight()[Button(TEXT("Прямой локоть"),[this]{
                auto O=R->Options; O.Straight=!O.Straight;
                if (O.Straight) O.Track=TEXT("combo");
                R->Configure(O);
            },[this]{return R->Options.Straight;},Ready)];
    }
    if (R->GarmentKey()!=TEXT("bare"))
    {
        Box->AddSlot().AutoHeight().Padding(0,7,0,3)[Text(TEXT("Сдавливание тела"),Accent,11)];
        auto Response=[this,Ready](int32 Kind,FString Title)
        {
            auto B=Button(Title,[this,Kind]{auto O=R->Options; O.Response=Kind; R->Configure(O);},
                [this,Kind]{return R->Options.Response==Kind;},Ready);
            if (Title==TEXT("Выкл.")) B->SetToolTipText(FText::FromString(TEXT("Отключить сжатие кожи. Одежда продолжит сталкиваться с телом.")));
            return B;
        };
        Box->AddSlot().AutoHeight()[Row({Response(0,TEXT("Выкл.")),Response(1,TEXT("Сжатие")),Response(2,TEXT("+ объём"))})];
        if (R->Data.Mode==TEXT("volume"))
            Box->AddSlot().AutoHeight()[Response(3,TEXT("Возврат объёма по зонам"))];
        if (R->Data.Static() && R->Options.Response)
            Box->AddSlot().AutoHeight().Padding(0,3)[Button(TEXT("Глубокая карта тела"),[this]{
                auto O=R->Options; O.Deep=!O.Deep; R->Configure(O);
            },[this]{return R->Options.Deep;},Ready)];
        if (R->Data.Animated() && R->Options.Response && R->Options.Kinematics!=3)
            Box->AddSlot().AutoHeight().Padding(0,3)[Button(TEXT("Связь прижима с движением"),[this]{
                auto O=R->Options; O.Coupled=!O.Coupled; R->Configure(O);
            },[this]{return R->Options.Coupled;},Ready)];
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

TSharedRef<SWidget> Views()
{
    auto Full=Button(TEXT("В полный рост"),[this]{R->Camera(false);});
    auto Hide=Button(TEXT("Скрыть ткань"),[this]{R->HideCloth=!R->HideCloth; R->ShowCloth();},
        [this]{return R->HideCloth;},[this]{return R->Sim->Cloth.Num()>0;});
    return Row({Full,Button(TEXT("Торс"),[this]{R->Aim(0);}),Button(TEXT("Локоть"),[this]{R->Aim(1);}),
        Button(TEXT("Талия"),[this]{R->Aim(2);}),Button(TEXT("Пояс и низ"),[this]{R->Camera(true);}),Hide});
}

FString Measurement() const
{
    auto& S=*R->Sim;
    if (S.Options.PullBack) return FString::Printf(TEXT("Сейчас   /   Захват %.1f мм   ·   Задний край %+.1f мм от стойки"),S.GripMm,S.RearMm);
    if (R->Data.Mode==TEXT("pose")) return TEXT("Стойка   /   Нет записи движения для этой фигуры");
    if (R->Data.Grid())
        return FString::Printf(TEXT("%s   /   Пик %.1f%% лимита   /   Пересечений %d   /   Контуров %d из 4"),
            S.Placed?TEXT("Старт найден"):TEXT("Нет старта"),S.Ratio*100,S.Hits,S.Rings);
    FString Mode=S.Substeps?FString::Printf(TEXT("Chaos  %d × 4"),S.Substeps):TEXT("Тело");
    return FString::Printf(TEXT("%s   /   CPU %.1f мс   /   Внутрь %.2f мм   ·   Наружу %.2f мм   ·   Сдвиг %.2f мм"),
        *Mode,S.StepMs,S.DepthMm,S.RiseMm,S.TravelMm);
}
