#pragma once
#include "ClothMesh.h"
#include "Misc/FileHelper.h"

namespace TRPNative::Sleeve
{
// B08. Feedback once per fixed 60 Hz frame. The kinematic target is then
// interpolated by Chaos over four substeps. Lengths are in centimetres.
struct FSleeveTissue
{
    static constexpr int32 W=24,N=29*W,M=21*W;
    struct FRegion { FVector3f Direction; float Level,Depth; };
    TArray<FRegion> Region;
    TArray<FVector3f> Reference;
    TArray<float> Offset;
    int32 Mode=0,Stride=1;

    float Displacement(int32 I) const
    {
        if (I%Stride==0) return Offset[I/Stride];
        const int32 Next=I-I%W+(I+1)%W;
        return FMath::Max(-Region[I].Depth,.5f*(Offset[(I-1)/Stride]+Offset[Next/Stride]));
    }

    bool Load(const FString& Folder,const FString& Name,const FMesh& Mesh)
    {
        if (!Name.EndsWith(TEXT("-T1")) && !Name.EndsWith(TEXT("-T2"))) return Name.EndsWith(TEXT("-T0"));
        Mode=Name.EndsWith(TEXT("-T2"))?2:1;
        static_assert(sizeof(FRegion)==20);
        TArray<uint8> Data;
        if (!FFileHelper::LoadFileToArray(Data,*(Folder/TEXT("map.bin"))) || Data.Num()!=20*N ||
            Mesh.Points.Num()!=N+M || Mesh.Indices.Num()!=6*(N+M-2*W)) return false;
        Region.SetNumUninitialized(N);
        FMemory::Memcpy(Region.GetData(),Data.GetData(),Data.Num());
        for (const auto& R:Region)
            if (R.Direction.ContainsNaN() || !FMath::IsNearlyEqual(R.Direction.SizeSquared(),1.f,.0001f) ||
                !(R.Depth>0 && R.Depth<=1.5f && R.Level>=1 && R.Level<=20)) return false;
        Reference.Append(Mesh.Points.GetData(),N);
        Stride=FParse::Param(FCommandLine::Get(),TEXT("TRPSleeveHalf"))?2:1;
        Offset.SetNumZeroed(N/Stride);
        UE_LOG(LogTemp,Display,TEXT("TRP_SLEEVE_CONTROLS %s %d"),*Name,Offset.Num());
        return true;
    }

    template<typename TPoints>
    void Respond(FMesh& Mesh,const TPoints& X,bool Feedback)
    {
        // The pinned ring carries the yoke. Ignore axial extension when
        // estimating pressure so a sliding sleeve need not indent the arm.
        float Strain[M]={},Load[N]={},Gap2[N],Target[N]={},Rim[N]={};
        for (int32 I=0;I<N;++I) Gap2[I]=1.f;
        for (int32 I=W;I<M;++I)
        {
            const int32 J=I-I%W+(I+1)%W,K=I-I%W+(I+W-1)%W;
            auto Rest=[&](int32 A){return Mesh.Points[N+A]+Mesh.Deltas[A];};
            const float Span=(Rest(J)-Rest(I)).Size()+(Rest(I)-Rest(K)).Size();
            Strain[I]=FMath::Max(0.f,((X[N+I]-X[N+J]).Size()+(X[N+I]-X[N+K]).Size())/Span-1);
        }
        // Use the actual deformed sleeve. A projection that is near the
        // middle of a long edge need not be close to a garment particle.
        for (int32 F=6*(N-W);F<Mesh.Indices.Num();F+=3)
        {
            const uint32* Id=&Mesh.Indices[F];
            const FVector A(X[Id[0]]),B(X[Id[1]]),C(X[Id[2]]);
            if (((B-A)^(C-A)).SizeSquared()<1.e-12) continue;
            FBox Box(ForceInit);
            Box+=A; Box+=B; Box+=C;
            Box=Box.ExpandBy(.6);
            const float Mean=(Strain[Id[0]-N]+Strain[Id[1]-N]+Strain[Id[2]-N])/3;
            for (int32 I=W;I<N-W;I+=Stride)
            {
                const FVector P(X[I]);
                if (!Box.IsInside(P)) continue;
                const float D2=(P-FMath::ClosestPointOnTriangleToPoint(P,A,B,C)).SizeSquared();
                if (D2>=Gap2[I]) continue;
                Gap2[I]=D2;
                Load[I]=Mean*FMath::Clamp((.32f-FMath::Sqrt(D2))/.1f,0.f,1.f);
            }
        }
        for (int32 I=W;I<N-W;I+=Stride)
        {
            float Pressure=0;
            for (int32 R=-1;R<=1;++R)
                for (int32 K=-1;K<=1;++K)
                    Pressure+=Load[I-I%W+R*W+(I+K*Stride+W)%W]*(R?.25f:.5f)*(K?.25f:.5f);
            Target[I]=-FMath::Min(Region[I].Depth,5.f*Pressure*FMath::Pow(2.f,.5f*(13.f-Region[I].Level)));
        }
        if (Mode==2)
        {
            // Share a fraction with unloaded neighbours along the same
            // generator. Leave any surplus unassigned when no space is free.
            for (int32 I=W;I<N-W;I+=Stride)
            {
                if (Target[I]>=0) continue;
                float Total=0;
                auto Weight=[&](int32 J,int32 R)
                {
                    return J>=W && J<N-W && Gap2[J]>.09f && Target[J]>-.01f ? 1.f/FMath::Abs(R) : 0.f;
                };
                for (int32 R=-3;R<=3;++R) if (R) Total+=Weight(I+R*W,R);
                if (Total<=0) continue;
                for (int32 R=-3;R<=3;++R)
                {
                    const int32 J=I+R*W;
                    if (R && Weight(J,R)>0) Rim[J]+=-.35f*Target[I]*Weight(J,R)/Total;
                }
            }
        }
        const float Alpha=1.f-FMath::Exp(-1.f/(60.f*.08f));
        for (int32 I=W;I<N-W;I+=Stride)
        {
            const float Room=FMath::Max(0.f,FMath::Sqrt(Gap2[I])-.22f+(Feedback?Offset[I/Stride]:0.f));
            const float Desired=Target[I]+FMath::Min3(.18f,Room,Rim[I]);
            Offset[I/Stride]+=Alpha*(Desired-Offset[I/Stride]);
        }
        if (Feedback)
            for (int32 I=W;I<N-W;++I)
                Mesh.Points[I]=Reference[I]+Region[I].Direction*Displacement(I);
    }
};
}
