#include "WardrobeStudio.h"
#include "Serialization/MemoryWriter.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/FileHelper.h"
#include "RHI.h"
#include "HAL/PlatformMemory.h"

namespace TRPRoom::Studio
{
using namespace TRPTissue;

template<typename T> static bool ReadArray(FArchive& In,TArray<T>& A,int32 N)
{
    if (N<0 || N>3000000 || In.TotalSize()-In.Tell()<int64(N)*int64(sizeof(T))) return false;
    A.SetNumUninitialized(N);
    if (N) In.Serialize(A.GetData(),int64(N)*sizeof(T));
    return !In.IsError();
}

bool FLayer::Read(FArchive& In,int32 Id)
{
    Item=Id;
    int32 N=0,U=0,F=0,K=0;
    In << N << U << F << K;
    if (N<3 || N>50000 || U<N || F<3 || F%3 || K<N ||
        !ReadArray(In,Mesh.Weld,U) || !ReadArray(In,Mesh.Indices,F) ||
        !ReadArray(In,Mesh.RestUV,U) || !ReadArray(In,Band,U) ||
        !ReadArray(In,Starts,N+1) || !ReadArray(In,Indices,K) ||
        !ReadArray(In,Weights,K) || !ReadArray(In,Offset,N)) return false;
    In.Serialize(Original.Fields,sizeof(Original.Fields));
    if (In.IsError() || Starts[0]!=0 || Starts.Last()!=K) return false;
    for (int I=0;I<N;++I) if (Starts[I+1]<=Starts[I]) return false;
    for (int I:Indices) if (I<0 || I>=NV) return false;
    for (int I:Mesh.Weld) if (I<0 || I>=N) return false;
    for (int I:Mesh.Indices) if (I<0 || I>=U) return false;
    Mesh.Raw.SetNumUninitialized(N);
    Mesh.V.SetNumUninitialized(U);
    Mesh.N.SetNumUninitialized(U);
    Mesh.Tangent.SetNum(U);
    Mesh.WeldedN.SetNumUninitialized(N);
    Mesh.Colors.Init(FColor::White,U);
    for (auto UV:Mesh.RestUV) Mesh.UV.Emplace(UV.X,-UV.Y);
    Original.Texture=Item==0?1:(Item==3?2:0);
    const FColor Colors[]={{54,86,128},{206,103,74},{39,130,130},{83,105,152}};
    Original.Color=FLinearColor::FromSRGBColor(Colors[Id]);
    return true;
}

void FLayer::Bind(const FModel& Model,const TArray<FVector3f>& Skin)
{
    // V09.6.1 CSR binding and fitted offset, rotated with the supporting surface.
    for (int I=0;I<Mesh.Raw.Num();++I)
    {
        FVector3f P=FVector3f::ZeroVector;
        int K=Starts[I];
        for (int J=K;J<Starts[I+1];++J)
        {
            P+=Skin[Indices[J]]*Weights[J];
            if (Weights[J]>Weights[K]) K=J;
        }
        Mesh.Raw[I]=P+Model.Body.SkinPoint(Indices[K],Model.Matrices(),Offset[I],0);
    }
}

void FLayer::Strain()
{
    // Maximum extension of incident pattern edges, seam sides kept separate.
    Mesh.Colors.Init(FColor(28,126,158),Mesh.Weld.Num());
    for (int I=0;I<Mesh.Indices.Num();I+=3)
    {
        for (int J=0;J<3;++J)
        {
            int A=Mesh.Indices[I+J],B=Mesh.Indices[I+(J+1)%3];
            float RestLength=(Mesh.RestUV[A]-Mesh.RestUV[B]).Size();
            float E=(Mesh.Raw[Mesh.Weld[A]]-Mesh.Raw[Mesh.Weld[B]]).Size()/FMath::Max(RestLength,.00001f)-1;
            FColor C=E>.3f?FColor(250,42,48):E>.15f?FColor(240,156,35):E>.05f?FColor(68,202,145):FColor(28,126,158);
            if (C.R>Mesh.Colors[A].R) Mesh.Colors[A]=C;
            if (C.R>Mesh.Colors[B].R) Mesh.Colors[B]=C;
        }
    }
}

bool FStudio::Init(UWorld* World,const FString& Directory)
{
    Root=Directory;
    auto* Lens=View.Camera->GetCameraComponent();
    Lens->SetProjectionMode(ECameraProjectionMode::Orthographic);
    Lens->SetAutoCalculateOrthoPlanes(false);
    Lens->SetOrthoNearClipPlane(1);
    Lens->SetOrthoFarClipPlane(1800);
    View.Mesh->SetCastShadow(false);
    View.View(false);
    Body.Settings.ShoulderFollow=0;
    if (!Body.Init(World,Folder())) return false;
    Skin.SetNumUninitialized(NV);
    return Equip(Figure,Outfit);
}

bool FStudio::Equip(int32 Profile,int32 Dress)
{
    if (!Figures.IsValidIndex(Profile) || !Items.IsValidIndex(Dress)) return false;
    const FString Key=Body.Keys.IsValidIndex(Move)?Clip():TEXT("whole");
    const int Saved=Frame;
    Figure=Profile;
    Outfit=Dress;
    if (Loaded!=Figure)
    {
        Head=FMiraSurface();
        if (!Head.Load(Folder()/TEXT("head.bin"),34657)) return false;
        OriginalFaces=Head.Mesh.Indices;
        Body.Keys.Reset();
        Body.Root=Folder();
        Body.Profiles={Figures[Figure]};
        if (!FFileHelper::LoadFileToStringArray(Body.Keys,*(Folder()/TEXT("clips.txt"))) || !Body.Select(0)) return false;
        Loaded=Figure;
    }
    Solver=FSurfaceChaos();
    Layers.Reset();
    Pattern=FRecordedPart();
    Layer=0;
    Ids.Reset();
    Pressure.Reset();
    if (Dress!=6)
    {
        TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(Pair()/TEXT("fit.bin"))));
        if (!In) return false;
        int32 Code=0,Count=0,L=0;
        *In << Code << Count << L;
        if (Code!=1201 || Count>NV || L!=(Dress>=4?2:1) ||
            !ReadArray(*In,Ids,Count) || !ReadArray(*In,Pressure,Count)) return false;
        for (int I:Ids) if (I<0 || I>=NV) return false;
        int N=0;
        for (int I=0;I<L;++I)
        {
            const int Id=I?0:(Dress>=4?Dress-3:Dress);
            auto& A=Layers.AddDefaulted_GetRef();
            if (!A.Read(*In,Id)) return false;
            if (!Made[Id]) { Fabrics[Id]=A.Original; Made[Id]=true; }
            for (int K:A.Mesh.Indices) Pattern.Indices.Add(K+Pattern.Weld.Num());
            for (int K:A.Mesh.Weld) Pattern.Weld.Add(K+N);
            Pattern.RestUV.Append(A.Mesh.RestUV);
            N+=A.Mesh.Raw.Num();
        }
        if (!In->AtEnd() || (Free() && !Solver.Load(Pair(),N,NV))) return false;
    }
    View.Mesh->ClearAllMeshSections();
    Cover();
    Paint();
    int Index=Body.Keys.IndexOfByKey(Key);
    if (Index==INDEX_NONE) Index=Body.Keys.IndexOfByKey(TEXT("whole"));
    if (!Select(Index,false)) return false;
    if (Clip()==Key) Seek(Saved);
    return true;
}

// The technical covering reuses skin triangles and never enters the solver.
void FStudio::Cover()
{
    auto& Mesh=Head.Mesh;
    Mesh.Indices.Reset();
    CoverIds.Reset();
    CoverFaces.Reset();
    TMap<int32,int32> Map;
    const bool Upper=Outfit==2 || Outfit==3 || Outfit==6;
    const bool Lower=Outfit==0 || Outfit==1 || Outfit==4 || Outfit==6;
    float Height=0;
    for (const auto& V:Head.Neutral) Height=FMath::Max(Height,V.Z);
    const float Scale=Height/.76f;
    for (int I=0;I<OriginalFaces.Num();I+=3)
    {
        const int* Face=OriginalFaces.GetData()+I;
        FVector3f P=FVector3f::ZeroVector;
        for (int J=0;J<3;++J) P+=Head.Neutral[Mesh.Weld[Face[J]]];
        P/=3*Scale;
        const bool Mask=(Upper && P.Z>.142f && P.Z<.381f && FMath::Abs(P.X)<.221f) ||
                        (Lower && P.Z>-.186f && P.Z<.055f && FMath::Abs(P.X)<.30f);
        if (!Mask) Mesh.Indices.Append(Face,3);
        else for (int J=0;J<3;++J)
        {
            const int K=Face[J];
            if (!Map.Contains(K)) Map.Add(K,CoverIds.Add(K));
            CoverFaces.Add(Map.FindChecked(K));
        }
    }
    CoverV.SetNumUninitialized(CoverIds.Num());
    CoverN.SetNumUninitialized(CoverIds.Num());
    CoverUV.Reset();
    for (int K:CoverIds) CoverUV.Add(Mesh.UV[K]);
}

static UMaterialInstanceDynamic* Textile(UProceduralMeshComponent* Mesh,int Id)
{
    auto* Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/TRPGenerated/Fabric/M_TRPFabric.M_TRPFabric"));
    if (!Base) return nullptr;
    auto* Mat=UMaterialInstanceDynamic::Create(Base,Mesh);
    Mesh->SetMaterial(Id,Mat);
    return Mat;
}
void FStudio::Paint()
{
    auto* Mesh=View.Mesh;
    Mesh->SetMaterial(0,LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/TRPGenerated/MetaHuman/Anny/M_AnnyMira.M_AnnyMira")));
    if (CoverIds.Num())
        if (auto* M=Textile(Mesh,3)) M->SetVectorParameterValue(TEXT("FabricColor"),FLinearColor(.04f,.075f,.12f));
    for (int I=0;I<Layers.Num();++I)
    {
        auto* M=Textile(Mesh,I+1);
        if (!M) continue;
        auto& A=Fabrics[Layers[I].Item];
        for (const TCHAR* Param:{TEXT("Mask"),TEXT("Weave")})
        {
            FString Name=FString(Param)+TEXT("_")+Textures[A.Texture];
            FString Asset=TEXT("/Game/TRPGenerated/Fabric/")+Name+TEXT(".")+Name;
            if (auto* T=LoadObject<UTexture2D>(nullptr,*Asset)) M->SetTextureParameterValue(Param,T);
        }
        M->SetVectorParameterValue(TEXT("FabricColor"),A.Color);
        M->SetScalarParameterValue(TEXT("ShowHeat"),Heat?1.f:0.f);
    }
    Dirty=true;
}

FString FStudio::Path() const
{
    if (Layers.IsEmpty() || !Body.Keys.IsValidIndex(Move) || Move>9) return {};
    return Pair()/(Move==9?TEXT("trial.ref"):TEXT("whole.ref"));
}
void FStudio::Seek(int32 Target)
{
    Frame=FMath::Clamp(Target,0,Last);
    Dirty=true;
}
void FStudio::ResetPhysics()
{
    Solver.Active.Reset();
    Cached=Previous=-1;
    ClothHistory.Reset();
    Dirty=true;
    NoSolve=false;
}
void FStudio::Live()
{
    Reference=false;
    ResetPhysics();
    Note.Reset();
}
bool FStudio::Select(int32 Index,bool Start)
{
    if (!Body.Keys.IsValidIndex(Index)) return false;
    Move=Index;
    Last=Body.Body.Clips[Move].Num()-1;
    Frame=Move==8?35:0;
    Clock=0;
    Reverse=false;
    Play=Start;
    Note.Reset();
    ResetPhysics();
    Record.Reset();
    if (Reference && !Available())
    {
        Reference=false;
        Note=TEXT("Для этого выбора нет записи. Включён расчёт UE.");
    }
    if (Reference)
    {
        Record.Reset(IFileManager::Get().CreateFileReader(*Path()));
        if (!Record) return false;
        int32 Code=0,N=0,B=0,G=0;
        *Record << Code << N << B << G;
        if (Code!=1201 || N!=(Move==9?247:390) || B!=NV || (G!=Solver.Pinned.Num() && Free())) return false;
        int Count=0;
        for (const auto& L:Layers) Count+=L.Mesh.Raw.Num();
        if (G!=Count || Record->TotalSize()!=16+int64(N)*(B+G)*6) return false;
        Quantized.SetNumUninitialized((B+G)*3);
    }
    return true;
}

bool FStudio::Sample()
{
    if (Reference)
    {
        const int Starts[]={0,36,90,144,198,252,270,300,0,36};
        const int64 Bytes=int64(Quantized.Num())*2;
        Record->Seek(16+Bytes*(Starts[Move]+Frame));
        Record->Serialize(Quantized.GetData(),Bytes);
        if (Record->IsError()) return false;
        const int16* Data=Quantized.GetData();
        auto Copy=[&](TArray<FVector3f>& V)
        {
            for (auto& P:V)
            {
                P=FVector3f(Data[0],Data[1],Data[2])*.00005f;
                Data+=3;
            }
        };
        Copy(Skin);
        for (auto& A:Layers) Copy(A.Mesh.Raw);
        return true;
    }

    if (Previous<0 || Body.Clip!=Move)
    {
        if (!Body.Start(Move)) return false;
    }
    if (Frame!=Body.Frame)
    {
        if (Frame==Body.Frame+1) { if (!Body.Advance()) return false; }
        else if (!Body.Seek(Frame)) return false;
    }
    Previous=Frame;
    for (int I=0;I<NV;++I) Skin[I]=Body.Points[I]*.01f;
    for (int I=0;I<Ids.Num();++I)
    {
        int K=Ids[I];
        Skin[K]+=Body.Body.SkinPoint(K,Body.Matrices(),Pressure[I],0)*Compression;
    }
    for (auto& L:Layers) L.Bind(Body,Skin);
    if (!Free() || !ChaosOn || NoSolve || Mix<=0) return true;

    auto& Outer=Layers[0];
    const int Count=Outer.Mesh.Raw.Num();
    if (Frame<=Cached && ClothHistory.Num()>=(Cached-Frame+1)*Count)
    {
        const int Start=ClothHistory.Num()-(Cached-Frame+1)*Count;
        FMemory::Memcpy(Outer.Mesh.Raw.GetData(),ClothHistory.GetData()+Start,Count*sizeof(FVector3f));
        return true;
    }
    if (Frame!=Cached+1)
    {
        Solver.Active.Reset();
        ClothHistory.Reset();
    }
    const auto& F=Fabrics[Outer.Item].Fields;
    Solver.Warp=F[0]; Solver.Weft=F[1]; Solver.Bias=F[2]; Solver.Bend=F[3];
    Solver.Density=F[4]*.001f; Solver.Damping=F[5]; Solver.Thickness=F[6]*.1f; Solver.Friction=F[7];
    if (!Solver.Active)
    {
        Solver.FabricData.Reset();
        const float Gain=Fabrics[Outer.Item].BandScale;
        if (Gain!=1 && Outer.Band.Contains(1))
        {
            // Same V09.4 fields as the editor, now built directly in memory.
            FMemoryWriter Out(Solver.FabricData);
            int32 N=Outer.Mesh.Raw.Num();
            Out << N;
            for (float Value:F) Out << Value;
            TArray<uint8> Mask;
            Mask.Init(0,N);
            for (int I=0;I<Outer.Band.Num();++I) if (Outer.Band[I]) Mask[Outer.Mesh.Weld[I]]=1;
            for (int K=0;K<8;++K)
                for (int I=0;I<N;++I)
                {
                    float Value=K<3 && Mask[I]?FMath::Clamp(F[K]*Gain,1.f,20000.f):F[K];
                    Out << Value;
                }
        }
    }
    Guide.Reset();
    for (const auto& A:Layers) Guide.Append(A.Mesh.Raw);
    if (!Solver.Step(Pattern,Skin,Guide,Mix))
    {
        Solver.Active.Reset();
        NoSolve=true;
        Note=TEXT("Chaos остановлен. Показана привязка. Сбросьте расчёт.");
        return true;
    }
    FMemory::Memcpy(Outer.Mesh.Raw.GetData(),Guide.GetData(),Count*sizeof(FVector3f));
    Cached=Frame;
    ClothHistory.Append(Outer.Mesh.Raw);
    return true;
}

bool FStudio::Draw()
{
    const double T=FPlatformTime::Seconds();
    if (!Sample() || !Head.NeutralPose(Skin)) return false;
    auto& Mesh=*View.Mesh;
    if (!Head.Mesh.Submit(Mesh,0,false)) return false;
    for (int I=0;I<Layers.Num();++I)
    {
        auto& L=Layers[I];
        if (Heat) L.Strain();
        if (!L.Mesh.Submit(Mesh,I+1,false)) return false;
    }
    if (CoverIds.Num())
    {
        for (int I=0;I<CoverIds.Num();++I)
        {
            CoverV[I]=Head.Mesh.V[CoverIds[I]];
            CoverN[I]=Head.Mesh.N[CoverIds[I]];
        }
        if (!Mesh.GetProcMeshSection(3))
            Mesh.CreateMeshSection(3,CoverV,CoverFaces,CoverN,CoverUV,{},{},false);
        else Mesh.UpdateMeshSection(3,CoverV,CoverN,CoverUV,{},{});
    }
    Dirty=false;
    Ms=(FPlatformTime::Seconds()-T)*1000;
    return true;
}

void FStudio::Camera(UWorld* World)
{
    int W=0,H=0;
    World->GetFirstPlayerController()->GetViewportSize(W,H);
    if (W<=0 || H<=0) return;
    const double Height=245.*View.Zoom;
    View.PixelScale=Height/H;
    View.Camera->GetCameraComponent()->SetOrthoWidth(Height*W/H);
    const FRotator Rot(-View.Elevation,View.Angle,0);
    auto Focus=View.Mesh->GetComponentLocation()+FVector(0,0,5)+View.PanOffset;
    View.Camera->SetActorLocationAndRotation(Focus-Rot.Vector()*500,Rot);
}
bool FStudio::Tick(UWorld* World,float Seconds)
{
    const double T=FPlatformTime::Seconds();
    if (PreviousTime>0) FrameMs=FMath::Lerp(FrameMs,(T-PreviousTime)*1000,.08);
    PreviousTime=T;
    Camera(World);
    if (Play)
    {
        Clock+=FMath::Min(Seconds,.1f)*60*Speed;
        // Never skip a forward Chaos step. Recorded samples can be addressed directly.
        int Steps=FMath::FloorToInt(Clock);
        Clock-=Steps;
        if (!Reference && !Reverse && Steps>0) Steps=FMath::Min(Steps,FMath::CeilToInt(Speed));
        for (int K=0;K<Steps;++K)
        {
            int Target=Frame+(Reverse?-1:1);
            if (Target<0 || Target>Last)
            {
                if (!Loop) { Play=false; break; }
                if (!Reverse) ResetPhysics();
                Target=Reverse?Last:0;
            }
            Seek(Target);
            if (!Reference && K+1<Steps && !Sample()) return false;
        }
    }
    return !Dirty || Draw();
}

void FStudio::Reset()
{
    Body.Settings=FSettings();
    Body.Settings.ShoulderFollow=0;
    Mix=Compression=1;
    ChaosOn=true;
    Heat=false;
    for (auto& A:Layers) Fabrics[A.Item]=A.Original;
    ResetPhysics();
    Paint();
    Note=TEXT("Возвращены настройки комплекта и тела");
}
void FStudio::Save(bool Read)
{
    const FString FolderName=FPaths::ProjectSavedDir()/TEXT("V12");
    IFileManager::Get().MakeDirectory(*FolderName,true);
    const FString File=FolderName/FString::Printf(TEXT("Preset%d"),Slot+1);
    auto Values=[&](FArchive& Ar,int& B,int& O,int& C,int& F,int& Flags,float& Press,float& Weight,float& Rate,FFabric* Materials)
    {
        Ar << B << O << C << F << Flags << Press << Weight << Rate;
        for (int I=0;I<4;++I)
        {
            auto& A=Materials[I];
            Ar << A.Texture << A.Color << A.BandScale;
            for (float& X:A.Fields) Ar << X;
        }
    };
    if (!Read)
    {
        TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(File+TEXT(".bin"))));
        Note=TEXT("Ошибка сохранения");
        if (!Out || !Body.Settings.Save(File+TEXT(".json"))) return;
        int Flags=int(Reference)+2*int(ChaosOn)+4*int(Loop)+8*int(Heat);
        for (int I=0;I<4;++I) if (Made[I]) Flags|=16<<I;
        Values(*Out,Figure,Outfit,Move,Frame,Flags,Compression,Mix,Speed,Fabrics);
        if (Out->Close()) Note=TEXT("Сохранены выбор, кадр и настройки");
        return;
    }
    Note=TEXT("Нет совместимого пресета");
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(File+TEXT(".bin"))));
    if (!In) return;
    int B=0,O=0,C=0,F=0,Flags=0;
    FFabric Materials[4];
    float Press=0,Weight=0,Rate=0;
    Values(*In,B,O,C,F,Flags,Press,Weight,Rate,Materials);
    if (In->IsError() || !In->AtEnd() || !Figures.IsValidIndex(B) || !Items.IsValidIndex(O) ||
        C<0 || C>=(B<3?20:10) || !(Press>=0 && Press<=3 && Weight>=0 && Weight<=1 && Rate>=.05f && Rate<=2)) return;
    for (auto& A:Materials)
    {
        if (!Textures.IsValidIndex(A.Texture) || !(A.BandScale>=.1f && A.BandScale<=10)) return;
        for (float V:A.Fields) if (!(V>=0 && V<=20000)) return;
    }
    if (!Body.Settings.Load(File+TEXT(".json"))) return;
    for (int I=0;I<4;++I) { Fabrics[I]=Materials[I]; Made[I]=(Flags&(16<<I))!=0; }
    Compression=Press; Mix=Weight; Speed=Rate; ChaosOn=Flags&2; Loop=Flags&4; Heat=Flags&8;
    Reference=false;
    if (!Equip(B,O)) return;
    Reference=Flags&1;
    if (!Select(C,false)) return;
    Seek(F);
    Note=Reference?TEXT("Запись восстановлена"):TEXT("Настройки восстановлены. Chaos запущен заново");
}

FString FStudio::Status() const
{
    const TCHAR* Mode=Reference?TEXT("Запись В11"):(Free() && ChaosOn && !NoSolve && Mix>0?TEXT("UE + Chaos"):TEXT("UE · привязка"));
    return FString::Printf(TEXT("%s    /    %s   ·   %s    /    %d из %d"),Mode,*Figures[Figure],*Items[Outfit],Frame+1,Last+1);
}
}
