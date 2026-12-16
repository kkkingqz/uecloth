#include "Room.h"

namespace TRPRoom
{
static int32 ByKey(const TArray<FChoice>& Items,const FString& Key)
{
    return Items.IndexOfByPredicate([&](const FChoice& C){return C.Key==Key;});
}

const FCatalog* FRoom::Source(const FString& Mode) const
{
    return Library.FindByPredicate([&](const FCatalog& C){return C.Mode==Mode;});
}

int32 FRoom::Lookup(const FString& Mode,const FString& Body,const FString& Garment) const
{
    const auto* C=Source(Mode);
    return C?C->Find(ByKey(C->Bodies,Body),ByKey(C->Garments,Garment)):INDEX_NONE;
}

bool FRoom::IndexResources()
{
    // Catalogs remain the provenance of each fixture. Selection is by stable resource keys.
    const FChoice Bare{TEXT("bare"),TEXT("Без одежды"),{}};
    Wardrobe.Add(Bare);
    for (const auto& Lab:Labs)
    {
        FCatalog C;
        if (!C.Load(Data.Root,Lab.Key)) return false;
        for (const auto& Body:C.Bodies)
        {
            int32 I=ByKey(Figures,Body.Key);
            if (I<0) Figures.Add(Body);
            else if (Figures[I].Sizes.Len()<Body.Sizes.Len()) Figures[I]=Body;
        }
        for (const auto& G:C.Garments)
            if (G.Key!=TEXT("slide") && G.Key!=TEXT("band") && ByKey(Wardrobe,G.Key)<0)
                Wardrobe.Add(G);
        if (C.Mode==TEXT("catalog") && ByKey(C.Garments,Bare.Key)<0)
        {
            // Use only the body and motion input, without instantiating a cloth solver.
            const int32 Id=C.Garments.Add(Bare);
            for (int32 B=0;B<C.Bodies.Num();++B)
            {
                const auto* P=C.Pairs.FindByPredicate([B](const FPair& Item){return Item.Body==B;});
                if (P) C.Pairs.Add({B,Id,P->File});
            }
        }
        Library.Add(MoveTemp(C));
    }
    Figures.Sort([](const FChoice& A,const FChoice& B){return A.Key<B.Key;});
    if (const auto* Map=Source(TEXT("map")))
    {
        FCatalog Pose;
        Pose.Mode=TEXT("pose");
        Pose.Root=Data.Root;
        Pose.Bodies=Map->Bodies;
        Pose.Garments.Add(Bare);
        for (auto& P:Map->Pairs)
            if (Pose.Find(P.Body,0)<0) Pose.Pairs.Add({P.Body,0,P.File});
        Library.Add(MoveTemp(Pose));
    }
    // A verified opening and a matching neutral rig can be used without a saved checkpoint.
    FCatalog Live;
    Live.Mode=TEXT("drape");
    Live.Root=Data.Root;
    Live.Bodies=Figures;
    Live.Garments=Wardrobe;
    for (int32 I=0;I<Figures.Num();++I)
    {
        const auto& Body=Figures[I].Key;
        if (Lookup(TEXT("motion"),Body,Bare.Key)<0 && Lookup(TEXT("catalog"),Body,Bare.Key)<0) continue;
        for (int32 J=1;J<Wardrobe.Num();++J)
        {
            const auto& G=Wardrobe[J].Key;
            if (Lookup(TEXT("motion"),Body,G)>=0 || Lookup(TEXT("combo"),Body,G)>=0) continue;
            for (const TCHAR* M:{TEXT("search"),TEXT("bounded")})
            {
                const int32 P=Lookup(M,Body,G);
                if (P<0) continue;
                Live.Pairs.Add({I,J,Source(M)->Pairs[P].File});
                break;
            }
        }
    }
    if (Live.Pairs.Num()) Library.Add(MoveTemp(Live));
    return true;
}

FString FRoom::Resolve(const FString& Body,const FString& Garment,const FString& Mode) const
{
    auto Has=[&](const FString& M){return Lookup(M,Body,Garment)>=0;};
    if (Mode==TEXT("animated"))
    {
        for (const TCHAR* M:{TEXT("motion"),TEXT("combo"),TEXT("catalog"),TEXT("drape")})
            if (Has(M)) return M;
        return {};
    }
    if (!Mode.IsEmpty()) return Has(Mode)?Mode:FString();
    // Keep a deliberate choice of placement method. Never substitute another garment or body.
    if (!PreferredMethod.IsEmpty() && Has(PreferredMethod)) return PreferredMethod;
    const FString Animated=Resolve(Body,Garment,TEXT("animated"));
    if (!Animated.IsEmpty()) return Animated;
    for (const TCHAR* M:{TEXT("search"),TEXT("bounded"),
                         TEXT("volume"),TEXT("map"),TEXT("pose")})
        if (Has(M)) return M;
    return {};
}

bool FRoom::Choose(FString Body,FString Garment,FString Mode)
{
    if (Pending()) return false;
    const FString Next=Resolve(Body,Garment,Mode);
    const auto* Catalog=Source(Next);
    if (!Catalog)
    {
        Message=TEXT("Нет данных для этой пары. Снимите вещь или смените фигуру");
        return false;
    }
    const FString PriorTrack=Track();
    const bool ChangedGarment=Garment!=GarmentKey();
    const auto Prior=Options;
    const int32 Playing=!Paused && !Ended && !Failed && Data.Animated()?Clip:INDEX_NONE;
    const bool WasAnimated=Data.Animated();
    auto Old=MoveTemp(Data);
    Data=*Catalog;
    Options.Track.Reset();
    if (Data.Animated() && WasAnimated && Garment!=TEXT("slide"))
    {
        const auto* Anim=Source(PriorTrack);
        if (Anim && Lookup(PriorTrack,Body,TEXT("bare"))>=0)
        {
            Data.Clips=Anim->Clips;
            Options.Track=PriorTrack;
        }
    }
    if (Data.FreshOnly() && Options.Track.IsEmpty())
    {
        Options.Track=Lookup(TEXT("motion"),Body,TEXT("bare"))>=0?TEXT("motion"):TEXT("catalog");
        Data.Clips=Source(Options.Track)->Clips;
    }
    if (Options.Response==3 && Data.Mode!=TEXT("volume")) Options.Response=2;
    if (!Load(Lookup(Next,Body,Garment),Active))
    {
        Data=MoveTemp(Old);
        Options=Prior;
        return false;
    }
    if (!Mode.IsEmpty()) PreferredMethod=Data.Animated()?FString():Mode;
    if (HideCloth && ChangedGarment) { HideCloth=false; ShowCloth(); }
    if (Mode.IsEmpty() && WasAnimated && !Data.Animated()) Message=TEXT("Для этой пары открыта статическая проверка");
    if (Playing>=0 && Data.Animated() && Track()!=PriorTrack) Message=TEXT("У фигуры нет этого движения. Возврат в стойку");
    if (Data.Animated() && Track()==PriorTrack && Playing>=0) Play(Playing);
    Refresh=true;
    return true;
}

TArray<FMove> FRoom::Moves() const
{
    TArray<FMove> Result;
    if (Data.Still()) return Result;
    for (const auto& C:Library)
    {
        if (Data.Static() || GarmentKey()==TEXT("slide"))
        {
            if (C.Mode!=Data.Mode) continue;
        }
        else if (!C.Animated() || Lookup(C.Mode,BodyKey(),TEXT("bare"))<0) continue;
        for (int32 I=0;I<C.Clips.Num();++I)
        {
            const auto& Item=C.Clips[I];
            FString Title=Item.Title;
            if (Item.Key==TEXT("all")) Title=C.Mode==TEXT("combo")?TEXT("Серия + рука"):TEXT("Вся серия");
            if (!Result.ContainsByPredicate([&](auto& M){return M.Title==Title;}))
                Result.Add({C.Mode,I,Title});
        }
    }
    return Result;
}

void FRoom::PlayFrom(const FMove& Move)
{
    if (Pending()) return;
    if (Move.Track!=Track())
    {
        const auto* Rig=Source(Move.Track);
        if (!Rig || !Rig->Animated() || !Data.Animated() || Lookup(Move.Track,BodyKey(),TEXT("bare"))<0) return;
        const auto Prior=Options;
        Options.Track=Move.Track;
        if (!Load(Pair,Active)) { Options=Prior; return; }
        Data.Clips=Rig->Clips;
        Refresh=true;
    }
    Play(Move.Index);
}
}
