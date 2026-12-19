#include "SurfacePlayback.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/FileHelper.h"
#include "UnrealClient.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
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

bool FRecordedPart::Submit(FArchive& In,UProceduralMeshComponent& Mesh,int32 Id,bool Check)
{
    if (!ReadSurfaceData(In,Raw,Raw.Num())) return false;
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
    if (!Mesh.GetProcMeshSection(Id))
        Mesh.CreateMeshSection(Id,V,Indices,N,UV,Marks,Kind,{},{},Tangent,false);
    else
        Mesh.UpdateMeshSection(Id,V,N,UV,Marks,Kind,{},{},Tangent);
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

bool FSurfacePlayback::Load(const FString& Root)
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
        Clips.Add({Tokens[0],Tokens[1],Count,FCString::Atoi(*Tokens[3]),FCString::Atof(*Tokens[4]),Offset});
        Offset+=Count*Stride;
    }
    if (Offset!=Stream->TotalSize()) return false;
    Audit=FParse::Param(FCommandLine::Get(),TEXT("TRPSurfaceCheck"));
    FParse::Value(FCommandLine::Get(),TEXT("TRPSurfaceCapture="),Capture);
    auto* Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/TRPGenerated/M_SF7.M_SF7"));
    if (!Base) return false;
    Material=UMaterialInstanceDynamic::Create(Base,Display.Mesh);
    if (!Material) return false;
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
    return Draw();
}

void FSurfacePlayback::Seek(int32 Position)
{
    Clock=0;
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
    if (!Playing && Frame==Current().Count-1) Seek(0);
    Playing=!Playing;
}
void FSurfacePlayback::ToggleGrid()
{
    Grid=!Grid;
    Material->SetScalarParameterValue(TEXT("Grid"),Grid?1.f:0.f);
}
bool FSurfacePlayback::Draw()
{
    const int64 Position=Current().Offset+Frame*Stride;
    if (Shown==Position) return true;
    if (Stream->Tell()!=Position) Stream->Seek(Position);
    if (Stream->IsError()) return false;
    for (int32 I=0; I<2; ++I)
        if (!Parts[I].Submit(*Stream,*Display.Mesh,I,Audit)) return false;
    Shown=Position;
    return true;
}

void FSurfacePlayback::Camera(UWorld* World,bool Matching)
{
    int32 W=0,H=0;
    World->GetFirstPlayerController()->GetViewportSize(W,H);
    if (H<1 || W<1) return;
    const double Height=Matching?200.:205.*Display.Zoom;
    Display.PixelScale=Height/H;
    Display.Camera->GetCameraComponent()->SetOrthoWidth(Height*W/H);
    const FRotator Rot(-Display.Elevation,Display.Angle,0);
    const auto Right=FRotationMatrix(Rot).GetUnitAxis(EAxis::Y);
    const auto Origin=Display.Mesh->GetComponentLocation();
    const auto Focus=Origin+Display.PanOffset-Right*(Matching?0.:120*Height/H);
    Display.Camera->SetActorLocationAndRotation(Focus-Rot.Vector()*500,Rot);
}

void FSurfacePlayback::Advance(double Seconds)
{
    if (!Playing) return;
    Clock+=Seconds*60.;
    const int32 Steps=FMath::FloorToInt(Clock);
    Clock-=Steps;
    Frame+=Steps;
    if (Frame>=Current().Count)
    {
        if (Loop) Frame%=Current().Count;
        else Seek(Current().Count-1);
    }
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
    UE_LOG(LogTemp,Display,TEXT("TRP_SURFACE_CONTROLS_OK"));
    return true;
}

bool FSurfacePlayback::Tick(UWorld* World,float Seconds)
{
    // Automated shots use the same crop and object angles as reference.py.
    struct FShot {const TCHAR* Key; int32 Sample; const TCHAR* File;};
    static const FShot Shots[]={
        {TEXT("stand"),0,TEXT("stand")},{TEXT("walk"),60,TEXT("walk")},
        {TEXT("squat"),90,TEXT("squat")},{TEXT("squat"),180,TEXT("return")},
        {TEXT("stand"),0,TEXT("grid")},{TEXT("stand"),0,TEXT("panel")}
    };
    bool Matching=false;
    if (Audit)
    {
        if (!Draw()) return false;
        ++AuditFrame;
        if (++Frame>=Current().Count)
        {
            UE_LOG(LogTemp,Display,TEXT("TRP_SURFACE_CHECK %s frames=%d"),*Current().Key,Frame);
            if (Clip+1==Clips.Num())
            {
                if (!CheckPlayback()) return false;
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
        Matching=Shot<5;
        if (Warm==0)
        {
            const int32 Id=Clips.IndexOfByPredicate([&](const auto& C){return C.Key==S.Key;});
            if (Id<0 || S.Sample>=Clips[Id].Count) return false;
            Select(Id,false);
            Seek(S.Sample);
            Display.Mesh->SetWorldRotation(FRotator(0,Matching?-FMath::RadiansToDegrees(Current().Angle):0.,0));
            if (Grid!=(Shot==4)) ToggleGrid();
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
    else Advance(Seconds);
    Camera(World,Matching);
    return Draw();
}
}
