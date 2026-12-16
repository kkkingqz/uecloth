#include "Room.h"
#include "Misc/FileHelper.h"

namespace TRPRoom
{
int32 FCatalog::Find(int32 Body,int32 Garment) const
{
    return Pairs.IndexOfByPredicate([=](const FPair& P){return P.Body==Body && P.Garment==Garment;});
}

static bool ValidName(const FString& S)
{
    for (TCHAR C:S) if (!FChar::IsAlnum(C) && C!='_') return false;
    return !S.IsEmpty();
}

bool FCatalog::Load(const FString& Path,const FString& Lab)
{
    Root=Path;
    Mode=Lab;
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines,*(Root/(Lab+TEXT(".txt")))) ||
        !Lines.Num() || Lines[0]!=TEXT("TRP_ROOM_1")) return false;
    auto Index=[](const auto& List,const FString& K)
    {
        return List.IndexOfByPredicate([&](const auto& Item){return Item.Key==K;});
    };
    for (int32 I=1;I<Lines.Num();++I)
    {
        TArray<FString> T;
        Lines[I].ParseIntoArray(T,TEXT("|"),false);
        if (T.Num()<3 || !ValidName(T[1]) || T[2].IsEmpty()) return false;
        if (T[0]==TEXT("clip") && T.Num()==5)
        {
            int32 A,B;
            if (!LexTryParseString(A,*T[3]) || !LexTryParseString(B,*T[4]) ||
                A<(Static()?0:2) || A>=B || B>1260 || Index(Clips,T[1])!=-1) return false;
            Clips.Add({T[1],T[2],A,B});
        }
        else if (T[0]==TEXT("body") && T.Num()==4 && Index(Bodies,T[1])==-1)
            Bodies.Add({T[1],T[2],T[3]});
        else if (T[0]==TEXT("garment") && T.Num()==3 && Index(Garments,T[1])==-1)
            Garments.Add({T[1],T[2],{}});
        else if (T[0]==TEXT("pair") && T.Num()==4 && ValidName(T[3]))
        {
            const int32 B=Index(Bodies,T[1]), G=Index(Garments,T[2]);
            if (B<0 || G<0 || Find(B,G)!=INDEX_NONE) return false;
            Pairs.Add({B,G,T[3]});
        }
        else return false;
    }
    return Pairs.Num() && (Grid() || Clips.Num());
}

// Values are displayed and serialized in the units on the label.
const FField Fields[FieldCount]={
    {TEXT("warp"),TEXT("Основа"),100,5,4000,true},
    {TEXT("weft"),TEXT("Уток"),100,5,4000,true},
    {TEXT("bias"),TEXT("По косой"),40,1,1600,true},
    {TEXT("bend"),TEXT("Изгиб"),.25,0,1},
    {TEXT("density_g_m2"),TEXT("Масса, г/м²"),170,40,650},
    {TEXT("damping"),TEXT("Затухание"),.1,0,.95},
    {TEXT("spring_damping"),TEXT("Демпфер пружин"),.1,0,1},
    {TEXT("friction"),TEXT("Трение"),.3,0,1},
    {TEXT("thickness_mm"),TEXT("Слой контакта, мм"),2,.3,6},
    {TEXT("pressure"),TEXT("Отклик на натяжение"),.86,0,2.5},
    {TEXT("depth_scale"),TEXT("Глубина · ×"),1,.1,2.5},
    {TEXT("volume"),TEXT("Возврат объёма"),.55,0,1},
    {TEXT("attack"),TEXT("Скорость сжатия"),.32,.02,1},
    {TEXT("recovery"),TEXT("Восстановление"),.16,.01,1},
    {TEXT("gain"),TEXT("Амплитуда · ×"),1,0,5},
    {TEXT("frequency"),TEXT("Частота · ×"),.85,.35,1.8},
    {TEXT("drag"),TEXT("Затухание · ×"),.45,.08,1.75},
    {TEXT("travel"),TEXT("Предел сдвига · ×"),2.3,.1,4},
    {TEXT("inertia"),TEXT("От ускорения · ×"),5.5,0,30},
    {TEXT("chest"),TEXT("Грудь · ×"),1,0,3},
    {TEXT("abdomen"),TEXT("Живот · ×"),1,0,3},
    {TEXT("arm"),TEXT("Плечи · ×"),1,0,3},
    {TEXT("thigh"),TEXT("Бёдра · ×"),1,0,3}
};

float FField::ToSlider(float Value) const
{
    return Log ? FMath::Loge(Value/Min)/FMath::Loge(Max/Min) : (Value-Min)/(Max-Min);
}
float FField::FromSlider(float Alpha) const
{
    return Log ? Min*FMath::Pow(Max/Min,Alpha) : FMath::Lerp(Min,Max,Alpha);
}
FParameters::FParameters()
{
    for (int32 I=0;I<FieldCount;++I) V[I]=Fields[I].Default;
}
bool FParameters::SameCloth(const FParameters& Other) const
{
    for (int32 I=0;I<Pressure;++I) if (V[I]!=Other.V[I]) return false;
    return true;
}
bool FParameters::Write(const FString& Path,const FString& Context) const
{
    FString S=TEXT("TRP_PRESET_2\n")+Context+TEXT("\n");
    for (int32 I=0;I<FieldCount;++I) S+=FString::Printf(TEXT("%s=%.9g\n"),Fields[I].Key,V[I]);
    return FFileHelper::SaveStringToFile(S,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
bool FParameters::Read(const FString& Path)
{
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines,*Path) || Lines.Num()<2) return false;
    const bool Old=Lines[0]==TEXT("TRP_PRESET_1");
    if (!Old && Lines[0]!=TEXT("TRP_PRESET_2")) return false;
    const int32 Num=Old?int32(InertiaScale):int32(FieldCount);
    if (Lines.Num()!=Num+2) return false;
    FParameters Next;
    if (Old) Next.V[InertiaScale]=1;
    for (int32 I=0;I<Num;++I)
    {
        FString K,S;
        float& X=Next.V[I];
        if (!Lines[I+2].Split(TEXT("="),&K,&S) || K!=Fields[I].Key || !S.IsNumeric() ||
            !LexTryParseString(X,*S) || !FMath::IsFinite(X) || X<Fields[I].Min || X>Fields[I].Max) return false;
    }
    *this=Next;
    return true;
}
}
