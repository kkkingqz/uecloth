#if WITH_EDITOR
#include "Mira.h"
#include "FabricLab.h"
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
    const bool HasShape = Code == 0x3341524d;
    if ((!HasShape && Code != 0x3241524d) || Points != 68558 || Count < 1 || Ring != 180 ||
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
    if (HasShape)
    {
        int32 Num = 0;
        *In << Num;
        if (In->IsError() || Num <= 0 || Num > Count) return false;
        Read(ShapePoints,Num);
        Read(ShapeEdges,Num);
        Read(ShapeOffsets,Num);
    }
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
    for (int32 J=0; J<ShapePoints.Num(); ++J)
    {
        const int32 I = ShapePoints[J];
        if (I<0 || I>=Count || (J && ShapePoints[J-1]>=I) || Blend[I]!=0 || Follow[I]!=0 ||
            !Valid(ShapeEdges[J],Points) || ShapeOffsets[J].ContainsNaN()) return false;
    }
    for (auto Pair : Cut) if (!Valid(Pair,FaceCount)) return false;
    return true;
}

FMira::~FMira()
{
    if (Face.IsValid() && Face->IsRegistered()) Face->UnregisterComponent();
}

bool FMira::Init(const FString& Root, UWorld* World)
{
    Idle.Root = Root;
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

bool FMira::Start(FSurfacePlayback& P)
{
    auto* Clip = LoadObject<UAnimSequence>(nullptr,
        TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Technical_Loops/Idle/mhc_mh001_fmn_f_idle"));
    if (!Clip || Face->GetSkeletalMeshAsset()->GetSkeleton()!=Clip->GetSkeleton() ||
        Clip->GetPlayLength()<=0 || !Idle.Bind(P)) return false;
    Face->PlayAnimation(Clip,true);
    Face->SetComponentTickEnabled(false);
    Face->SetPlayRate(0);
    if (!Face->GetPostProcessInstance()) { Face->Stop(); return false; }
    Duration = Clip->GetPlayLength();
    Clock = 0;
    P.Playing = false;
    Enabled = true;
    Advance(0);
    return true;
}

void FMira::Stop()
{
    if (!Enabled) return;
    Face->Stop();
    Animated = Rest;
    Enabled = false;
    Changed = true;
}

bool FMira::Advance(float Seconds)
{
    if (!Enabled) return Changed;
    // Длины парных клипов отличаются на один отсчёт. Один цикл и одна фаза.
    Clock = FMath::Fmod(Clock + Seconds,Duration);
    Idle.Evaluate(Clock/Duration);
    Face->SetPosition(float(Clock),false);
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
        auto X = Motion.TransformPosition(Local);
        if (Enabled && V.Z<153.5f)
        {
            // Нижний край следует за шеей. Выше подбородка действует поворот черепа.
            const float Alpha = FMath::Max(FMath::SmoothStep(146.5f,153.5f,V.Z),
                FMath::SmoothStep(5.5f,7.5f,V.Y));
            X = FMath::Lerp(Idle.NeckPoint(Local),X,Alpha);
        }
        Points[B.Count+I] = X;
        if (I<B.Ring) RingDelta[I] = Local-B.Neutral[B.Count+I];
    }
    for (int32 I=0; I<B.Count; ++I)
    {
        const auto Pair = B.Source[I];
        Points[I] = FMath::Lerp(Raw[Pair.X],Raw[Pair.Y],B.Blend[I]);
        if (B.Follow[I]>0)
        {
            const auto Local = B.Neutral[I]+RingDelta[B.Nearest[I]];
            const auto Target = Enabled ? Idle.NeckPoint(Local) : Motion.TransformPosition(Local);
            Points[I] = FMath::Lerp(Points[I],Target,B.Follow[I]);
        }
    }
    // Запись и Idle дают прежнюю поверхность. Переносим локальное смещение
    // по треугольнику текущего кадра, не изменяя общий буфер воспроизведения.
    for (int32 J=0; J<B.ShapePoints.Num(); ++J)
    {
        const int32 I = B.ShapePoints[J];
        const auto Edge = B.ShapeEdges[J];
        const auto D = B.ShapeOffsets[J];
        const auto X = (Raw[Edge.X] - Points[I]).GetSafeNormal();
        const auto Z = FVector3f::CrossProduct(X, Raw[Edge.Y] - Points[I]).GetSafeNormal();
        if (X.IsZero() || Z.IsZero()) return false;
        Points[I] += X*D.X + FVector3f::CrossProduct(Z,X)*D.Y + Z*D.Z;
    }
    auto& Mesh = *P.Display.Mesh;
    Mesh.SetMaterial(0,Material.Get());
    Changed = false;
    return B.Mesh.Submit(Mesh,0,Check);
}

bool FMira::CheckIdle(FFabricLab& Lab)
{
    auto& P = Lab.P;
    if (Enabled || P.Playing) return false;
    const int32 Saved = P.Frame;
    const auto Source = P.Parts[0].Raw;
    const auto Cloth = P.Parts[1].Raw;
    auto& B = Bodies.FindChecked(P.Body);
    const auto Neutral = B.Mesh.Raw;
    float Delta = 0;
    for (int32 I : B.ShapePoints)
        Delta = FMath::Max(Delta, FVector3f::Distance(Neutral[I],Source[B.Source[I].X]));
    if (!B.ShapePoints.IsEmpty() && !(Delta>0)) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_MIRA_SHAPE %s points=%d max_mm=%.6f"),
        *P.Item, B.ShapePoints.Num(), Delta*1000);
    Lab.ToggleIdle();
    if (!Enabled || P.Playing || !Lab.Submit()) return false;
    const auto First = B.Mesh.Raw;
    const auto FirstFace = Animated;
    const auto FirstCloth = P.Parts[1].V;
    float Peak = 0;
    for (int32 I=0; I<120; ++I)
    {
        if (!Lab.AdvanceView(1.f/60)) return false;
        for (int32 J=0; J<B.Count; ++J)
            Peak = FMath::Max(Peak, FVector3f::Distance(B.Mesh.Raw[J], First[J]));
    }
    if (Peak<=0 || FirstFace==Animated || (!Cloth.IsEmpty() && FirstCloth==P.Parts[1].V) ||
        P.Frame!=Saved || P.Playing || Source!=P.Parts[0].Raw || Cloth!=P.Parts[1].Raw) return false;
    // Через границу цикла возвращаемся на тот же отсчёт.
    if (!Lab.AdvanceView(float(Duration-Clock+1./60)) || !Enabled ||
        !FMath::IsNearlyEqual(Clock,1./60,1.e-5)) return false;
    Lab.ToggleIdle();
    if (!Lab.AdvanceView(0) || Enabled || Neutral!=B.Mesh.Raw || Animated!=Rest) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_MIRA_CHECK %s frame=%d body_mm=%.5f cloth=%d neutral=1"),
        *P.Item, P.Frame, Peak*1000, Cloth.Num());

    TSet<int32> Shared;
    for (int32 J=0; J<B.Mesh.Weld.Num(); ++J)
        if (B.Mesh.Marks[J].Y>0 && B.Mesh.Marks[J].X==1) Shared.Add(B.Mesh.Weld[J]);
    if (Shared.Num()!=B.Ring) return false;
    P.Seek(36);
    Lab.ToggleIdle();
    if (!Enabled || !Lab.AdvanceView(.5f)) return false;
    P.Toggle();
    if (Enabled || !P.Playing || !Lab.AdvanceView(0) || Animated!=Rest) return false;
    int32 Frames = 1;
    while (P.Frame<P.Current().Count-1 && Frames<=P.Current().Count)
    {
        if (!Lab.AdvanceView(1.f/60) || Enabled || Animated!=Rest) return false;
        ++Frames;
    }
    if (Frames!=P.Current().Count-36) return false;
    // Проверить перехват запущенного движения и возврат управления ползунку.
    P.Seek(Saved);
    P.Toggle();
    Lab.ToggleIdle();
    if (!Enabled || P.Playing || !Lab.AdvanceView(.25f)) return false;
    Lab.SeekView(Saved);
    if (Enabled || !Lab.AdvanceView(0) || B.Mesh.Raw!=Neutral || P.Parts[1].Raw!=Cloth) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_MIRA_MOVE %s frames=%d shared=%d idle=off"), *P.Item,Frames,Shared.Num());
    return true;
}
}
#endif
