#pragma once
#include "ClothMesh.h"
#include "Chaos/CollectionEmbeddedSpringConstraintFacade.h"
#include "Chaos/CollectionPropertyFacade.h"
#include "Chaos/XPBDEmbeddedSpringConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationConfig.h"
#include "Misc/FileHelper.h"

namespace TRPNative
{
// The foundation consists of kinematic points with collision-disabled faces. Their only
// interaction is via stock XPBD springs. They never become garment colliders.
struct FTissueLinks
{
    float K=0, Support=0;
    bool Diagonal=false, Release=false;
    int32 Count=0, Extra=0, GravityRamp=0, GravityStart=0;
    static constexpr const TCHAR* Extension=TEXT("VertexSpringExtensionStiffness");
    static constexpr const TCHAR* Compression=TEXT("VertexSpringCompressionStiffness");

    bool Build(const FString& Dir,FMesh& Mesh,int32 N,int32 Faces,const TArray<float>& Depth,
               const TArray<FVector3f>& Start,bool Shirt,bool Contact,Chaos::FClothingSimulationConfig& Config)
    {
        FParse::Value(FCommandLine::Get(),TEXT("TRPSpringK="),K);
        FParse::Value(FCommandLine::Get(),TEXT("TRPShoulderK="),Support);
        FParse::Value(FCommandLine::Get(),TEXT("TRPGravityRamp="),GravityRamp);
        FParse::Value(FCommandLine::Get(),TEXT("TRPGravityStart="),GravityStart);
        Diagonal=Diagonal || FParse::Param(FCommandLine::Get(),TEXT("TRPDiagonal"));
        Release=FParse::Param(FCommandLine::Get(),TEXT("TRPReleaseShoulders"));
        if (!(K>=0 && K<=1000 && Support>=0 && Support<=10000) || (Support && !Shirt) ||
            GravityRamp<0 || GravityRamp>720 || GravityStart<0 || GravityStart>720) return false;
        if (!Contact) Support=0;
        if (!K && !Support) return true;
        TArray<FIntVector2> Links;
        TArray<float> Length,Weight;
        const int32 Base=Mesh.Points.Num();
        auto Anchor=[&](int32 I,FVector3f P)
        {
            const auto Bone=Mesh.Bones[I];
            const auto Normal=Mesh.Normals[I];
            Mesh.Bones.Add(Bone);
            Mesh.Normals.Add(Normal);
            return Mesh.Points.Add(P);
        };
        // Chaos enumerates the one-ring of *every* vertex when building self
        // collision exclusions. Mirror adjacent triangles on the fixed side,
        // never bridging to the dynamic mesh or introducing a collision layer.
        auto Cover=[&](TArray<int32>& Nodes,bool Inner)
        {
            const int32 End=Mesh.Points.Num();
            for (int32 T=0; T<3*Faces; T+=3)
            {
                bool Needed=false;
                for (int32 J=0; J<3; ++J)
                {
                    const int32 Id=Nodes[Mesh.Indices[T+J]];
                    Needed|=Id!=INDEX_NONE && Id<End;
                }
                if (!Needed) continue;
                Mesh.DisabledFaces.Add(Mesh.Indices.Num()/3);
                if (!Mesh.LayerOrder.IsEmpty()) Mesh.LayerOrder.Add(INDEX_NONE);
                for (int32 J=0; J<3; ++J)
                {
                    const int32 I=Mesh.Indices[T+J];
                    if (Nodes[I]==INDEX_NONE)
                        Nodes[I]=Anchor(I,Mesh.Points[I]-(Inner?Depth[I]:0.f)*Mesh.Normals[I]);
                    Mesh.Indices.Add(Nodes[I]);
                }
            }
        };
        if (K>0)
        {
            TArray<TArray<int32>> Adj;
            Adj.SetNum(N);
            for (int32 T=0; T<3*Faces; T+=3)
                for (int32 J=0; J<3; ++J)
                {
                    const int32 A=Mesh.Indices[T+J],B=Mesh.Indices[T+(J+1)%3];
                    Adj[A].AddUnique(B);
                    Adj[B].AddUnique(A);
                }
            TArray<int32> Nodes;
            Nodes.Init(INDEX_NONE,N);
            for (int32 I=0; I<N; ++I)
            {
                if (Mesh.Limits[I]<.1f) continue; // Match Chaos kinematic threshold in cm.
                auto Join=[&](int32 J)
                {
                    if (Nodes[J]==INDEX_NONE) Nodes[J]=Anchor(J,Mesh.Points[J]-Depth[J]*Mesh.Normals[J]);
                    Links.Emplace(I,Nodes[J]);
                    Length.Add((Mesh.Points[I]-Mesh.Points[Nodes[J]]).Size());
                    Weight.Add(0);
                };
                Join(I);
                if (!Diagonal) continue;
                // Most opposed pair of one-ring directions in the local tangent plane.
                int32 U=INDEX_NONE,V=INDEX_NONE;
                float Best=0;
                const FVector3f Normal=Mesh.Normals[I];
                auto Tangent=[&](int32 J)
                {
                    const auto D=Mesh.Points[J]-Mesh.Points[I];
                    return (D-(D|Normal)*Normal).GetSafeNormal();
                };
                for (int32 A:Adj[I]) for (int32 B:Adj[I])
                {
                    if (A>=B) continue;
                    const float Score=Tangent(A)|Tangent(B);
                    if (Score<Best) { Best=Score; U=A; V=B; }
                }
                if (U!=INDEX_NONE) { Join(U); Join(V); }
            }
            Cover(Nodes,true);
        }
        const int32 SkinLinks=Links.Num();
        if (Support>0)
        {
            TArray<int32> Pins;
            Pins.Init(INDEX_NONE,N);
            TArray<FString> Lines;
            if (!FFileHelper::LoadFileToStringArray(Lines,*(Dir/TEXT("shoulders.txt"))) || Lines.Num()!=6) return false;
            for (const auto& Line:Lines)
            {
                const int32 J=FCString::Atoi(*Line);
                if (!Start.IsValidIndex(J) || Line!=FString::FromInt(J)) return false;
                int32 Near=0;
                for (int32 I=1; I<N; ++I)
                    if ((Start[J]-Mesh.Points[I]).SizeSquared()<(Start[J]-Mesh.Points[Near]).SizeSquared()) Near=I;
                // Each shoulder stitch has its own moving anchor and initial clearance.
                if (Pins[Near]==INDEX_NONE) Pins[Near]=Anchor(Near,Mesh.Points[Near]);
                Links.Emplace(N+J,Pins[Near]);
                Length.Add((Start[J]-Mesh.Points[Near]).Size());
                Weight.Add(1);
            }
            Cover(Pins,false);
        }
        Count=Links.Num();
        Extra=Mesh.Points.Num()-Base;
        Mesh.Limits.AddZeroed(Extra);
        Mesh.Drive.AddZeroed(Extra);
        Mesh.MassWeights.AddZeroed(Extra);
        if (!Mesh.RegionalDrive.IsEmpty()) Mesh.RegionalDrive.AddZeroed(Extra);
        if (!Mesh.StopDistance.IsEmpty())
        {
            Mesh.StopDistance.AddZeroed(Extra);
            Mesh.StopRadius.AddZeroed(Extra);
        }
        Mesh.SpringData=MakeShared<FManagedArrayCollection>();
        Mesh.SpringData->AddElements(Mesh.Points.Num(),TEXT("SimVertices3D"));
        Chaos::Softs::FEmbeddedSpringFacade Springs(*Mesh.SpringData,TEXT("SimVertices3D"));
        Springs.AddGetSpringConstraint().Initialize(Links,Length,Weight,Weight,{},TEXT("VertexSpringConstraint"));
        auto Data=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
        Chaos::Softs::FCollectionPropertyMutableFacade Props(Data);
        for (const TCHAR* Key:{Extension,Compression}) Props.AddWeightedValue(FName(Key),K,Support,true,true);
        Props.AddValue(FName(TEXT("VertexSpringDamping")),0.f);
        Config.Initialize({Data},true);
        UE_LOG(LogTemp,Display,TEXT("TRP_FOUNDATION skin=%d anchors=%d stiffness=%.3f diagonal=%d shoulder=%d shoulderK=%.1f release=%d"),
            SkinLinks,Extra,K,int(Diagonal),Count-SkinLinks,Support,int(Release));
        return true;
    }

    float Load(int32 Index) const
    {
        if (Index<=GravityStart) return 0;
        return GravityRamp?FMath::Min(1.f,float(Index-GravityStart)/GravityRamp):1.f;
    }
    bool Update(int32 Index,Chaos::FClothingSimulationConfig& Config) const
    {
        if (!Support || !Release || Index<=60 || Index>90) return true;
        const float Strength=Support*(90-Index)/30.f;
        for (const TCHAR* Key:{Extension,Compression})
            if (Config.GetProperties(0).SetWeightedFloatValue(FName(Key),{K,Strength})==INDEX_NONE) return false;
        return true;
    }
};
}
