#if WITH_EDITOR
#include "FabricLab.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/Texture2D.h"
#include "Misc/FileHelper.h"
#include "Misc/ScopeExit.h"
#include "UnrealClient.h"

namespace TRPRoom
{
namespace
{
bool ReadFields(const TArray<FString>& Fields,int32 Offset,FFabricSetting& Out)
{
    if (Fields.Num()!=Offset+15) return false;
    Out.Values.Reset();
    for (int32 I=Offset;I<Fields.Num();++I)
    {
        float X;
        if (!LexTryParseString(X,*Fields[I]) || !FMath::IsFinite(X) || X<0.f) return false;
        constexpr float Low[]={1,1,1,.001f,10,0,.1f,0,0,0,0,0,0,0,0};
        constexpr float High[]={20000,20000,20000,1,1500,.99f,10,1,1,300,300,300,300,300,300};
        if (X<Low[I-Offset] || X>High[I-Offset]) return false;
        Out.Values.Add(X);
    }
    return true;
}
bool WriteFile(const FString& Path,const FString& Data)
{
    return FFileHelper::SaveStringToFile(Data,*(Path+TEXT(".tmp")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM) &&
        IFileManager::Get().Move(*Path,*(Path+TEXT(".tmp")),true);
}
}
FString FFabricSetting::Physics() const
{
    FString Text=Code;
    for (float X:Values) Text+=FString::Printf(TEXT("|%.7g"),X);
    return Text;
}
bool FFabricLab::Dirty() const
{
    for (const auto& Piece:Pieces) if (Piece.Applied.Physics()!=Piece.Edit.Physics()) return true;
    return false;
}
int32 FFabricLab::Tile(const FString& Code) const
{
    return Tiles.IndexOfByPredicate([&](const auto& T){return T.Defaults.Code==Code;});
}
bool FFabricLab::Load(const FString& Dir)
{
    Root=Dir;
    TArray<FString> Lines,F;
    if (!FFileHelper::LoadFileToStringArray(Lines,*(Root/TEXT("fabrics.txt")))) return false;
    for (const auto& Line:Lines)
    {
        auto& T=Tiles.AddDefaulted_GetRef();
        if (Line.ParseIntoArray(F,TEXT("|"),false)!=20 || !ReadFields(F,5,T.Defaults)) return false;
        T.Defaults.Code=F[0];
        T.Label=F[1];
        T.Defaults.Color=FColor::FromHex(F[2]);
        T.Repeat=FCString::Atof(*F[3]);
        T.Fuzz=FCString::Atof(*F[4]);
    }
    Shared=FParse::Value(FCommandLine::Get(),TEXT("TRPWardrobe="),Workspace);
    Resume=Shared;
    FString MiraRoot;
    if (Shared && FParse::Value(FCommandLine::Get(),TEXT("TRPMiraData="),MiraRoot))
    {
        // После замены материала тела у карты растяжения может не остаться слота на сетке.
        GridMaterial.Reset(P.Material);
        Mira=MakeShared<FMira>();
        if (!Mira->Init(MiraRoot,P.Display.Mesh->GetWorld())) return false;
    }
    if (Tiles.IsEmpty()) return false;
    Empty.Edit=Empty.Source=Empty.Applied=Tiles[0].Defaults;
    Reference=!P.Items.IsEmpty();
    Testing=FFileHelper::LoadFileToStringArray(Actions,*(Root/TEXT("checks.txt")));
    Delay=80;
    Note=TEXT("Контроль V09.3");
    if (!Reference) P.Seek(36);
    return LoadPieces();
}
bool FFabricLab::LoadPieces()
{
    const FString Dir=Shared?Root/TEXT("catalog")/P.Item:(Reference?Root/P.Item:Root);
    TArray<FString> Lines,F;
    Pieces.Reset();
    if (Shared && P.Item.EndsWith(TEXT("_skin"))) return P.Parts[1].Raw.IsEmpty();
    auto* Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/TRPGenerated/Fabric/M_TRPFabric.M_TRPFabric"));
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(Dir/TEXT("panels.bin"))));
    if (!Base || !In || Tiles.IsEmpty() || !FFileHelper::LoadFileToStringArray(Lines,*(Dir/TEXT("panels.txt")))) return false;
    const auto& G=P.Parts[1];
    TArray<FVector2D> ByParticle;
    ByParticle.Init(FVector2D(1,0),G.Raw.Num());
    for (int32 I=0;I<G.Weld.Num();++I) ByParticle[G.Weld[I]]=G.Kind[I];
    int32 Corners=0;
    for (const auto& Line:Lines)
    {
        auto& A=Pieces.AddDefaulted_GetRef();
        if (Line.ParseIntoArray(F,TEXT("|"),false)!=18 || !ReadFields(F,3,A.Source) || Tile(F[2])<0) return false;
        A.Key=F[0]; A.Label=F[1]; A.Source.Code=F[2];
        A.Source.Color=Tiles[Tile(F[2])].Defaults.Color;
        A.Edit=A.Applied=A.Source;
        int32 N=0;
        *In<<N;
        if (N<3 || N%3 || N>1500000) return false;
        Corners+=N;
        A.Weld.SetNumUninitialized(N);
        In->Serialize(A.Weld.GetData(),4*N);
        TArray<FVector2f> UV;
        UV.SetNumUninitialized(N);
        In->Serialize(UV.GetData(),8*N);
        A.Basis.SetNumUninitialized(4*N/3);
        In->Serialize(A.Basis.GetData(),8*A.Basis.Num());
        if (In->IsError()) return false;
        for (int32 I=0;I<N;++I)
        {
            if (!P.Parts[1].Raw.IsValidIndex(A.Weld[I]) || UV[I].ContainsNaN()) return false;
            A.UV.Add(FVector2D(UV[I]));
            A.Zones.Add(ByParticle[A.Weld[I]]);
            A.Indices.Add(I);
        }
        A.Heat.Init(FColor::White,N);
        A.Points.SetNumUninitialized(N);
        A.Normals.SetNumUninitialized(N);
        A.MID.Reset(UMaterialInstanceDynamic::Create(Base,P.Display.Mesh));
        if (!A.MID.IsValid()) return false;
        if (!Shared) P.Display.Mesh->SetMaterial(Pieces.Num(),A.MID.Get());
    }
    if (Pieces.IsEmpty() || Corners!=P.Parts[1].Indices.Num() || !In->AtEnd()) return false;
    if (Shared)
        for (auto& Piece:Pieces)
            if (const auto* Prior=Closet.Find(Piece.Key)) Piece.Edit=*Prior;
    if (Reference && Looks.Contains(P.Item))
        for (auto& Piece:Pieces) Piece.Edit=Looks[P.Item];
    Paint();
    return true;
}

void FFabricLab::Paint()
{
    if (Reference) Looks.Add(P.Item,Current().Edit);
    for (auto& A:Pieces)
    {
        const auto& T=Tiles[Tile(A.Edit.Code)];
        for (const TCHAR* Key:{TEXT("Mask"),TEXT("Weave")})
        {
            const FString Name=FString(Key)+TEXT("_")+A.Edit.Code;
            const FString Path=TEXT("/Game/TRPGenerated/Fabric/")+Name+TEXT(".")+Name;
            auto* Texture=LoadObject<UTexture2D>(nullptr,*Path);
            if (!Texture || Texture->SRGB)
            {
                UE_LOG(LogTemp,Error,TEXT("V94_TEXTURE %s"),*Path);
                continue;
            }
            A.MID->SetTextureParameterValue(Key,Texture);
        }
        A.MID->SetScalarParameterValue(TEXT("RepeatPerM"),T.Repeat);
        A.MID->SetScalarParameterValue(TEXT("Fuzz"),T.Fuzz);
        A.MID->SetVectorParameterValue(TEXT("FabricColor"),FLinearColor::FromSRGBColor(A.Edit.Color));
    }
}

void FFabricLab::StopIdle()
{
    if (Mira) Mira->Stop();
}

void FFabricLab::SeekView(int32 Frame)
{
    StopIdle();
    P.Seek(Frame);
}

void FFabricLab::ToggleIdle()
{
    if (!Mira || Busy()) return;
    if (Mira->Enabled) StopIdle();
    else if (!Mira->Start(P))
    {
        Note=TEXT("Idle недоступен · проверьте клип и данные фигуры");
        UE_LOG(LogTemp,Warning,TEXT("TRP_IDLE_UNAVAILABLE %s"), *P.Item);
    }
}

bool FFabricLab::AdvanceView(float Seconds)
{
    if (P.Playing) StopIdle();
    P.Advance(Seconds*P.Speed);
    if (Mira && Mira->Advance(Seconds) && P.Shown==P.Current().Offset+P.Frame*P.Stride)
        return Submit();
    return P.Draw();
}

bool FFabricLab::Submit()
{
    // Подменяем только вход отображения. Позиция в клипе, запись и кэш остаются прежними.
    const bool IdleActive=Mira && Mira->Enabled;
    if (IdleActive) Mira->Idle.SwapPose(P);
    ON_SCOPE_EXIT { if (IdleActive) Mira->Idle.SwapPose(P); };
    auto& Mesh=*P.Display.Mesh;
    if (NewSections)
    {
        Mesh.ClearAllMeshSections();
        NewSections=false;
    }
    auto& G=P.Parts[1];
    if (!(Mira ? Mira->Submit(P,Testing) : P.Parts[0].Submit(Mesh,0,Testing))) return false;
    if (G.Raw.IsEmpty()) return Shared && Pieces.IsEmpty();
    if (!G.Submit(Mesh,INDEX_NONE,false)) return false;
    for (int32 Id=1;Id<=Pieces.Num();++Id)
    {
        auto& A=Pieces[Id-1];
        for (int32 I=0;I<A.Weld.Num();++I)
        {
            const int32 J=A.Weld[I];
            const auto& Point=G.Raw[J];
            A.Points[I]=FVector(Point.Y,Point.X,Point.Z)*100.;
            A.Normals[I]=G.WeldedN[J];
        }
        Mesh.SetMaterial(Id,(P.Grid || P.Zones)?P.Material:A.MID.Get());
        A.MID->SetScalarParameterValue(TEXT("ShowHeat"),Direction>=0?1.f:0.f);
        if (!Reference)
        {
            FMemory::Memzero(A.Peak,sizeof(A.Peak));
            for (int32 I=0;I<A.Weld.Num();I+=3)
            {
                const auto& V=A.Points;
                const auto U=V[I+1]-V[I],W=V[I+2]-V[I];
                float Stretch=0.f;
                for (int32 K=0;K<4;++K)
                {
                    const auto B=A.Basis[4*(I/3)+K];
                    const float E=100.f*(10.*(U*B.X+W*B.Y).Size()-1.);
                    float& Peak=A.Peak[FMath::Min(K,2)];
                    Peak=FMath::Max(Peak,E);
                    if (K==Direction) Stretch=E;
                }
                if (Direction<0) continue;
                const float Limit=A.Applied.Values[9+FMath::Min(Direction,2)];
                const float K=FMath::Clamp(Stretch/(Limit>0?Limit:100.f),0.f,1.f);
                const auto Tint=(Limit>0 && Stretch>Limit)?FColor::Red:
                    FLinearColor(K,.25f+.55f*K,1.f-K).ToFColor(true);
                for (int32 J=0;J<3;++J) A.Heat[I+J]=Tint;
            }
        }
        if (Mesh.GetProcMeshSection(Id))
            Mesh.UpdateMeshSection(Id,A.Points,A.Normals,A.UV,{},A.Zones,{},A.Heat,{});
        else Mesh.CreateMeshSection(Id,A.Points,A.Indices,A.Normals,A.UV,{},A.Zones,{},A.Heat,{},false);
        if (Testing)
        {
            const auto* S=Mesh.GetProcMeshSection(Id);
            if (!S || S->ProcVertexBuffer.Num()!=A.Weld.Num()) return false;
            for (int32 I=0;I<A.Weld.Num();++I)
                if (S->ProcVertexBuffer[I].Position!=A.Points[I] || S->ProcVertexBuffer[I].UV0!=A.UV[I]) return false;
        }
    }
    return true;
}

void FFabricLab::Change(TFunctionRef<void(FFabricSetting&,const FFabricPiece&)> Update)
{
    if (Busy()) return;
    for (int32 I=0;I<Pieces.Num();++I)
        if (Selected(I)) Update(Pieces[I].Edit,Pieces[I]);
}
void FFabricLab::Preset(const FString& Code)
{
    Change([&](auto& S,const auto&){S=Tiles[Tile(Code)].Defaults;});
    Paint();
}
void FFabricLab::Reset(bool All)
{
    if (Busy()) return;
    for (int32 I=0;I<Pieces.Num();++I) if (All || Selected(I)) Pieces[I].Edit=Pieces[I].Source;
    Paint();
}
FString FFabricLab::Profile() const
{
    if (Testing) return Root/TEXT("preset.txt");
    return FPaths::ProjectSavedDir()/TEXT("FittingRoom/Fabric")/(P.Item+TEXT(".txt"));
}
bool FFabricLab::Save()
{
    FString Data=TEXT("TRP_FABRIC_1\n");
    for (auto& A:Pieces) Data+=A.Key+TEXT("|")+A.Edit.Color.ToHex()+TEXT("|")+A.Edit.Physics()+TEXT("\n");
    IFileManager::Get().MakeDirectory(*FPaths::GetPath(Profile()),true);
    const bool Ok=WriteFile(Profile(),Data);
    Note=Ok?TEXT("Пресет сохранён"):TEXT("Ошибка сохранения");
    return Ok;
}
bool FFabricLab::Restore()
{
    TArray<FString> Lines,F;
    if (Busy() || !FFileHelper::LoadFileToStringArray(Lines,*Profile()) || Lines.Num()!=Pieces.Num()+1 ||
        Lines[0]!=TEXT("TRP_FABRIC_1")) return false;
    TArray<FFabricSetting> Next;
    for (int32 I=0;I<Pieces.Num();++I)
    {
        auto& S=Next.AddDefaulted_GetRef();
        if (Lines[I+1].ParseIntoArray(F,TEXT("|"),false)!=18 || F[0]!=Pieces[I].Key || Tile(F[2])<0 ||
            !ReadFields(F,3,S) || F[1].Len()!=8) return false;
        S.Color=FColor::FromHex(F[1]); S.Code=F[2];
        if (S.Color.ToHex()!=F[1]) return false;
    }
    for (int32 I=0;I<Pieces.Num();++I) Pieces[I].Edit=Next[I];
    Note=TEXT("Пресет загружен");
    Paint();
    return true;
}
bool FFabricLab::Fit(bool Cold)
{
    if (Busy() || Reference) return false;
    if (Shared)
    {
        if (Cold && (Dirty() || !HasOuter()))
        {
            Note=Dirty()?TEXT("Сначала примените правки"):TEXT("Нет свободной ткани");
            return false;
        }
        return RequestClip(Cold?TEXT("restart"):TEXT("apply"),FString(),Cold?36:P.Frame);
    }
    P.Playing=false;
    FString Data;
    for (auto& A:Pieces) Data+=A.Key+TEXT("|")+A.Edit.Physics()+TEXT("\n");
    Job=Root/FString::FromInt(++Request);
    Start=FPlatformTime::Seconds();
    Note=TEXT("Подготовка посадки…");
    if (IFileManager::Get().MakeDirectory(*Job,true) && WriteFile(Job/(Cold?TEXT("cold"):TEXT("fit")),Data)) return true;
    Job.Reset();
    Note=TEXT("Не удалось записать запрос");
    return false;
}
}
#endif
#if WITH_EDITOR
namespace TRPRoom
{
#include "WardrobeSession.inl"
bool FFabricLab::TestAction()
{
    if (Actions.IsEmpty())
    {
        UE_LOG(LogTemp,Display,TEXT("V94_COMPLETE %s %d"),*P.Item,Request);
        FPlatformMisc::RequestExit(false);
        return true;
    }
    TArray<FString> Args;
    Actions[0].ParseIntoArrayWS(Args);
    Actions.RemoveAt(0);
    if (Args.IsEmpty()) return false;
    const auto& A=Args[0];
    const auto B=Args.Num()>1?Args[1]:FString();
    if (Shared)
    {
        if (A==TEXT("equip")) return Switch(B.Mid(4,1),B.Left(3),B.EndsWith(TEXT("_base")) || B.EndsWith(TEXT("_top")),
            B.EndsWith(TEXT("_inner")) || B.EndsWith(TEXT("_top")));
        if (A==TEXT("idlebutton"))
        {
            ToggleIdle();
            return Mira && Mira->Enabled==(B==TEXT("on")) && !P.Playing;
        }
        if (A==TEXT("idleview"))
        {
            if (!Mira || !Mira->Enabled || P.Playing || P.Item!=B || !AdvanceView(.25f)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_IDLE_VIEW %s cloth=%d"), *P.Item,P.Parts[1].Raw.Num());
            return true;
        }
        if (A==TEXT("idlecheck")) return Mira && Mira->CheckIdle(*this);
        if (A==TEXT("loopcheck"))
        {
            const bool Loop=P.Loop;
            P.Seek(P.Current().Count-1);
            P.Loop=P.Playing=true;
            P.Advance(1./60.);
            P.Loop=Loop;
            P.Playing=false;
            return P.Frame==36;
        }
        if (A==TEXT("near")) {P.Display.Zoom=.9f; Delay=10; return true;}
        if (A==TEXT("checkzoom")) return FMath::IsNearlyEqual(float(P.Display.Zoom),.9f);
        if (A==TEXT("guard")) return Dirty() && !SaveOutfit() && !Switch(TEXT("T"),TEXT("W44"),true,false);
        if (A==TEXT("store")) return SaveOutfit();
        if (A==TEXT("restore")) return ReadOutfit();
        if (A==TEXT("observe")) {Observe(B); return true;}
        if (A==TEXT("reject")) return !ReadOutfit();
        if (A==TEXT("discard")) {CancelChanges(); return true;}
    }
    if (Reference && A==TEXT("pair") && Args.Num()==3)
    {
        Delay=16;
        return P.ChangePair(B,Args[2]);
    }
    if (Reference && A==TEXT("zoom"))
    {
        P.Display.Zoom=.065;
        P.Display.PanOffset=FVector(0,0,-12);
        Delay=14;
        return true;
    }
    if (A==TEXT("select"))
    {
        Selection=Pieces.IndexOfByPredicate([&](const auto& Q){return Q.Key==B;});
        return Selection>=0 || B==TEXT("all");
    }
    if (A==TEXT("preset") && Tile(B)>=0) Preset(B);
    else if (A==TEXT("color"))
    {
        Change([&](auto& S,const auto&){S.Color=FColor::FromHex(B);});
        Paint();
    }
    else if (A==TEXT("set") && Args.Num()==3)
    {
        const int32 Index=FCString::Atoi(*B);
        if (!Current().Edit.Values.IsValidIndex(Index)) return false;
        Change([&](auto& S,const auto&){S.Values[Index]=FCString::Atof(*Args[2]);});
    }
    else if (A==TEXT("reset")) Reset(B==TEXT("all"));
    else if (A==TEXT("save")) return Save();
    else if (A==TEXT("load")) return Restore();
    else if (A==TEXT("fit")) return Fit(B==TEXT("cold"));
    else if (A==TEXT("seek")) {P.Seek(FCString::Atoi(*B)); Delay=12;}
    else if (A==TEXT("heat")) {Direction=(Direction+2)%5-1; P.Shown=-1; Delay=6;}
    else if (A==TEXT("shot"))
    {
        if (!Reference) for (const auto& Piece:Pieces)
            UE_LOG(LogTemp,Display,TEXT("V94_PEAK %s %s %d %.3f %.3f %.3f"),*B,*Piece.Key,P.Frame-36,Piece.Peak[0],Piece.Peak[1],Piece.Peak[2]);
        FScreenshotRequest::RequestScreenshot(Root/(B+TEXT(".png")),true,false);
        Delay=8;
    }
    else return false;
    if (A==TEXT("color") || A==TEXT("preset")) Delay=12;
    return true;
}
}
#endif
