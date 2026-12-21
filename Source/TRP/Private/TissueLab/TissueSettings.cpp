#include "TissueModel.h"
#if WITH_EDITOR
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"

namespace TRPTissue
{
const TCHAR* const Labels[NZone]={TEXT("Грудь"),TEXT("Живот"),TEXT("Бока"),TEXT("Спина"),TEXT("Ягодицы"),
    TEXT("Бёдра"),TEXT("Плечи"),TEXT("Предплечья"),TEXT("Голени")};
static const TCHAR* const Keys[NZone]={TEXT("chest"),TEXT("abdomen"),TEXT("flank"),TEXT("back"),TEXT("glute"),
    TEXT("thigh"),TEXT("upperarm"),TEXT("forearm"),TEXT("calf")};
const FSpec Spec[count]={
    {TEXT("amplitude"),TEXT("Амплитуда"),TEXT("Умножает колебания. При нуле сохраняется осадка под действием тяжести."),0,6,1},
    {TEXT("frequency_hz"),TEXT("Жёсткость · Гц"),TEXT("Собственная частота. Выше — быстрее возвращается к цели. Проверьте в движении."),1,10,5},
    {TEXT("damping"),TEXT("Затухание"),TEXT("Отношение демпфирования. Малые значения продлевают колебания. Действует при воспроизведении."),.04f,1.5f,.21f},
    {TEXT("inertia"),TEXT("Инерция"),TEXT("Отклик на ускорение зоны. В режиме пружины 1 даёт исходное движение, 0 вычитает отклик на ускорение."),0,4,1},
    {TEXT("gravity"),TEXT("Гравитация"),TEXT("Статическая осадка с учётом текущего наклона тела. Единица соответствует картам Houdini."),0,4,1},
    {TEXT("limit_mm"),TEXT("Предел · мм"),TEXT("Максимальная длина смещения вместе с осадкой. На границе используется средневзвешенный предел."),0,160,100},
    {TEXT("asymmetry"),TEXT("Асимметрия"),TEXT("Положительное значение усиливает левую сторону персонажа, отрицательное — правую. По центру переход плавный."),-1,1,0},
    {TEXT("blend"),TEXT("Граница зон"),TEXT("Степень веса области. Ниже 1 расширяет влияние у края, выше 1 сужает его. Веса нормируются."),.2f,4,1},
    {TEXT("extra"),TEXT("Усиление от таза"),TEXT("Дополнительный отклик на ускорение корня для двух усиленных режимов. Исходные коэффициенты из 347."),0,3,0}
};
void FSettings::Reset(int32 Zone)
{
    constexpr float Strength[NZone]={.8f,.4f,.3f,.2f,.7f,0,0,0,0};
    for (int Z=0;Z<NZone;++Z) if (Zone<0 || Zone==Z)
    {
        for (int I=0;I<count;++I) V[Z][I]=Spec[I].Initial;
        V[Z][extra]=Strength[Z];
    }
}
void FSettings::Preset(int32 Index)
{
    Reset();
    constexpr float Gains[]={0,.05f,1,2.5f};
    for (auto& Row:V)
    {
        Row[amplitude]=Gains[Index];
        if (!Index) Row[gravity]=0;
    }
}

bool FSettings::Save(const FString& Path) const
{
    auto Root=MakeShared<FJsonObject>();
    Root->SetStringField(TEXT("format"),TEXT("TRP-Tissue-1"));
    Root->SetNumberField(TEXT("mode"),Mode);
    Root->SetNumberField(TEXT("shoulder_follow"),ShoulderFollow);
    for (int Z=0;Z<NZone;++Z)
    {
        auto Row=MakeShared<FJsonObject>();
        for (int I=0;I<count;++I) Row->SetNumberField(Spec[I].Key,V[Z][I]);
        Root->SetObjectField(Keys[Z],Row);
    }
    FString Text;
    return FJsonSerializer::Serialize(Root,TJsonWriterFactory<>::Create(&Text)) &&
        FFileHelper::SaveStringToFile(Text,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

bool FSettings::Load(const FString& Path)
{
    TSharedPtr<FJsonObject> Root;
    FSettings Temp;
    FString Text,Format;
    double Method=0;
    if (!FFileHelper::LoadFileToString(Text,*Path) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Root) ||
        !Root.IsValid() || !Root->TryGetStringField(TEXT("format"),Format) || Format!=TEXT("TRP-Tissue-1") ||
        !Root->TryGetNumberField(TEXT("mode"),Method) || !(Method==0 || Method==1 || Method==2)) return false;
    // Profiles saved before the shoulder control reproduce the unmodified clips.
    double Gain=0;
    if (Root->HasField(TEXT("shoulder_follow")) &&
        (!Root->TryGetNumberField(TEXT("shoulder_follow"),Gain) || !(Gain>=0 && Gain<=1))) return false;
    Temp.ShoulderFollow=float(Gain);
    Temp.Mode=int32(Method);
    for (int Z=0;Z<NZone;++Z)
    {
        const TSharedPtr<FJsonObject>* Row=nullptr;
        if (!Root->TryGetObjectField(Keys[Z],Row) || !Row || !Row->IsValid()) return false;
        for (int I=0;I<count;++I)
        {
            double X=0;
            if (!(*Row)->TryGetNumberField(Spec[I].Key,X) || !FMath::IsFinite(X) ||
                !(float(X)>=Spec[I].Min && float(X)<=Spec[I].Max)) return false;
            Temp.V[Z][I]=float(X);
        }
    }
    *this=Temp;
    return true;
}
}
#endif
