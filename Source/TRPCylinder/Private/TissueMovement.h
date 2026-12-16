#pragma once
// 8.5. Offline skin study in UE. The character is already posed by the common
// input matrices. All vectors are world-space cm, times are seconds.
#include "CoreMinimal.h"
#include "Misc/FileHelper.h"
#include "Misc/Crc.h"

namespace TissueKinematics
{
using V=FVector3d;
using P=FVector3f;
constexpr int32 Count=7;
struct FZone
{
    int32 Bone;
    double Hz,Damping,Gain,Limit;
    V Centre;
};
struct FMatrix34
{
    double M[3][4];
    V Apply(const V& X) const
    {
        V R;
        for (int32 K=0;K<3;++K)
            R[K]=M[K][0]*X.X+M[K][1]*X.Y+M[K][2]*X.Z+M[K][3];
        return R;
    }
    V Down() const { return -981.*V(M[0][2],M[1][2],M[2][2]); }
};
struct FData
{
    int32 N=0,B=0,F=0,Steps=0,A=0;
    TArray<V> Rest;
    TArray<int32> Indices,Tri,Active;
    TArray<float> Influence,Mask;
    TArray<FMatrix34> Matrices;
    FZone Zones[Count];

    bool Load(const FString& Path)
    {
        TUniquePtr<FArchive> S(IFileManager::Get().CreateFileReader(*Path));
        if (!S) return false;
        *S << N << B << F << Steps << A;
        if (N<1 || N>30000 || B<1 || B>300 || F<1 || F>60000 || Steps!=1261 || A<1 || A>N) return false;
        auto Read=[&S](auto& D,int32 Num)
        {
            D.SetNumUninitialized(Num);
            S->Serialize(D.GetData(),Num*sizeof(D[0]));
        };
        Read(Rest,N); Read(Indices,N*9); Read(Influence,N*9); Read(Tri,F*3);
        Read(Active,A); Read(Mask,A*Count); Read(Matrices,B*Steps);
        for (FZone& Z:Zones)
        {
            *S << Z.Bone << Z.Hz << Z.Damping << Z.Gain << Z.Limit;
            S->Serialize(&Z.Centre,sizeof(V));
            if (Z.Bone<0 || Z.Bone>=B || !(Z.Hz>0 && Z.Hz<15 && Z.Limit>0)) return false;
        }
        if (S->IsError() || S->Tell()!=S->TotalSize()) return false;
        for (int32 J:Indices) if (J<0 || J>=B) return false;
        for (int32 J:Tri) if (J<0 || J>=N) return false;
        for (int32 J:Active) if (J<0 || J>=N) return false;
        return true;
    }
    const FMatrix34& At(int32 Frame,int32 Bone) const {return Matrices[Frame*B+Bone];}
    void Pose(int32 Frame,TArray<P>& X,TArray<P>& Normals,TArray<P>& ActiveNormals) const
    {
        for (int32 I=0;I<N;++I)
        {
            V Y=V::ZeroVector;
            for (int32 K=I*9;K<I*9+9;++K)
                if (Influence[K]>0) Y+=At(Frame,Indices[K]).Apply(Rest[I])*double(Influence[K]);
            X[I]=P(Y);
        }
        FMemory::Memzero(Normals.GetData(),N*sizeof(P));
        for (int32 I=0;I<Tri.Num();I+=3)
        {
            const int32 L=Tri[I],J=Tri[I+1],K=Tri[I+2];
            const P Area=(X[J]-X[L])^(X[K]-X[L]);
            Normals[L]+=Area; Normals[J]+=Area; Normals[K]+=Area;
        }
        for (int32 I=0;I<A;++I) ActiveNormals[I]=Normals[Active[I]].GetSafeNormal();
    }
};

enum class EMode { Gravity, Inertia, Instant, Normal, Full, Coarse, Absolute, Num };
struct FMovement
{
    V Q[Count]{},Speed[Count]{};
    void Step(const FData& D,int32 Frame,EMode Mode,const TArray<P>& Normals,TArray<P>& Delta,const float* Pressure=nullptr)
    {
        const int32 Steps=Mode==EMode::Coarse ? 1 : 4;
        const double Dt=1./(60.*Steps);
        const V G(0,0,-981);
        for (int32 J=0;J<Count;++J)
        {
            const FZone& Z=D.Zones[J];
            auto At=[&](int32 T){return D.At(T,Z.Bone).Apply(Z.Centre);};
            const V Acc=Frame<2 ? V::ZeroVector : 3600.*(At(Frame)-2.*At(Frame-1)+At(Frame-2));
            const V Gravity=Mode==EMode::Absolute ? G : G-D.At(Frame,Z.Bone).Down();
            V Force=Mode==EMode::Inertia ? V::ZeroVector : Gravity;
            if (Mode!=EMode::Gravity) Force-=Acc;
            const double W=2.*UE_DOUBLE_PI*Z.Hz;
            const V Target=(Force*(Z.Gain/(W*W))).GetClampedToMaxSize(Z.Limit);
            if (Mode==EMode::Instant || !Frame) Q[J]=Target;
            else for (int32 K=0;K<Steps;++K)
            {
                const double Load=Pressure ? Pressure[J] : 0.;
                Speed[J]+=Dt*((Target-Q[J]*(1.+2.*Load))*(W*W)-Speed[J]*(2.*Z.Damping*W*(1.+3.*Load)));
                Q[J]+=Dt*Speed[J];
                if (Q[J].SizeSquared()>Z.Limit*Z.Limit)
                {
                    const V Axis=Q[J].GetSafeNormal();
                    Q[J]=Z.Limit*Axis;
                    Speed[J]-=Axis*FMath::Max(0.,Speed[J]|Axis);
                }
            }
        }
        for (int32 I=0;I<D.A;++I)
        {
            V U=V::ZeroVector;
            for (int32 J=0;J<Count;++J) U+=Q[J]*D.Mask[I*Count+J];
            Delta[I]=P(U);
            if (Mode==EMode::Normal) Delta[I]=Normals[I]*(Delta[I]|Normals[I]);
        }
    }
};

}
