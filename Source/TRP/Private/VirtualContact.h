#pragma once
#include "CoreMinimal.h"
#include "Chaos/Vector.h"

namespace TRPNative
{
// Experimental: virtual midpoints and centroids on a kinematic triangle collider.
// The cloth topology and mass stay unchanged. Units are cm.
struct FVirtualContact
{
    using FPoint=Chaos::TVec3<float>;
    struct FCell { TArray<int32,TInlineAllocator<16>> Faces; };
    TMap<FIntVector,FCell> Grid;
    float Gap=0;
    bool MidpointsOnly=false;
    FArchive* Trace=nullptr;
    int32 Active=0;
    static FIntVector Cell(FVector3f P)
    {
        return FIntVector(FMath::FloorToInt(P.X),FMath::FloorToInt(P.Y),FMath::FloorToInt(P.Z));
    }
    template<typename Edges> void Apply(TArrayView<FPoint> X,TConstArrayView<uint32> Id,int32 BodyFaces,int32 Offset,const Edges& Links)
    {
        Grid.Reset();
        Active=0;
        for (int32 F=0;F<3*BodyFaces;F+=3)
        {
            FBox3f Box(ForceInit);
            for (int32 K=0;K<3;++K) Box+=FVector3f(X[Id[F+K]]);
            const auto Lo=Cell(Box.Min-FVector3f(Gap)),Hi=Cell(Box.Max+FVector3f(Gap));
            for (int I=Lo.X;I<=Hi.X;++I)
                for (int J=Lo.Y;J<=Hi.Y;++J)
                    for (int K=Lo.Z;K<=Hi.Z;++K)
                        Grid.FindOrAdd(FIntVector(I,J,K)).Faces.Add(F);
        }
        auto Sample=[&](uint32 A,uint32 B,uint32 C,bool Center)
        {
            const FVector3f P=Center?(X[A]+X[B]+X[C])/3.f:(X[A]+X[B])*.5f;
            const auto* Bucket=Grid.Find(Cell(P));
            if (!Bucket) return;
            float Best=Gap*Gap;
            FVector3f Correction(0);
            for (int32 F:Bucket->Faces)
            {
                // TRP stores an outward cross product in the sweep index buffer.
                const FVector3f U=X[Id[F]],V=X[Id[F+1]],W=X[Id[F+2]];
                const FVector3f N=(V-U)^(W-U);
                if (N.SizeSquared()<1.e-12f) continue;
                const FVector3f D=P-FVector3f(FMath::ClosestPointOnTriangleToPoint(FVector(P),FVector(U),FVector(V),FVector(W)));
                const float D2=D.SizeSquared();
                if (D2>=Best) continue;
                Best=D2;
                const float L=FMath::Sqrt(D2);
                Correction=(D|N)>0 && L>1.e-6f ? D*(Gap/L-1) : N.GetSafeNormal()*Gap-D;
            }
            if (Best<Gap*Gap)
            {
                ++Active;
                // Equal barycentric weights: the minimum-norm correction
                // translates each participating vertex by the sample delta.
                X[A]+=Correction;
                X[B]+=Correction;
                if (Center) X[C]+=Correction;
            }
        };
        for (const auto& E:Links) Sample(Offset+E.A,Offset+E.B,Offset+E.B,false);
        if (MidpointsOnly) return;
        for (int32 F=BodyFaces*3; F<Id.Num(); F+=3)
            Sample(Id[F],Id[F+1],Id[F+2],true);
    }
};
}
