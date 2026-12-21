#if WITH_EDITOR
#include "Mira.h"
#include "Animation/AnimSequence.h"
#include "Animation/MorphTarget.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Materials/MaterialInterface.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkinWeightVertexBuffer.h"

namespace TRPRoom
{
bool FMira::FBody::Load(const FString& Path, int32 FaceCount)
{
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*Path));
    if (!In) return false;
    int32 Code = 0, Points = 0;
    *In << Code << Points << Count << Ring;
    if (Code != 0x3241524d || Points != 68558 || Count < 1 || Ring != 180 ||
        !Mesh.Load(*In, 0) || Count > Mesh.Raw.Num()-Ring) return false;
    const int32 N = Mesh.Raw.Num()-Count;
    In->Serialize(Anchors, sizeof(Anchors));
    In->Serialize(Rest, sizeof(Rest));
    *In << Scale << Shift;
    auto Read = [&In](auto& Values, int32 Num)
    {
        Values.SetNumUninitialized(Num);
        In->Serialize(Values.GetData(), Num * sizeof(Values[0]));
    };
    Read(Source, Count);
    Read(Blend, Count);
    Read(Nearest, Count);
    Read(Follow, Count);
    Read(Neutral, Mesh.Raw.Num());
    Read(Cut, N);
    Read(Fraction, N);
    TArray<FVector2f> FaceUV;
    Read(FaceUV,Mesh.Kind.Num());
    if (In->IsError() || !In->AtEnd()) return false;
    for (int32 I=0; I<FaceUV.Num(); ++I)
    {
        if (FaceUV[I].ContainsNaN()) return false;
        Mesh.Kind[I] = FVector2D(FaceUV[I]);
    }
    if (!(Scale > 0) || Shift.ContainsNaN()) return false;
    for (int32 I : Anchors) if (I<0 || I>=Points) return false;
    auto Valid = [](FIntPoint P, int32 Limit){ return P.X>=0 && P.Y>=0 && P.X<Limit && P.Y<Limit; };
    for (int32 I=0; I<Count; ++I)
        if (!Valid(Source[I],Points) || Nearest[I]<0 || Nearest[I]>=Ring) return false;
    for (auto Pair : Cut) if (!Valid(Pair,FaceCount)) return false;
    return true;
}

FMira::~FMira()
{
    if (Face.IsValid() && Face->IsRegistered()) Face->UnregisterComponent();
}

bool FMira::Init(const FString& Root, UWorld* World)
{
    Material.Reset(LoadObject<UMaterialInterface>(nullptr,
        TEXT("/Game/TRPGenerated/MetaHuman/Anny/M_AnnyMira.M_AnnyMira")));
    auto* Asset = LoadObject<USkeletalMesh>(nullptr,
        TEXT("/Game/TRPGenerated/MetaHuman/FullRig/MHC_Mira25_Head.MHC_Mira25_Head"));
    if (!Material || !Asset || !Asset->GetResourceForRendering()) return false;
    const auto& LOD = Asset->GetResourceForRendering()->LODRenderData[0];
    if (LOD.GetNumVertices()!=34657 || !Asset->GetPostProcessAnimBlueprint()) return false;
    for (const TCHAR* Key : {TEXT("B"), TEXT("S"), TEXT("T")})
        if (!Bodies.Add(FString(TEXT("Anny "))+Key).Load(Root/FString::Printf(TEXT("Anny_%s.bin"),Key), LOD.GetNumVertices()))
            return false;

    // Только источник позы. Видимая сетка имеет общий с телом край.
    Face.Reset(NewObject<USkeletalMeshComponent>());
    Face->SetSkeletalMeshAsset(Asset);
    Face->SetForcedLOD(1);
    Face->SetVisibility(false);
    Face->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    Face->RegisterComponentWithWorld(World);
    Face->SetComponentTickEnabled(false);
    auto* Weights = Face->GetSkinWeightBuffer(0);
    if (!Weights) return false;
    for (const auto& Section : LOD.RenderSections)
    {
        if (Section.BaseVertexIndex != uint32(Rest.Num())) return false;
        for (uint32 I=0; I<Section.NumVertices; ++I)
        {
            const uint32 V = Section.BaseVertexIndex + I;
            Rest.Add(LOD.StaticVertexBuffers.PositionVertexBuffer.VertexPosition(V));
            Offsets.Add(Influences.Num());
            uint32 Start, Num;
            Weights->GetVertexInfluenceOffsetCount(V, Start, Num);
            for (uint32 J=0; J<Num; ++J)
            {
                const uint16 Weight = Weights->GetBoneWeight(V,J);
                if (Weight) Influences.Add({Section.BoneMap[Weights->GetBoneIndex(V,J)], Weight / 65535.f});
            }
        }
    }
    Offsets.Add(Influences.Num());
    Animated = Rest;
    UE_LOG(LogTemp, Display, TEXT("TRP_MIRA_READY points=%d idle=off"), Rest.Num());
    return Rest.Num()==34657;
}

void FMira::Toggle()
{
    if (!Enabled)
    {
        auto* Clip = LoadObject<UAnimSequence>(nullptr,
            TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Technical_Loops/Idle/mhc_mh001_fmn_f_idle"));
        if (!Clip || Face->GetSkeletalMeshAsset()->GetSkeleton()!=Clip->GetSkeleton())
        {
            UE_LOG(LogTemp,Error,TEXT("TRP_MIRA_IDLE_UNAVAILABLE"));
            return;
        }
        Face->PlayAnimation(Clip,true);
        Face->SetComponentTickEnabled(false);
        if (!Face->GetPostProcessInstance()) { Face->Stop(); return; }
    }
    else
    {
        Face->Stop();
        Animated = Rest;
    }
    Enabled = !Enabled;
    Changed = true;
}

bool FMira::Advance(float Seconds)
{
    if (!Enabled) return Changed;
    Face->TickAnimation(Seconds,false);
    Face->RefreshBoneTransforms();
    Face->CacheRefToLocalMatrices(Matrices);
    // Сначала индивидуальные коррекции DNA, затем линейный скиннинг LOD0.
    Morphed = Rest;
    for (const auto& Pair : Face->ActiveMorphTargets)
    {
        const float Weight = Face->MorphTargetWeights[Pair.Value];
        if (Weight == 0.f) continue;
        for (const auto& D : Pair.Key->GetMorphTargetDeltas(0))
            Morphed[D.SourceIdx] += D.PositionDelta * Weight;
    }
    for (int32 I=0; I<Animated.Num(); ++I)
    {
        FVector3f X(0);
        for (int32 J=Offsets[I]; J<Offsets[I+1]; ++J)
        {
            const auto W = Influences[J];
            X += FVector3f(Matrices[W.Joint].TransformPosition(Morphed[I])) * W.Weight;
        }
        Animated[I] = X;
    }
    return true;
}

bool FMira::Submit(FSurfacePlayback& P, bool Check)
{
    auto* Body = Bodies.Find(P.Body);
    const auto& Raw = P.Parts[0].Raw;
    if (!Body || Raw.Num()!=68558) return false;
    auto& B = *Body;
    auto& Points = B.Mesh.Raw;
    // Переносим поворот черепа из того же кадра, включая наклон и присед.
    auto Frame = [](FVector3f A, FVector3f D, FVector3f Top)
    {
        const FVector3f O = (A+D)*.5f;
        return FTransform3f(FRotationMatrix44f::MakeFromXZ(D-A,Top-O).ToQuat(),O);
    };
    const auto Ref = Frame(B.Rest[0]*.01f,B.Rest[1]*.01f,B.Rest[2]*.01f);
    const auto Pose = Frame(Raw[B.Anchors[0]],Raw[B.Anchors[1]],Raw[B.Anchors[2]]);
    const auto Motion = Ref.Inverse()*Pose;
    RingDelta.SetNumUninitialized(B.Ring);
    for (int32 I=0; I<B.Cut.Num(); ++I)
    {
        const auto Pair = B.Cut[I];
        const FVector3f V = FMath::Lerp(Animated[Pair.X],Animated[Pair.Y],B.Fraction[I]);
        const FVector3f Local = (FVector3f(V.X,-V.Y,V.Z)*B.Scale+B.Shift)*.01f;
        Points[B.Count+I] = Motion.TransformPosition(Local);
        if (I<B.Ring) RingDelta[I] = Local-B.Neutral[B.Count+I];
    }
    for (int32 I=0; I<B.Count; ++I)
    {
        const auto Pair = B.Source[I];
        Points[I] = FMath::Lerp(Raw[Pair.X],Raw[Pair.Y],B.Blend[I]);
        if (B.Follow[I]>0)
        {
            const auto Target = Motion.TransformPosition(B.Neutral[I]+RingDelta[B.Nearest[I]]);
            Points[I] = FMath::Lerp(Points[I],Target,B.Follow[I]);
        }
    }
    auto& Mesh = *P.Display.Mesh;
    Mesh.SetMaterial(0,Material.Get());
    Changed = false;
    return B.Mesh.Submit(Mesh,0,Check);
}

bool FMira::CheckIdle(FSurfacePlayback& P)
{
    if (Enabled || P.Playing) return false;
    const auto Source = P.Parts[0].Raw;
    const auto Cloth = P.Parts[1].Raw;
    auto& B = Bodies.FindChecked(P.Body);
    const auto Neutral = B.Mesh.Raw;
    Toggle();
    if (!Enabled) return false;
    float Peak = 0;
    TArray<FVector3f> First;
    for (int32 I=0; I<120; ++I)
    {
        if (!Advance(1.f/60) || !Submit(P,true)) return false;
        if (I==0) First = B.Mesh.Raw;
        for (int32 J=B.Count+B.Ring; J<Neutral.Num(); ++J)
            Peak = FMath::Max(Peak, FVector3f::Distance(B.Mesh.Raw[J], Neutral[J]));
    }
    const auto Last = B.Mesh.Raw;
    Toggle();
    if (!Advance(0) || !Submit(P,true) || Enabled || Advance(0)) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_MIRA_CHECK %s frame=%d peak_mm=%.5f neutral=%d"),
        *P.Item, P.Frame, Peak*1000, int(Neutral==B.Mesh.Raw));
    if (Peak<=0 || Last==First || Neutral!=B.Mesh.Raw || Source!=P.Parts[0].Raw || Cloth!=P.Parts[1].Raw) return false;

    // Повторный запуск вместе с телом. Край на обеих сторонах должен иметь
    // один индекс позиции и две развёртки, нормаль проверяем уже после Submit.
    TSet<int32> Shared;
    for (int32 J=0; J<B.Mesh.Weld.Num(); ++J)
        if (B.Mesh.Marks[J].Y>0 && B.Mesh.Marks[J].X==1) Shared.Add(B.Mesh.Weld[J]);
    if (Shared.Num()!=B.Ring) return false;
    const int32 Saved = P.Frame;
    Toggle();
    if (!Enabled) return false;
    int32 Frames = 0;
    for (int32 I=36; I<P.Current().Count; ++I)
    {
        P.Seek(I);
        if (!Advance(1.f/60) || !P.Draw()) return false;
        ++Frames;
    }
    Toggle();
    P.Seek(Saved);
    P.Shown = -1;
    if (!P.Draw() || B.Mesh.Raw!=Neutral || P.Parts[1].Raw!=Cloth) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_MIRA_MOVE %s frames=%d shared=%d"), *P.Item,Frames,Shared.Num());
    return true;
}
}
#endif
