#pragma once
#include "MiraSurface.h"
#include "../TissueLab/TissueModel.h"

namespace TRPRoom::Studio
{
struct FFabric
{
    float Fields[8]={150,30,24,.277f,220,.08f,2.2f,.35f};
    int32 Texture=0;
    float BandScale=1;
    FLinearColor Color{.08f,.48f,.47f};
};
struct FLayer
{
    FRecordedPart Mesh;
    TArray<int32> Starts,Indices;
    TArray<float> Weights;
    TArray<FVector3f> Offset;
    TArray<uint8> Band;

    FFabric Original;
    int32 Item=0;
    bool Read(FArchive& In,int32 Id);
    void Bind(const TRPTissue::FModel& Body,const TArray<FVector3f>& Skin);
    void Strain();
};
struct FStudio
{
    TRPNative::FFitDisplay& View;
    TRPTissue::FModel Body;
    FMiraSurface Head;
    FString Root,Note;
    const TArray<FString> Figures{TEXT("S"),TEXT("B"),TEXT("T"),TEXT("New1"),TEXT("New2")};
    const TArray<FString> Items{TEXT("W09"),TEXT("W21"),TEXT("W44"),TEXT("W13"),TEXT("W09_W21"),TEXT("W09_W44"),TEXT("body")};
    const TArray<FString> Textures{TEXT("rib"),TEXT("sport"),TEXT("poplin"),TEXT("denim"),TEXT("linen"),TEXT("satin"),TEXT("jersey_cotton"),TEXT("elastic")};
    TArray<FLayer> Layers;
    TArray<int32> Ids;
    TArray<FVector3f> Pressure,Skin,Guide;
    TArray<int16> Quantized;
    FRecordedPart Pattern;
    TArray<int32> OriginalFaces, CoverIds, CoverFaces;
    TArray<FVector> CoverV,CoverN;
    TArray<FVector2D> CoverUV;
    FSurfaceChaos Solver;
    TUniquePtr<FArchive> Record;
    TArray<FVector3f> ClothHistory;
    int32 Cached=-1;
    FFabric Fabrics[4];
    bool Made[4]{};
    int32 Figure=0, Outfit=5, Zone=-1, Layer=0, Slot=0;
    int32 Move=8, Frame=35, Last=389, Previous=-1, Loaded=-1;
    bool Play=false, Loop=false, Reverse=false, Reference=true, ChaosOn=true;
    bool Dirty=true, Heat=false, Technical=false, NoSolve=false;
    float Speed=1, Compression=1, Mix=1;
    double Clock=0, Ms=0, FrameMs=0, PreviousTime=0;
    explicit FStudio(TRPNative::FFitDisplay& D):View(D){}
    FString Folder() const { return Root/Figures[Figure]; }
    FString Pair() const { return Folder()/Items[Outfit]; }
    FString Clip() const { return Body.Keys[Move]; }
    FString Path() const;
    bool Available() const {return !Path().IsEmpty() && IFileManager::Get().FileExists(*Path());}
    bool Free() const { return Outfit!=0 && Outfit!=6; }
    FFabric& Fabric() {return Fabrics[Layers.IsEmpty()?0:Layers[Layer].Item];}
    bool Init(UWorld* World,const FString& Directory);
    bool Equip(int32 Profile,int32 Dress);
    bool Select(int32 Index,bool Start);
    void Seek(int32 Target);
    void ResetPhysics();
    void Live();
    void Paint();
    void Cover();
    void Camera(UWorld* World);
    bool Sample();
    bool Draw();
    bool Tick(UWorld* World,float Seconds);
    void Save(bool Read);
    void Reset();
    FString Status() const;
};
TSharedRef<SWidget> Panel(FStudio& Studio);
}
