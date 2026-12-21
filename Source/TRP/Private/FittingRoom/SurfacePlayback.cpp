#include "SurfacePlayback.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/FileHelper.h"
#include "UnrealClient.h"
#include "RHI.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#include "FabricLab.h"
#endif

namespace TRPRoom
{
template<typename T> static bool ReadSurfaceData(FArchive& In, TArray<T>& Values, int32 N)
{
    const int64 Bytes=int64(N)*sizeof(T);
    if (Bytes<=0 || Bytes>In.TotalSize()-In.Tell()) return false;
    Values.SetNumUninitialized(N);
    In.Serialize(Values.GetData(),Bytes);
    return !In.IsError();
}

bool FRecordedPart::Load(FArchive& In,int32 Id)
{
    int32 Count[3]={};
    In.Serialize(Count,sizeof(Count));
    const int32 Points=Count[0], Render=Count[1], Corners=Count[2];
#if WITH_EDITOR
    // A V09.5 track may contain just the unloaded skin, without a placeholder garment.
    if (Id==1 && Points==0 && Render==0 && Corners==0 && !In.IsError() &&
        FParse::Param(FCommandLine::Get(),TEXT("TRPBareTracks"))) return true;
#endif
    if (In.IsError() || Points<3 || Points>200000 || Render<Points || Render>400000 ||
        Corners<3 || Corners>1500000 || Corners%3 || !ReadSurfaceData(In,Weld,Render) ||
        !ReadSurfaceData(In,Indices,Corners) || !ReadSurfaceData(In,RestUV,Render) ||
        !ReadSurfaceData(In,Pattern,Render)) return false;
    for (int32 I:Indices) if (!Weld.IsValidIndex(I)) return false;
    Raw.SetNumUninitialized(Points);
    WeldedN.SetNumUninitialized(Points);
    V.SetNumUninitialized(Render);
    N.SetNumUninitialized(Render);
    Tangent.SetNum(Render);
    for (int32 I=0; I<Render; ++I)
    {
        if (!Raw.IsValidIndex(Weld[I]) || RestUV[I].ContainsNaN() || Pattern[I].ContainsNaN()) return false;
        UV.Add(FVector2D(RestUV[I]));
        Marks.Add(FVector2D(Pattern[I]));
        Kind.Emplace(Id,0);
    }
    return true;
}

bool FRecordedPart::Submit(UProceduralMeshComponent& Mesh,int32 Id,bool Check)
{
    for (int32 I=0; I<V.Num(); ++I)
    {
        const auto& P=Raw[Weld[I]];
        if (P.ContainsNaN()) return false;
        // Blender right-handed Z-up metres to UE X forward, Y right, Z up cm.
        V[I]=FVector(P.Y,P.X,P.Z)*100.;
    }
    FMemory::Memzero(WeldedN.GetData(),WeldedN.Num()*sizeof(FVector));
    for (int32 I=0; I<Indices.Num(); I+=3)
    {
        const int32 A=Indices[I], B=Indices[I+1], C=Indices[I+2];
        const FVector Face=(V[C]-V[A])^(V[B]-V[A]);
        WeldedN[Weld[A]]+=Face;
        WeldedN[Weld[B]]+=Face;
        WeldedN[Weld[C]]+=Face;
    }
    for (FVector& Normal:WeldedN) Normal=Normal.GetSafeNormal(1.e-18,FVector::UpVector);
    for (int32 I=0; I<N.Num(); ++I)
    {
        N[I]=WeldedN[Weld[I]];
        const auto Axis=FMath::Abs(N[I].Z)>.98?FVector::RightVector:FVector::UpVector;
        Tangent[I].TangentX=(Axis^N[I]).GetSafeNormal();
    }
    if (Id==INDEX_NONE) return true; // V09.4 splits the welded normals into material sections below.
    if (!Mesh.GetProcMeshSection(Id))
        Mesh.CreateMeshSection(Id,V,Indices,N,UV,Marks,Kind,{},Colors,Tangent,false);
    else
        Mesh.UpdateMeshSection(Id,V,N,UV,Marks,Kind,{},Colors,Tangent);
    if (!Check) return true;
    const auto* Section=Mesh.GetProcMeshSection(Id);
    if (!Section || Section->ProcVertexBuffer.Num()!=V.Num() || Section->ProcIndexBuffer.Num()!=Indices.Num()) return false;
    for (int32 I=0; I<V.Num(); ++I)
    {
        const auto& Vertex=Section->ProcVertexBuffer[I];
        const auto& P=Vertex.Position;
        if (FVector3f(P.Y*.01,P.X*.01,P.Z*.01)!=Raw[Weld[I]] ||
            Vertex.UV0!=UV[I] || Vertex.UV1!=Marks[I] || Vertex.UV2!=Kind[I] ||
            Vertex.Normal!=N[I] || !Vertex.Normal.IsNormalized()) return false;
    }
    for (int32 I=0; I<Indices.Num(); ++I)
        if (Section->ProcIndexBuffer[I]!=uint32(Indices[I])) return false;
    return true;
}

bool FSurfacePlayback::ReadTrack(const FString& Root)
{
    Stream.Reset(IFileManager::Get().CreateFileReader(*(Root/TEXT("sf7.bin"))));
    TArray<FString> Lines, Tokens;
    if (!Stream || !FFileHelper::LoadFileToStringArray(Lines,*(Root/TEXT("clips.txt"))) || Lines.Num()<2 ||
        Lines[0].ParseIntoArray(Tokens,TEXT("|"),false)!=4) return false;
    Body=Tokens[0]; Item=Tokens[1]; Title=Tokens[2]; Size=Tokens[3];
    int32 Meta[4]={};
    Stream->Serialize(Meta,sizeof(Meta));
    if (Stream->IsError() || Meta[0]!=0x31504653 || Meta[1]!=1 || Meta[2]!=60 || Meta[3]!=Lines.Num()-1 ||
        !Parts[0].Load(*Stream,0) || !Parts[1].Load(*Stream,1)) return false;
    Stride=(Parts[0].Raw.Num()+Parts[1].Raw.Num())*sizeof(FVector3f);
    int64 Offset=Stream->Tell();
    for (int I=1; I<Lines.Num(); ++I)
    {
        if (Lines[I].ParseIntoArray(Tokens,TEXT("|"),false)!=5) return false;
        const int32 Count=FCString::Atoi(*Tokens[2]);
        if (Count<1 || Count>10000 || Count*Stride>Stream->TotalSize()-Offset) return false;
        // SF7 source frame numbering restarts after each independently fitted block.
        const int32 First=FCString::Atoi(*Tokens[3]);
        const int32 Block=Clips.IsEmpty()?0:Clips.Last().Block+int32(First<Clips.Last().SourceFrame+Clips.Last().Count);
        Clips.Add({Tokens[0],Tokens[1],Count,First,FCString::Atof(*Tokens[4]),Offset,Block});
        Offset+=Count*Stride;
    }
    if (Offset!=Stream->TotalSize()) return false;
    if (IFileManager::Get().FileExists(*(Root/TEXT("support.bin"))))
    {
        Hybrid=MakeUnique<FSurfaceChaos>();
        if (!Hybrid->Load(Root,Parts[1].Raw.Num(),Parts[0].Raw.Num())) return false;
        for (int32 I=0;I<Parts[1].Weld.Num();++I)
        {
            const int32 Id=Parts[1].Weld[I];
            Parts[1].Kind[I].Y=Hybrid->Pinned[Id]?0.:(Hybrid->Weight[Id]<1.f?1.:2.);
        }
    }
    const FString Note=Root/TEXT("fit.txt");
    if (IFileManager::Get().FileExists(*Note))
    {
        if (Hybrid || !FFileHelper::LoadFileToString(FitNote,*Note)) return false;
        FitNote.TrimStartAndEndInline();
    }
    const FString Tint=Root/TEXT("color.txt");
    if (IFileManager::Get().FileExists(*Tint))
    {
        FString Text;
        TArray<FString> RGB;
        if (!FFileHelper::LoadFileToString(Text,*Tint) ||
            Text.TrimStartAndEnd().ParseIntoArray(RGB,TEXT("|"),false)!=3) return false;
        for (int32 I=0; I<3; ++I)
            if (!LexTryParseString(Color.Component(I),*RGB[I]) || !(Color.Component(I)>=0 && Color.Component(I)<=1)) return false;
    }
    return true;
}

bool FSurfacePlayback::ChangePair(const FString& Figure,const FString& Key)
{
    const int32 Index=BodyKeys.IndexOfByKey(Figure);
    if (!Items.Contains(Key) || (!BodyKeys.IsEmpty() && Index==INDEX_NONE)) return false;
    const FString Root=BodyKeys.IsEmpty()?WardrobeRoot:MatrixRoot/Figure;
    const FString Expected=BodyKeys.IsEmpty()?Body:BodyNames[Index];
    // Validate the replacement before releasing the current stream or its Chaos history.
    FSurfacePlayback Next(Display);
    if (!Next.ReadTrack(Root/Key) || Next.Item!=Key || Next.Body!=Expected ||
        Next.Size!=Size || Next.Clips.Num()!=Clips.Num()) return false;
    for (int32 I=0;I<Clips.Num();++I)
        if (Next.Clips[I].Key!=Clips[I].Key || Next.Clips[I].Count!=Clips[I].Count ||
            Next.Clips[I].SourceFrame!=Clips[I].SourceFrame) return false;
    SuspendMotion();
    Stream=MoveTemp(Next.Stream);
    Hybrid=MoveTemp(Next.Hybrid);
    for (int32 I=0;I<2;++I) Parts[I]=MoveTemp(Next.Parts[I]);
    Clips=MoveTemp(Next.Clips);
    WardrobeRoot=Root;
    BodyKey=Figure;
    Body=Next.Body;
    FitNote=Next.FitNote;
    Item=Next.Item;
    Title=Next.Title;
    Stride=Next.Stride;
    Color=Next.Color;
    Material->SetVectorParameterValue(TEXT("ClothColor"),Color);
#if WITH_EDITOR
    if (Fabric && Fabric->Reference && !Fabric->LoadPieces()) return false;
#endif
    ReplaceMesh=true;
    if (!Hybrid && Zones) ToggleZones();
    SetMode(PreferredMode);
    Seek(Frame);
    return Live?PrepareView():Draw();
}

bool FSurfacePlayback::Load(const FString& Root)
{
    const double Begin=FPlatformTime::Seconds();
    FString Path=Root;
    const FString Figures=Root/TEXT("bodies.txt");
    if (IFileManager::Get().FileExists(*Figures))
    {
        MatrixRoot=Root;
        TArray<FString> Entries;
        if (!FFileHelper::LoadFileToStringArray(Entries,*Figures) || Entries.IsEmpty()) return false;
        for (const auto& Entry:Entries)
        {
            FString Key,Label;
            if (!Entry.Split(TEXT("|"),&Key,&Label) || Key.IsEmpty() || Label.IsEmpty() ||
                BodyKeys.Contains(Key) || BodyNames.Contains(Label) ||
                !Key.Equals(FPaths::GetCleanFilename(Key)) || Key.Contains(TEXT(".."))) return false;
            BodyKeys.Add(Key);
            BodyNames.Add(Label);
        }
        if (!FParse::Value(FCommandLine::Get(),TEXT("TRPBody="),BodyKey)) BodyKey=BodyKeys[0];
        if (!BodyKeys.Contains(BodyKey)) return false;
        Path=Root/BodyKey;
    }
    const FString Catalog=Path/TEXT("wardrobe.txt");
    if (IFileManager::Get().FileExists(*Catalog))
    {
        WardrobeRoot=Path;
        TArray<FString> Rows;
        if (!FFileHelper::LoadFileToStringArray(Rows,*Catalog) || Rows.IsEmpty()) return false;
        for (const FString& Key:BodyKeys)
        {
            TArray<FString> Other;
            if (!FFileHelper::LoadFileToStringArray(Other,*(Root/Key/TEXT("wardrobe.txt"))) || Other!=Rows) return false;
        }
        for (const auto& Row:Rows)
        {
            FString Key,Label;
            if (!Row.Split(TEXT("|"),&Key,&Label) || Key.IsEmpty() || Label.IsEmpty() || Items.Contains(Key) ||
                !Key.Equals(FPaths::GetCleanFilename(Key)) || Key.Contains(TEXT(".."))) return false;
            Items.Add(Key);
            Titles.Add(Label);
        }
        FString Requested=Items[0];
        FString Arg;
        if (FParse::Value(FCommandLine::Get(),TEXT("TRPGarment="),Arg)) Requested=Arg;
        if (!Items.Contains(Requested)) return false;
        Path=WardrobeRoot/Requested;
        if (!ReadTrack(Path) || Item!=Requested) return false;
    }
    else if (!BodyKeys.IsEmpty() || !ReadTrack(Path)) return false;
    if (!BodyKeys.IsEmpty() && Body!=BodyNames[BodyKeys.IndexOfByKey(BodyKey)]) return false;
    Audit=FParse::Param(FCommandLine::Get(),TEXT("TRPSurfaceCheck"));
    FParse::Value(FCommandLine::Get(),TEXT("TRPSurfaceCapture="),Capture);
    FParse::Value(FCommandLine::Get(),TEXT("TRPStudioProfile="),ProfileDir);
    Live=!Audit && Capture.IsEmpty() && ProfileDir.IsEmpty();
    FString Choice;
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPSkirt="),Choice))
    {
        if (!Hybrid && !Live) return false;
        if (Choice==TEXT("sharp")) Mode=1;
        else if (Choice==TEXT("blend")) Mode=2;
        else if (Choice==TEXT("freeze")) Mode=3;
        else return false;
    }
    SetMode(Mode);
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPSkirtExport="),ExportDir) && !Audit) return false;
    auto* Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/TRPGenerated/M_SF7.M_SF7"));
    if (!Base) return false;
    Material=UMaterialInstanceDynamic::Create(Base,Display.Mesh);
    if (!Material) return false;
    Material->SetVectorParameterValue(TEXT("ClothColor"),Color);
    Display.Mesh->SetMaterial(0,Material);
    Display.Mesh->SetMaterial(1,Material);
    Display.Mesh->SetCastShadow(false);
    auto* Lens=Display.Camera->GetCameraComponent();
    Lens->SetProjectionMode(ECameraProjectionMode::Orthographic);
    Lens->SetAutoCalculateOrthoPlanes(false);
    Lens->SetOrthoNearClipPlane(1);
    Lens->SetOrthoFarClipPlane(1800);
    FString Requested;
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPAnimation="),Requested))
    {
        int32 Index=Clips.IndexOfByPredicate([&](const auto& C){return C.Key==Requested;});
        if (Index<0) return false;
        Select(Index,true);
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_SURFACE_READY %s %s clips=%d points=%d+%d"),*Body,*Item,Clips.Num(),
        Parts[0].Raw.Num(),Parts[1].Raw.Num());
#if WITH_EDITOR
    FString Lab;
    if (FParse::Value(FCommandLine::Get(),TEXT("TRPFabricLab="),Lab))
    {
        Fabric=MakeShared<FFabricLab>(*this);
        if (!Live || (Items.IsEmpty() && (!Hybrid || Mode)) || !Fabric->Load(Lab)) return false;
    }
#endif
    if (!Draw()) return false;
    LoadMs=(FPlatformTime::Seconds()-Begin)*1000.;
    return true;
}

void FSurfacePlayback::Seek(int32 Position)
{
    Clock=0;
    Reverse=false;
    Playing=false;
    Frame=FMath::Clamp(Position,0,Current().Count-1);
}
void FSurfacePlayback::Select(int32 Index,bool Play)
{
    Clip=Index;
    Seek(0);
    Playing=Play;
}
void FSurfacePlayback::Toggle()
{
#if WITH_EDITOR
    if (!Playing && Fabric) Fabric->StopIdle();
#endif
    if (!Playing && Frame==Current().Count-1 && !PingPong) Seek(0);
    Playing=!Playing;
}
void FSurfacePlayback::ToggleGrid()
{
    Shown=-1;
    Zones=false;
    Grid=!Grid;
    Material->SetScalarParameterValue(TEXT("Grid"),Grid?1.f:0.f);
}
void FSurfacePlayback::ToggleZones()
{
    Shown=-1;
    Grid=false;
    Zones=Hybrid && !Zones;
    Material->SetScalarParameterValue(TEXT("Grid"),Zones?2.f:0.f);
}

// A cold Chaos restart can diverge on the same pose. Keep the actual solver, including
// velocities, alongside its cloth samples. Never retain another pair's skin stream.
void FSurfacePlayback::SuspendMotion()
{
    if ((!Live && !Profile) || !Hybrid || Mode==3 || Hybrid->Clip==INDEX_NONE || !Hybrid->Active) return;
    if (Recent.Num()>=12) Recent.RemoveAt(0);
    Recent.Add({BodyKey,Item,Hybrid->Clip,Hybrid->Ready,MoveTemp(Hybrid->Cache),MoveTemp(Hybrid->Active)});
    Hybrid->Clip=INDEX_NONE;
    Hybrid->Ready=0;
}

void FSurfacePlayback::ResumeMotion()
{
    if ((!Live && !Profile) || Mode==3 || Hybrid->Clip==Clip) return;
    const int32 Id=Recent.IndexOfByPredicate([this](const FResume& H){
        return H.Motion==Clip && H.Figure==BodyKey && H.Garment==Item;
    });
    if (Id==INDEX_NONE)
    {
        SuspendMotion();
        return;
    }
    auto H=MoveTemp(Recent[Id]);
    Recent.RemoveAt(Id);
    SuspendMotion();
    Hybrid->Clip=H.Motion;
    Hybrid->Ready=H.Ready;
    Hybrid->Cache=MoveTemp(H.Cache);
    Hybrid->Active=MoveTemp(H.Active);
}

bool FSurfacePlayback::PrepareView()
{
    // Integrate a distant seek over multiple viewport ticks. Never show a mixed pose.
    Pending=false;
    if (Mode)
    {
        ResumeMotion();
        const int32 Next=Hybrid->Clip==Clip?Hybrid->Ready:0;
        if (Frame>Next)
        {
            Pending=true;
            return Hybrid->Prepare(*this,Next);
        }
    }
    return Draw();
}

bool FSurfacePlayback::Draw()
{
    const int64 Position=Current().Offset+Frame*Stride;
    if (Shown==Position) return true;
    if (Stream->Tell()!=Position) Stream->Seek(Position);
    if (Stream->IsError()) return false;
    for (auto& Part:Parts)
        if (Part.Raw.Num() && !ReadSurfaceData(*Stream,Part.Raw,Part.Raw.Num())) return false;
    LastSolveMs=0.;
    if (Mode)
    {
        const double Start=FPlatformTime::Seconds();
        ResumeMotion();
        if (!Hybrid->Apply(*this)) return false;
        LastSolveMs=(FPlatformTime::Seconds()-Start)*1000.;
    }
    if (ReplaceMesh)
    {
        Display.Mesh->ClearAllMeshSections();
        ReplaceMesh=false;
    }
#if WITH_EDITOR
    if (Fabric)
    {
        if (!Fabric->Submit()) return false;
        Shown=Position;
        return true;
    }
#endif
    for (int32 I=0; I<2; ++I)
        if (!Parts[I].Submit(*Display.Mesh,I,Audit)) return false;
    Shown=Position;
    return true;
}

void FSurfacePlayback::Camera(UWorld* World,bool Matching)
{
    int32 W=0,H=0;
    World->GetFirstPlayerController()->GetViewportSize(W,H);
    if (H<1 || W<1) return;
    // One scale for the three figures, with clearance for the tallest raised hands.
    const double Height=BodyKeys.IsEmpty()?(Matching?200.:205.*Display.Zoom):(Matching?266.:270.*Display.Zoom);
    Display.PixelScale=Height/H;
    Display.Camera->GetCameraComponent()->SetOrthoWidth(Height*W/H);
    const FRotator Rot(-Display.Elevation,Display.Angle,0);
    const auto Right=FRotationMatrix(Rot).GetUnitAxis(EAxis::Y);
    const auto Origin=Display.Mesh->GetComponentLocation();
    const auto Focus=Origin+FVector(0.,0.,BodyKeys.IsEmpty()?0.:2.)+Display.PanOffset-Right*(Matching?0.:120*Height/H);
    Display.Camera->SetActorLocationAndRotation(Focus-Rot.Vector()*500,Rot);
}

void FSurfacePlayback::Advance(double Seconds)
{
    if (!Playing) return;
    Clock+=Seconds*60.;
    // An exact frame seek can round down in seconds (123 / 60 * 60 < 123).
    // Snap arithmetic noise only. Preserve fractional time across ordinary ticks.
    const double Nearest=FMath::RoundToDouble(Clock);
    if (FMath::Abs(Clock-Nearest)<1.e-10) Clock=Nearest;
    const int32 Steps=FMath::FloorToInt(Clock);
    Clock-=Steps;
    if (PingPong && Current().Count>1)
    {
        // Only the presentation clock reverses. The solver never receives a negative step.
        const int32 End=Current().Count-1;
        const int32 Phase=((Reverse?2*End-Frame:Frame)+Steps)%(2*End);
        Reverse=Phase>=End;
        Frame=Reverse?2*End-Phase:Phase;
        return;
    }
    Frame+=Steps;
    if (Frame>=Current().Count)
    {
#if WITH_EDITOR
        if (Loop && Fabric && Fabric->Shared) Frame=36+(Frame-36)%(Current().Count-36);
        else
#endif
        if (Loop) Frame%=Current().Count;
        else Seek(Current().Count-1);
    }
}

bool FSurfacePlayback::CheckWardrobe()
{
    if (Items.IsEmpty()) return true;
    const FString Original=Item, OriginalBody=BodyKey;
    Select(1,false);
    Seek(10);
    SetMode(0);
    if (!Draw()) return false;
    const auto Skin=Parts[0].Raw, Cloth=Parts[1].Raw;
    SetMode(2);
    const int32 Count=FMath::Max(1,BodyKeys.Num());
    for (int32 I=0;I<Count;++I)
    {
        const auto& Figure=BodyKeys.IsEmpty()?OriginalBody:BodyKeys[I];
        for (const auto& Key:Items)
        {
            if (!ChangePair(Figure,Key) || Clip!=1 || Frame!=10 || Playing || Mode!=(Hybrid?2:0)) return false;
            const auto Loaded=Parts[0].Raw;
            SetMode(0);
            if (!Draw() || Loaded!=Parts[0].Raw) return false;
            SetMode(2);
        }
    }
    SetMode(0);
    if (!ChangePair(OriginalBody,Original) || Skin!=Parts[0].Raw || Cloth!=Parts[1].Raw) return false;
    if (!BodyKeys.IsEmpty()) UE_LOG(LogTemp,Display,TEXT("TRP_MATRIX_SWITCH_OK %d"),Count*Items.Num());
    UE_LOG(LogTemp,Display,TEXT("TRP_WARDROBE_SWITCH_OK %d"),Items.Num());
    return true;
}

bool FSurfacePlayback::CheckPlayback()
{
    Select(0,false);
    for (int32 I=Clips.Num()-1; I>=0; --I)
    {
        Select(I,true);
        Advance(.25);
        if (!Playing || Frame!=15 || !Draw()) return false;
        Toggle();
        Advance(.25);
        if (Playing || Frame!=15) return false;
        Seek(Current().Count-2);
        Toggle();
        Advance(.05);
        if (Playing || Frame!=Current().Count-1 || !Draw()) return false;
        Toggle();
        if (!Playing || Frame!=0 || !Draw()) return false;
        Loop=true;
        Advance(double(Current().Count+2)/60.);
        if (!Playing || Frame!=2 || !Draw()) return false;
        Loop=false;
        Seek(Frame-1);
        if (Playing || Frame!=1 || !Draw()) return false;
    }
    if (Hybrid)
    {
        Select(0,false);
        Seek(10);
        if (!Draw()) return false;
        const auto Skin=Parts[0].Raw, Reference=Parts[1].Raw;
        SetMode(2);
        if (!Draw() || Skin!=Parts[0].Raw || Reference==Parts[1].Raw) return false;
        const auto Sim=Parts[1].Raw;
        SetMode(1);
        if (!Draw() || Skin!=Parts[0].Raw || Sim==Parts[1].Raw) return false;
        SetMode(0);
        if (!Draw() || Parts[1].Raw!=Reference) return false;
        SetMode(2);
        Seek(3);
        if (!Draw()) return false;
        Seek(10);
        if (!Draw() || Skin!=Parts[0].Raw || Sim!=Parts[1].Raw) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_SKIRT_SWITCH_OK"));
    }
    if (!CheckWardrobe()) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_SURFACE_CONTROLS_OK"));
    return true;
}

bool FSurfacePlayback::Tick(UWorld* World,float Seconds)
{
#if WITH_EDITOR
    if (Fabric && (!Fabric->Reference || Fabric->Testing)) return Fabric->Tick(World,Seconds);
    if (!ProfileDir.IsEmpty() && FParse::Param(FCommandLine::Get(),TEXT("TRPFreeStudy")))
    {
        extern bool TickFreeStudy(FSurfacePlayback&,UWorld*);
        return TickFreeStudy(*this,World);
    }
#endif
    if (!ProfileDir.IsEmpty()) return Measure(World);
    // Automated shots use the same crop and object angles as reference.py.
    struct FShot {const TCHAR* Key; int32 Sample; const TCHAR* File; bool ShowGrid=false;};
    static const FShot Shots[]={
        {TEXT("stand"),0,TEXT("stand")},{TEXT("walk"),60,TEXT("walk")},
        {TEXT("squat"),90,TEXT("squat")},{TEXT("squat"),180,TEXT("return")},
        {TEXT("stand"),60,TEXT("settled")},{TEXT("sit"),84,TEXT("seat")},
        {TEXT("rapid_squats"),33,TEXT("fast")},{TEXT("rapid_squats"),105,TEXT("fold")},
        {TEXT("reversals"),111,TEXT("spin")},
        {TEXT("arms_up"),90,TEXT("arms")},{TEXT("bend_arms"),90,TEXT("bend")},
        {TEXT("squat"),90,TEXT("grid_squat"),true},
        {TEXT("stand"),0,TEXT("grid"),true},{TEXT("stand"),0,TEXT("panel")}
    };
    bool Matching=false;
    if (Audit)
    {
        if (!Draw()) return false;
        if (!ExportDir.IsEmpty())
        {
            if (!Frame) TrackOut.Reset(IFileManager::Get().CreateFileWriter(*(ExportDir/(Current().Key+TEXT(".bin")))));
            if (!TrackOut) return false;
            TrackOut->Serialize(Parts[1].Raw.GetData(),Parts[1].Raw.Num()*sizeof(FVector3f));
            if (TrackOut->IsError() || (Frame+1==Current().Count && !TrackOut->Close())) return false;
        }
        ++AuditFrame;
        if (++Frame>=Current().Count)
        {
            UE_LOG(LogTemp,Display,TEXT("TRP_SURFACE_CHECK %s frames=%d"),*Current().Key,Frame);
            if (Clip+1==Clips.Num())
            {
                if (!Mode)
                {
                    ExportDir.Reset();
                    if (!CheckPlayback()) return false;
                }
                UE_LOG(LogTemp,Display,TEXT("TRP_SURFACE_VERIFIED %d"),AuditFrame);
                FPlatformMisc::RequestExit(false);
            }
            else Select(Clip+1,false);
        }
        return true;
    }
    if (!Capture.IsEmpty())
    {
        if (Shot==UE_ARRAY_COUNT(Shots))
        {
            if (++Warm>5) { UE_LOG(LogTemp,Display,TEXT("TRP_SURFACE_CAPTURED")); FPlatformMisc::RequestExit(false); }
            return true;
        }
        const auto& S=Shots[Shot];
        Matching=Shot<UE_ARRAY_COUNT(Shots)-1;
        if (Warm==0)
        {
            const int32 Id=Clips.IndexOfByPredicate([&](const auto& C){return C.Key==S.Key;});
            if (Id<0 || S.Sample>=Clips[Id].Count) return false;
            Select(Id,false);
            Seek(S.Sample);
            Display.Mesh->SetWorldRotation(FRotator(0,Matching?-FMath::RadiansToDegrees(Current().Angle):0.,0));
            if (Grid!=S.ShowGrid) ToggleGrid();
        }
#if WITH_EDITOR
        // A fixed delay alone captures the default checkerboard on a cold shader cache.
        if (GShaderCompilingManager && GShaderCompilingManager->IsCompiling())
        {
            Warm=0;
            Camera(World,Matching);
            return Draw();
        }
#endif
        ++Warm;
        if (Warm==(Shot==0?60:10))
        {
            FScreenshotRequest::RequestScreenshot(Capture/(FString(S.File)+TEXT(".png")),!Matching,false);
            Warm=0; ++Shot;
        }
    }
    // Bound catch-up on a slow real-time solve. Samples are still integrated at 60 Hz.
    else
    {
        const double Now=FPlatformTime::Seconds();
        if (LastTick>0) FrameMs=FMath::Lerp(FrameMs,(Now-LastTick)*1000.,.08);
        LastTick=Now;
        GpuMs=FMath::Lerp(GpuMs,double(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles())),.08);
        // Do not skip the requested start, or try to catch up while a seek is preparing.
        if (!Pending && Shown==Current().Offset+Frame*Stride)
            Advance(Speed*(Mode?FMath::Min(Seconds,2.f/60.f):Seconds));
        Camera(World,false);
        return PrepareView();
    }
    Camera(World,Matching);
    return Draw();
}
}
