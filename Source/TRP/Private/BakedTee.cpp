// P1 offline import and playback check. No cloth component, contacts or time integration.
#if WITH_EDITOR
#include "CoreMinimal.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "ProceduralMeshComponent.h"
#include "HAL/FileManager.h"

PRAGMA_DEFAULT_VISIBILITY_START
THIRD_PARTY_INCLUDES_START
#include <Eigen/Core>
#include <Eigen/SVD>
#include <Eigen/LU>
THIRD_PARTY_INCLUDES_END
PRAGMA_DEFAULT_VISIBILITY_END

namespace TRPBakedTee
{
using V = Eigen::Vector3d;
using Mat = Eigen::Matrix3d;
struct FJoint
{
    float M[3][4];
    V Apply(const V& X) const
    {
        V Y;
        for (int J=0; J<3; ++J)
            Y[J] = M[J][0]*X[0]+M[J][1]*X[1]+M[J][2]*X[2]+M[J][3];
        return Y;
    }
};
template<int N> struct TBinding
{
    int32 Id[N];
    float W[N];
    bool Valid(int32 Limit) const
    {
        double Total=0;
        for (int J=0; J<N; ++J)
        {
            if (Id[J]<0 || Id[J]>=Limit || !(W[J]>=0)) return false;
            Total+=W[J];
        }
        return FMath::IsNearlyEqual(Total,1.,1.e-5);
    }
};
struct FPoint
{
    float X,Y,Z;
    V Read() const { return V(X,Y,Z); }
};

template<class T> static bool Read(FArchive& File, TArray<T>& Array, int32 Count)
{
    Array.SetNumUninitialized(Count);
    File.Serialize(Array.GetData(),int64(Count)*sizeof(T));
    return !File.IsError();
}

static V Skin(const V& Point, const TBinding<9>& B, const TArray<FJoint>& Pose)
{
    V X=V::Zero();
    for (int J=0; J<9; ++J)
        if (B.W[J]>0) X+=B.W[J]*Pose[B.Id[J]].Apply(Point);
    return X;
}

// Transfer with the rigid transform of eight weighted body neighbours (Kabsch).
static V Patch(const V& Point, const TBinding<8>& B, const TArray<FPoint>& Rest, const TArray<V>& Moved, Mat& Rotation)
{
    V A=V::Zero(), D=V::Zero();
    for (int J=0; J<8; ++J)
    {
        A+=B.W[J]*Rest[B.Id[J]].Read();
        D+=B.W[J]*Moved[B.Id[J]];
    }
    Mat H=Mat::Zero();
    for (int J=0; J<8; ++J)
        H+=B.W[J]*(Rest[B.Id[J]].Read()-A)*(Moved[B.Id[J]]-D).transpose();
    Eigen::JacobiSVD<Mat> SVD(H,Eigen::ComputeFullU|Eigen::ComputeFullV);
    Mat R=SVD.matrixV();
    if ((R*SVD.matrixU().transpose()).determinant()<0) R.col(2)*=-1;
    Rotation=R*SVD.matrixU().transpose();
    return D+Rotation*(Point-A);
}

static bool Submit(UProceduralMeshComponent* Mesh, int Section, const TArray<V>& Points,
                   const TArray<int32>& Indices, FArchive& Result)
{
    TArray<FVector> X;
    X.Reserve(Points.Num());
    for (const V& P : Points)
    {
        if (!P.allFinite()) return false;
        X.Emplace(P.x(),P.y(),P.z());
    }
    if (!Mesh->GetProcMeshSection(Section))
        Mesh->CreateMeshSection(Section,X,Indices,{},{},{},{},false);
    else
        Mesh->UpdateMeshSection(Section,X,{},{},{},{});
    const FProcMeshSection* Data=Mesh->GetProcMeshSection(Section);
    if (!Data || Data->ProcVertexBuffer.Num()!=X.Num() || Data->ProcIndexBuffer.Num()!=Indices.Num()) return false;
    TArray<FPoint> Actual;
    Actual.Reserve(X.Num());
    for (const FProcMeshVertex& Vertex : Data->ProcVertexBuffer)
    {
        FVector3f P(Vertex.Position);
        Actual.Add({P.X,P.Y,P.Z});
    }
    Result.Serialize(Actual.GetData(),Actual.Num()*sizeof(FPoint));
    return !Result.IsError();
}

// P1.1: two rows of shoulder-lift shapes, one upright, one bent.
// Each entry is an offset in the local surface frame. The animation supplies
// only the normalized bend and lift, including poses between the two rows.
struct FSlideShapes
{
    static constexpr int32 Steps=8;
    TArray<FPoint> Points;
    V At(int Vertex, int Row, double Lift) const
    {
        const double X=Steps*Lift;
        const int32 I=FMath::Min(int32(X),Steps-1);
        const int32 Offset=(Vertex*2+Row)*(Steps+1)+I;
        return (1.-(X-I))*Points[Offset].Read()+(X-I)*Points[Offset+1].Read();
    }
};

static bool Replay(const FString& Folder, UProceduralMeshComponent* Mesh)
{
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(Folder/TEXT("input.bin"))));
    if (!In) return false;
    int32 Header[7]={};
    In->Serialize(Header,sizeof(Header));
    const int32 Nb=Header[1], Ng=Header[2], Fb=Header[3], Fg=Header[4], Bones=Header[5], Frames=Header[6];
    const bool bSlide=Header[0]==0x33505254;
    const bool bLocal=bSlide || Header[0]==0x32505254;
    if (In->IsError() || (!bLocal && Header[0]!=0x31505254) || Nb!=13718 || Ng!=1615 || Fb!=27420 ||
        Fg!=3031 || Bones!=104 || Frames<=0 || Frames>3000) return false;
    TArray<FPoint> Body, Tee, Delta[4];
    TArray<TBinding<9>> Weights;
    TArray<TBinding<8>> Nearby;
    TArray<int32> SkinTri, ClothTri;
    if (!Read(*In,Body,Nb) || !Read(*In,Tee,Ng) || !Read(*In,SkinTri,Fb*3) || !Read(*In,ClothTri,Fg*3)
        || !Read(*In,Weights,Nb) || !Read(*In,Nearby,Ng)) return false;
    for (auto& D : Delta) if (!Read(*In,D,Ng)) return false;
    FSlideShapes Slide;
    if (bSlide && !Read(*In,Slide.Points,Ng*2*(FSlideShapes::Steps+1))) return false;
    for (int32 I : SkinTri) if (I<0 || I>=Nb) return false;
    for (int32 I : ClothTri) if (I<0 || I>=Ng) return false;
    for (auto& B : Weights) if (!B.Valid(Bones)) return false;
    for (auto& B : Nearby) if (!B.Valid(Nb)) return false;
    TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(Folder/TEXT("readback.bin"))));
    if (!Out) return false;
    Mesh->ClearAllMeshSections();
    TArray<FJoint> Pose;
    TArray<V> SkinPoints, Garment[4];
    SkinPoints.SetNum(Nb);
    for (auto& G : Garment) G.SetNum(Ng);
    for (int32 Frame=0; Frame<Frames; ++Frame)
    {
        float Blend[2]={};
        In->Serialize(Blend,sizeof(Blend));
        if (!Read(*In,Pose,Bones)) return false;
        if (bSlide && (!(Blend[0]>=0 && Blend[0]<=1) || !(Blend[1]>=0 && Blend[1]<=1))) return false;
        for (int I=0; I<Nb; ++I) SkinPoints[I]=Skin(Body[I].Read(),Weights[I],Pose);
        if (!Submit(Mesh,0,SkinPoints,SkinTri,*Out)) return false;
        for (int I=0; I<Ng; ++I)
        {
            const auto& B=Nearby[I];
            V X=Tee[I].Read();
            Mat Rotation;
            const V Base=Patch(X,B,Body,SkinPoints,Rotation);
            if (bSlide)
            {
                const double Bend=Blend[0], Lift=Blend[1];
                const V Upright=Slide.At(I,0,Lift);
                const V Bent=Slide.At(I,1,Lift);
                Garment[0][I]=Base;
                Garment[1][I]=Base+Rotation*(Bend*Delta[2][I].Read()+FMath::Min(1.,2.*Lift)*Delta[3][I].Read());
                Garment[2][I]=Base+Rotation*(Upright+Bend*Delta[2][I].Read());
                Garment[3][I]=Base+Rotation*((1.-Bend)*Upright+Bend*Bent);
                continue;
            }
            V L=V::Zero();
            for (int J=0; J<8; ++J) L+=B.W[J]*Skin(X,Weights[B.Id[J]],Pose);
            Garment[0][I]=L;
            Garment[1][I]=Base;
            for (int Method=0; Method<2; ++Method)
            {
                V Offset=Blend[0]*Delta[2*Method][I].Read()+Blend[1]*Delta[2*Method+1][I].Read();
                if (bLocal && Method==1) Offset=Rotation*Offset;
                Garment[Method+2][I]=Garment[Method][I]+Offset;
            }
        }
        for (int I=0; I<4; ++I)
            if (!Submit(Mesh,1,Garment[I],ClothTri,*Out)) return false;
        if (Frame==0)
        {
            for (int S=0; S<2; ++S)
            {
                const auto& Id=Mesh->GetProcMeshSection(S)->ProcIndexBuffer;
                const auto& Ref=S==0 ? SkinTri : ClothTri;
                for (int I=0; I<Id.Num(); ++I) if (Id[I]!=uint32(Ref[I])) return false;
            }
        }
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_TEE_PLAYBACK %s frames=%d"),*Folder,Frames);
    return In->AtEnd() && !In->IsError() && Out->Close();
}

// P1.6: cache of synchronized surface pairs. Stream one frame at a time.
// As in the P1 fixture, coordinates are Z-up cm and the readback is float32.
static bool ReplayCache(const FString& Folder, UProceduralMeshComponent* Mesh)
{
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(Folder/TEXT("poses.bin"))));
    if (!In) return false;
    int32 Header[4]={};
    In->Serialize(Header,sizeof(Header));
    const int32 Clips=Header[3];
    if (In->IsError() || Header[0]!=0x43435254 || Header[1]!=1 || Header[2]!=60 ||
        Clips<=0 || Clips>128) return false;
    TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(Folder/TEXT("readback.bin"))));
    if (!Out) return false;
    for (int32 Clip=0; Clip<Clips; ++Clip)
    {
        int32 Meta[5]={};
        In->Serialize(Meta,sizeof(Meta));
        const int32 Frames=Meta[0];
        if (In->IsError() || Frames<=0 || Frames>3000) return false;
        Mesh->ClearAllMeshSections();
        TArray<int32> Triangles[2];
        TArray<V> Positions[2];
        TArray<FPoint> Raw;
        for (int32 Part=0; Part<2; ++Part)
        {
            const int32 Count=Meta[1+2*Part], Faces=Meta[2+2*Part];
            if (Count<3 || Count>100000 || Faces<1 || Faces>200000 ||
                !Read(*In,Triangles[Part],Faces*3)) return false;
            for (int32 I : Triangles[Part]) if (I<0 || I>=Count) return false;
            Positions[Part].SetNum(Count);
        }
        const int64 Bytes=int64(Frames)*(Meta[1]+Meta[3])*sizeof(FPoint);
        if (Bytes>In->TotalSize()-In->Tell()) return false;
        for (int32 Frame=0; Frame<Frames; ++Frame)
        {
            for (int32 Part=0; Part<2; ++Part)
            {
                auto& X=Positions[Part];
                if (!Read(*In,Raw,X.Num())) return false;
                for (int32 I=0; I<X.Num(); ++I) X[I]=Raw[I].Read();
                if (!Submit(Mesh,Part,X,Triangles[Part],*Out)) return false;
                const auto& Buffer=Mesh->GetProcMeshSection(Part)->ProcIndexBuffer;
                for (int32 I=0; I<Buffer.Num(); ++I)
                    if (Buffer[I]!=uint32(Triangles[Part][I])) return false;
            }
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_TEE_CACHE clip=%d frames=%d body=%d tee=%d"),
            Clip,Frames,Meta[1],Meta[3]);
    }
    return In->AtEnd() && !In->IsError() && Out->Close();
}

bool Run(UWorld* World,const FString& Path)
{
    AActor* Actor=World->SpawnActor<AActor>();
    if (!Actor) return false;
    auto* Mesh=NewObject<UProceduralMeshComponent>(Actor);
    Actor->SetRootComponent(Mesh);
    Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Mesh->RegisterComponent();
    bool Ok=true;
    if (IFileManager::Get().FileExists(*(Path/TEXT("poses.bin"))))
        Ok=ReplayCache(Path,Mesh);
    else
        for (const TCHAR* Key : {TEXT("B"),TEXT("S"),TEXT("T")})
            if (!Replay(Path/Key,Mesh)) { Ok=false; break; }
    Actor->Destroy();
    return Ok;
}
}
#endif
