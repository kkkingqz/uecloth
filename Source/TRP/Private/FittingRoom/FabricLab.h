#pragma once
#if WITH_EDITOR
#include "SurfacePlayback.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/StrongObjectPtr.h"

namespace TRPRoom
{
struct FFabricSetting
{
    FString Code;
    FColor Color;
    TArray<float> Values;
    FString Physics() const;
};
struct FFabricTile
{
    FFabricSetting Defaults;
    FString Label;
    float Repeat=0, Fuzz=0;
};
struct FFabricPiece
{
    FString Key,Label;
    FFabricSetting Source, Applied, Edit;
    TArray<int32> Weld;
    TArray<FVector2f> Basis;
    TArray<FColor> Heat;
    TArray<FVector2D> UV,Zones;
    float Peak[3]={};
    TArray<FVector> Points,Normals;
    TArray<int32> Indices;
    TStrongObjectPtr<UMaterialInstanceDynamic> MID;
    bool Inner() const {return Key.StartsWith(TEXT("W09_"));}
};
namespace Free { struct FStudy; }
struct FFabricLab
{
    FString Root,Job,Note;
    TArray<FFabricTile> Tiles;
    TArray<FFabricPiece> Pieces;
    TArray<FString> Actions;
    TSharedPtr<Free::FStudy> Study;
    int32 Direction=-1,Selection=-1,Request=0,Delay=0;
    bool Testing=false, Waiting=false, Reference=false;
    TMap<FString,FFabricSetting> Looks;
    bool LoadPieces();
    double Start=0;
    FSurfacePlayback& P;
    explicit FFabricLab(FSurfacePlayback& Player):P(Player){}
    bool Load(const FString& Dir);
    bool Submit();
    bool Tick(UWorld* World,float Seconds);
    bool TestAction();
    int32 Tile(const FString& Code) const;
    FFabricPiece& Current(){return Pieces[FMath::Max(0,Selection)];}
    bool Selected(int32 I) const {return Selection<0?(Reference || !Pieces[I].Inner()):Selection==I;}
    bool Busy() const {return !Job.IsEmpty();}
    bool Dirty() const;
    void Change(TFunctionRef<void(FFabricSetting&,const FFabricPiece&)> Update);
    void Paint();
    void Preset(const FString& Code);
    void Reset(bool All);
    bool Save();
    bool Restore();
    bool Fit(bool Cold=false);
    FString Profile() const;
};
TSharedRef<SWidget> FabricPanel(FFabricLab& Lab);
}
#endif
