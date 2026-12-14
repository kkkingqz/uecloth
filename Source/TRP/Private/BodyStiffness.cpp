#include "BodyStiffness.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
static bool ValidLevel(const FString& Text)
{
    const int32 Value=FCString::Atoi(*Text);
    return Value>=FBodyStiffness::Minimum && Value<=FBodyStiffness::Maximum && Text==FString::FromInt(Value);
}

bool FBodyStiffness::Load(const FString& Dir)
{
    TArray<FString> Lines;
    TArray<uint8> Data;
    if (!FFileHelper::LoadFileToStringArray(Lines,*(Dir/TEXT("regions.txt"))) ||
        !FFileHelper::LoadFileToArray(Data,*(Dir/TEXT("regions.bin"))) || Data.Num()<8) return false;
    FMemoryReader Input(Data);
    int32 N,K;
    Input << N << K;
    if (K!=Lines.Num() || K<1 || K>64 || N<1 || N>13718 || Data.Num()!=8+4*N*K) return false;
    for (auto& Line:Lines)
    {
        FString Key,Rest,Level,Title;
        if (!Line.Split(TEXT(" "),&Key,&Rest) || !Rest.Split(TEXT(" "),&Level,&Title) ||
            Key.IsEmpty() || Title.IsEmpty() || Keys.Contains(Key) || !ValidLevel(Level)) return false;
        Keys.Add(Key);
        Titles.Add(Title);
        Defaults.Add(FCString::Atoi(*Level));
    }
    Levels=Defaults;
    Weights.SetNumUninitialized(N*K);
    Input.Serialize(Weights.GetData(),4*N*K);
    for (int32 I=0; I<N; ++I)
    {
        float Sum=0;
        for (int32 J=0; J<K; ++J)
        {
            const float W=Weights[I*K+J];
            if (!(W>=0 && W<=1)) return false;
            Sum+=W;
        }
        if (!FMath::IsNearlyEqual(Sum,1.f,.00001f)) return false;
    }
    return !Input.IsError();
}

bool FBodyStiffness::Read(const FString& Path)
{
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines,*Path) || Lines.Num()!=Keys.Num()) return false;
    TArray<int32> Values;
    Values.Init(0,Keys.Num());
    for (auto& Line:Lines)
    {
        FString Key,Text;
        if (!Line.Split(TEXT("="),&Key,&Text) || !ValidLevel(Text)) return false;
        const int32 I=Keys.IndexOfByKey(Key);
        if (I<0 || Values[I]) return false;
        Values[I]=FCString::Atoi(*Text);
    }
    Levels=MoveTemp(Values);
    return true;
}

bool FBodyStiffness::Save(const FString& Path) const
{
    FString Text;
    for (int32 I=0; I<Keys.Num(); ++I) Text.Appendf(TEXT("%s=%d\n"),*Keys[I],Levels[I]);
    return FFileHelper::SaveStringToFile(Text,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

TArray<uint8> FBodyStiffness::Bake() const
{
    TArray<uint8> Result;
    const int32 K=Levels.Num();
    for (int32 I=0; I<Weights.Num(); I+=K)
    {
        double Value=0;
        for (int32 J=0; J<K; ++J) Value+=Weights[I+J]*double(Levels[J]);
        Result.Add(FMath::RoundToInt(Value));
    }
    return Result;
}

void FBodyTuning::Edit(int32 Level)
{
    Map.Levels[Zone]=FMath::Clamp(Level,FBodyStiffness::Minimum,FBodyStiffness::Maximum);
    Baseline=false;
    Status.Reset();
    Dirty=true;
    Delay=.25;
}

void FBodyTuning::Preset(bool Flat)
{
    Baseline=Flat;
    Status.Reset();
    Dirty=true;
    Delay=0;
}

void FBodyTuning::Store(bool Write)
{
    const FString File=Dir/TEXT("stiffness.txt");
    if (Write)
    {
        if (Baseline) { Status=TEXT("Сначала верните свои зоны"); return; }
        Status=Map.Save(File)?TEXT("Сохранено"):TEXT("Ошибка записи");
    }
    else if (Map.Read(File))
    {
        Preset(false);
        Status=TEXT("Загружено");
    }
    else Status=TEXT("Файл отсутствует или повреждён");
}
}
