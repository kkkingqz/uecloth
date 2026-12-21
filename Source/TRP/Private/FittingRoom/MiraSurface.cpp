#include "MiraSurface.h"

namespace TRPRoom
{
bool FMiraSurface::Load(const FString& Path, int32 FaceCount)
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

// Use the stitched neutral Mira surface. The editor-only rig can still animate it in the lab.
bool FMiraSurface::NeutralPose(const TArray<FVector3f>& Raw)
{
    if (Raw.Num()!=68558) return false;
    auto Frame=[](FVector3f A,FVector3f D,FVector3f Top)
    {
        const FVector3f O=(A+D)*.5f;
        return FTransform3f(FRotationMatrix44f::MakeFromXZ(D-A,Top-O).ToQuat(),O);
    };
    const auto Ref=Frame(Rest[0]*.01f,Rest[1]*.01f,Rest[2]*.01f);
    const auto Pose=Frame(Raw[Anchors[0]],Raw[Anchors[1]],Raw[Anchors[2]]);
    const auto Motion=Ref.Inverse()*Pose;
    for (int32 I=0;I<Count;++I)
    {
        const auto& Pair=Source[I];
        const auto Point=FMath::Lerp(Raw[Pair.X],Raw[Pair.Y],Blend[I]);
        Mesh.Raw[I]=Follow[I]>0?FMath::Lerp(Point,Motion.TransformPosition(Neutral[I]),Follow[I]):Point;
    }
    for (int32 I=Count;I<Mesh.Raw.Num();++I) Mesh.Raw[I]=Motion.TransformPosition(Neutral[I]);
    return true;
}
}
