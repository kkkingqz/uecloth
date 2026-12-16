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
    void Step(const FData& D,int32 Frame,EMode Mode,const TArray<P>& Normals,TArray<P>& Delta)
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
                Speed[J]+=Dt*((Target-Q[J])*(W*W)-Speed[J]*(2.*Z.Damping*W));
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

bool Body(const FString& Dir,const FString& Id)
{
    const double Start=FPlatformTime::Seconds();
    FData D;
    if (!D.Load(Dir/(Id+TEXT(".input")))) return false;
    const double Load=1000*(FPlatformTime::Seconds()-Start);
    constexpr int32 Modes=int32(EMode::Num);
    const TCHAR* Names[]={TEXT("gravity"),TEXT("inertia"),TEXT("instant"),TEXT("normal"),TEXT("full"),TEXT("coarse"),TEXT("absolute"),TEXT("pose"),TEXT("normals")};
    TArray<P> X,Normals,ActiveNormals,Delta;
    X.SetNumUninitialized(D.N); Normals.SetNumUninitialized(D.N);
    ActiveNormals.SetNumUninitialized(D.A); Delta.SetNumUninitialized(D.A);
    TUniquePtr<FArchive> Writers[Modes+2];
    for (int32 J=0;J<Modes+2;++J)
    {
        Writers[J].Reset(IFileManager::Get().CreateFileWriter(*(Dir/(Id+TEXT("_")+Names[J]+TEXT(".bin")))));
        if (!Writers[J]) return false;
    }
    FString Times=TEXT("rep,frame,pose,gravity,inertia,instant,normal,full,coarse,absolute\n");
    FString Checks=TEXT("rep,variant,crc\n");
    for (int32 Rep=1;Rep<=3;++Rep)
    {
        FMovement Motion[Modes]{};
        uint32 Crc[Modes+2]{};
        auto Record=[&](int32 J,TArray<P>& Points)
        {
            const int32 Bytes=sizeof(P)*Points.Num();
            Crc[J]=FCrc::MemCrc32(Points.GetData(),Bytes,Crc[J]);
            if (Rep==1) Writers[J]->Serialize(Points.GetData(),Bytes);
        };
        for (int32 I=0;I<D.Steps;++I)
        {
            double T=FPlatformTime::Seconds();
            D.Pose(I,X,Normals,ActiveNormals);
            Times+=FString::Printf(TEXT("%d,%d,%.6f"),Rep,I,1.e3*(FPlatformTime::Seconds()-T));
            Record(Modes,X); Record(Modes+1,ActiveNormals);
            for (int32 J=0;J<Modes;++J)
            {
                T=FPlatformTime::Seconds();
                Motion[J].Step(D,I,EMode(J),ActiveNormals,Delta);
                Times+=FString::Printf(TEXT(",%.6f"),1.e3*(FPlatformTime::Seconds()-T));
                Record(J,Delta);
            }
            Times+=TEXT("\n");
        }
        for (int32 J=0;J<Modes+2;++J) Checks+=FString::Printf(TEXT("%d,%s,%u\n"),Rep,Names[J],Crc[J]);
    }
    for (auto& Writer:Writers) if (!Writer->Close()) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_KIN_BODY %s load_ms=%.4f seconds=%.3f MiB=%.2f"),*Id,Load,FPlatformTime::Seconds()-Start,double(FPlatformMemory::GetStats().UsedPhysical)/1048576.);
    return FFileHelper::SaveStringToFile(Times,*(Dir/(Id+TEXT("_timing.csv"))),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
        && FFileHelper::SaveStringToFile(Checks,*(Dir/(Id+TEXT("_crc.csv"))),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

bool Run(const FString& Dir)
{
    TArray<FString> Ids;
    if (!FFileHelper::LoadFileToStringArray(Ids,*(Dir/TEXT("figures.txt"))) || !Ids.Num()) return false;
    for (const FString& Id:Ids) if (Id.Len()!=1 || !FChar::IsAlpha(Id[0]) || !Body(Dir,Id)) return false;
    return true;
}
}
