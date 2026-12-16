#pragma once
// Shared by headless garment experiments and the packaged fitting room.
#include "Garment/TissueMovement.h"

namespace HybridCloth
{
struct FStream
{
    TArray<uint8> Data;
    int64 Offset = 0;
    bool Load(const FString& Path) { return FFileHelper::LoadFileToArray(Data,*Path); }
    template<class T> bool Read(T* Dst, int32 Count)
    {
        const int64 Bytes = int64(sizeof(T))*Count;
        if (Count < 0 || Offset+Bytes > Data.Num()) return false;
        FMemory::Memcpy(Dst, Data.GetData()+Offset, Bytes);
        Offset += Bytes;
        return true;
    }
    template<class T> bool Take(TArray<T>& A,int32 Count)
    {
        if (Count < 0 || int64(sizeof(T))*Count > Data.Num()-Offset) return false;
        A.SetNumUninitialized(Count);
        return Read(A.GetData(),Count);
    }
};

using V = FVector3f;
struct FBone
{
    float R[3][4];
    V Rotate(V P) const
    {
        return {R[0][0]*P.X+R[0][1]*P.Y+R[0][2]*P.Z,
                R[1][0]*P.X+R[1][1]*P.Y+R[1][2]*P.Z,
                R[2][0]*P.X+R[2][1]*P.Y+R[2][2]*P.Z};
    }
    V Apply(V P) const { return Rotate(P)+V(R[0][3],R[1][3],R[2][3]); }
};
struct FKey { V Delta; float Gap; };
struct FVertex { float Sleeve,Hem,Ease,Gap; };
struct FLink { int32 I,J; };
struct FData
{
    int32 N=0, Bones=0, Upper=0, Lower=0, Counts[3]={};
    V Axis;
    TArray<V> Rest, Twist, Angles;
    TArray<int32> Ids, Weld;
    TArray<float> Weights, Grid;
    TArray<FVertex> Map;
    TArray<FKey> Keys;
    TArray<FLink> Links;
    TArray<FBone> Poses;

    bool Load(const FString& Path,const FString& Track)
    {
        FStream A,B;
        int32 H[6],T[4];
        if (!A.Load(Path) || !B.Load(Track) || !A.Read(H,6) || !B.Read(T,4)) return false;
        N=H[0]; Bones=T[1]; Upper=T[2]; Lower=T[3];
        if (N<=0 || N>100000 || T[0]!=721 || Bones<=0 || Bones>1024 ||
            Upper<0 || Upper>=Bones || Lower<0 || Lower>=Bones) return false;
        int32 Total=0;
        for (int32 K=0; K<3; ++K)
        {
            if (H[K+3]<=0 || H[K+3]>100) return false;
            Total+=(Counts[K]=H[K+3]);
        }
        if (!A.Take(Grid,Total) || !A.Read(&Axis,1) || !A.Take(Rest,N) || !A.Take(Ids,N*8) ||
            !A.Take(Weights,N*8) || !A.Take(Weld,H[2]) || !A.Take(Links,H[1]) || !A.Take(Map,N) ||
            !A.Take(Twist,N) || !A.Take(Keys,N*Total) || !B.Take(Angles,T[0]) ||
            !B.Take(Poses,T[0]*Bones) || A.Offset!=A.Data.Num() || B.Offset!=B.Data.Num()) return false;
        for (int32 I:Ids) if (I<0 || I>=Bones) return false;
        for (int32 I:Weld) if (!Rest.IsValidIndex(I)) return false;
        for (FLink E:Links) if (!Rest.IsValidIndex(E.I) || !Rest.IsValidIndex(E.J)) return false;
        return true;
    }
};

namespace Compression
{
struct FFace { int32 A,B,C; };
struct FUV { float A,B,C,D; };
struct FInput
{
    int32 N=0;
    TArray<float> Cap;
    TArray<FFace> Body,Cloth;
    TArray<FLink> Edges;
    TArray<FUV> Inverse;
    TArray<V> Frames;
    bool Read(const FString& Dir, int32 Count)
    {
        FStream S,T;
        int32 H[4];
        if (!S.Load(Dir/TEXT("contact.bin")) || !S.Read(H,4) || H[0]<1 || H[0]>100000) return false;
        N=H[0];
        if (!S.Take(Cap,N) || !S.Take(Body,H[1]) || !S.Take(Edges,H[2]) ||
            !S.Take(Cloth,H[3]) || !S.Take(Inverse,H[3]) || S.Offset!=S.Data.Num() ||
            !T.Load(Dir/TEXT("skin.bin")) || !T.Take(Frames,N*721) || T.Offset!=T.Data.Num()) return false;
        auto Valid=[](FFace F,int32 Size){return F.A>=0 && F.A<Size && F.B>=0 && F.B<Size && F.C>=0 && F.C<Size;};
        for (FFace F:Body) if (!Valid(F,N)) return false;
        for (FFace F:Cloth) if (!Valid(F,Count)) return false;
        for (FLink E:Edges) if (!Cap.IsValidIndex(E.I) || !Cap.IsValidIndex(E.J)) return false;
        return true;
    }
};

struct FSample
{
    int32 Face=-1;
    float Distance2=.85f*.85f,Gap=0,Weight=0;
    V Bary=V::ZeroVector;
};

struct FResponse
{
    // Defaults from T2. Factors are per fixed step.
    float PressureScale=.86f, ReturnFraction=.55f, Attack=.32f, Recovery=.16f;
    const FInput& In;
    const FData& D;
    TArray<int32> Grid,Next,Active;
    TArray<float> Area,Degree,Depth,Previous,Load,Temp,Pool,Free,Sum,Offset,Mass,Correction,Strain;
    TArray<V> Normal,Outward,Skin;
    TArray<FSample> Contact;
    FResponse(const FInput& Source,const FData& Data):In(Source),D(Data)
    {
        Grid.SetNumUninitialized(32*32*32);
        Next.SetNumUninitialized(In.N);
        for (auto* P:{&Area,&Degree,&Depth,&Previous,&Load,&Temp,&Pool,&Free,&Sum}) P->Init(0,In.N);
        for (auto* P:{&Offset,&Mass,&Correction}) P->Init(0,D.N);
        Strain.Init(0,In.Cloth.Num());
        Normal.Init(V(0),In.N);
        Outward.Init(V(0),D.N);
        Skin.SetNumUninitialized(In.N);
        Contact.SetNum(In.N);
        for (FLink E:In.Edges) Degree[E.I]++;
        for (int32 I=0;I<In.N;++I) if (In.Cap[I]>0) Active.Add(I);
    }
    static int32 Cell(float X){return FMath::FloorToInt(X*.5f);}
    static int32 Bin(int32 X,int32 Y,int32 Z){return (X&31)+32*(Y&31)+1024*(Z&31);}
    void Prepare(const V* Body,bool Cheap)
    {
        FMemory::Memcpy(Skin.GetData(),Body,In.N*sizeof(V));
        FMemory::Memzero(Normal.GetData(),In.N*sizeof(V));
        for (FFace F:In.Body)
        {
            const V N=(Body[F.B]-Body[F.A])^(Body[F.C]-Body[F.A]);
            Normal[F.A]+=N; Normal[F.B]+=N; Normal[F.C]+=N;
        }
        if (!Cheap) FMemory::Memset(Grid.GetData(),255,Grid.Num()*sizeof(int32));
        for (int32 I:Active)
        {
            Area[I]=Normal[I].Size()/6;
            Normal[I].Normalize();
            Previous[I]=Depth[I];
            if (Cheap) continue;
            const V P=Body[I];
            int32& Head=Grid[Bin(Cell(P.X),Cell(P.Y),Cell(P.Z))];
            Next[I]=Head;
            Head=I;
        }
    }
    void Gather(const V* Body,const TArray<V>& X,bool Cheap,bool WeftOnly=false)
    {
        for (int32 I:Active) Contact[I]=FSample();
        FMemory::Memzero(Outward.GetData(),D.N*sizeof(V));
        for (int32 K=0;K<In.Cloth.Num();++K)
        {
            const FFace F=In.Cloth[K];
            const V A=X[F.A],B=X[F.B],C=X[F.C],U=B-A,W=C-A,N=U^W;
            Outward[F.A]+=N; Outward[F.B]+=N; Outward[F.C]+=N;
            if (Cheap) continue;
            const FUV R=In.Inverse[K];
            const V Weft=U*R.A+W*R.B,Warp=U*R.C+W*R.D;
            const float L=Weft|Weft,M=Warp|Warp,H=Warp|Weft;
            const float Stretch2=WeftOnly ? L : .5f*(L+M+FMath::Sqrt((L-M)*(L-M)+4*H*H));
            Strain[K]=FMath::Clamp((FMath::Sqrt(Stretch2)-1.f)*6,0.f,1.f);
            const V Low=A.ComponentMin(B).ComponentMin(C)-V(.85f), High=A.ComponentMax(B).ComponentMax(C)+V(.85f);
            const float Inv=1/FMath::Max(1.e-12f,N.SizeSquared());
            for (int32 Z=Cell(Low.Z);Z<=Cell(High.Z);++Z)
            for (int32 Y=Cell(Low.Y);Y<=Cell(High.Y);++Y)
            for (int32 X0=Cell(Low.X);X0<=Cell(High.X);++X0)
            for (int32 I=Grid[Bin(X0,Y,Z)];I>=0;I=Next[I])
            {
                const V P=Body[I];
                if (P.X<Low.X || P.X>High.X || P.Y<Low.Y || P.Y>High.Y || P.Z<Low.Z || P.Z>High.Z) continue;
                if ((Normal[I]|N)<=0) continue;
                const V Q(FMath::ClosestPointOnTriangleToPoint(FVector(P),FVector(A),FVector(B),FVector(C)));
                const float Dist=(Q-P).SizeSquared();
                FSample& S=Contact[I];
                if (Dist>=S.Distance2) continue;
                const float B1=(((Q-A)^W)|N)*Inv,B2=((U^(Q-A))|N)*Inv;
                S.Face=K; S.Bary=V(1-B1-B2,B1,B2);
                S.Distance2=Dist;
                S.Gap=(Q-P)|Normal[I];
                S.Weight=FMath::Clamp((.85f-FMath::Sqrt(Dist))/.48f,0.f,1.f);
            }
        }
        for (V& P:Outward) P.Normalize();
    }
    void Relax(TArray<float>& Field,float Ratio)
    {
        FMemory::Memzero(Temp.GetData(),Temp.Num()*sizeof(float));
        for (FLink E:In.Edges) Temp[E.I]+=Field[E.J];
        for (int32 I:Active) Field[I]+=Ratio*(Temp[I]/Degree[I]-Field[I]);
    }
    void Compress(bool ReturnVolume, const float* PressureCap=nullptr, const TArray<int32>* Zone=nullptr)
    {
        for (int32 I:Active)
        {
            const FSample& S=Contact[I];
            const float Pressure=S.Face<0 ? 0.f:S.Weight*(PressureCap ? PressureCap[I] : In.Cap[I])*PressureScale*Strain[S.Face];
            Load[I]=FMath::Max(Pressure,-S.Gap*S.Weight);
        }
        Resolve(ReturnVolume,Zone);
    }
    // Static Anny surface. Route volume (cm^3) down the graph distance to
    // unloaded skin. Unsupported volume is discarded at capacity or range.
    TArray<uint8> Distance;
    void ToBoundary(const TArray<int32>& Zone)
    {
        constexpr int32 Range=4;
        Distance.Init(255,In.N);
        for (int32 I:Active)
        {
            if (!Zone[I]) continue;
            if (Contact[I].Face<0 && Load[I]<.01f && Free[I]>0) Distance[I]=0;
            else Pool[I]=ReturnFraction*Area[I]*Load[I];
        }
        for (int32 K=1;K<=Range;++K)
            for (FLink E:In.Edges)
                if (Distance[E.I]==255 && Distance[E.J]==K-1 && Zone[E.I]==Zone[E.J] && In.Cap[E.I]>0)
                    Distance[E.I]=uint8(K);
        for (int32 K=Range;K>=1;--K)
        {
            for (FLink E:In.Edges)
                if (Distance[E.I]==K && Distance[E.J]==K-1 && Zone[E.I]==Zone[E.J])
                    Sum[E.I]+=Area[E.J]*(K==1 ? Free[E.J] : 1.f);
            for (FLink E:In.Edges)
                if (Distance[E.I]==K && Distance[E.J]==K-1 && Zone[E.I]==Zone[E.J] && Sum[E.I]>1.e-7f)
                    Pool[E.J]+=Pool[E.I]*Area[E.J]*(K==1 ? Free[E.J] : 1.f)/Sum[E.I];
        }
        for (int32 I:Active)
            if (Distance[I]==0 && Area[I]>1.e-7f) Load[I]-=FMath::Min(Pool[I]/Area[I],Free[I]);
    }
    void Resolve(bool ReturnVolume,const TArray<int32>* Zone)
    {
        Relax(Load,.48f);
        Relax(Load,.35f);
        if (ReturnVolume)
        {
            // Scatter a fraction of displaced volume only towards less loaded neighbours.
            for (int32 I:Active)
            {
                Free[I]=FMath::Min(In.Cap[I]*.32f,FMath::Max(0.f,.18f-Load[I]*2));
                if (Contact[I].Face>=0) Free[I]=FMath::Min(Free[I],FMath::Max(0.f,Contact[I].Gap-.25f));
                Sum[I]=Pool[I]=0;
            }
            if (Zone) ToBoundary(*Zone);
            else
            {
                for (FLink E:In.Edges) Sum[E.I]+=Free[E.J]*Area[E.J];
                for (FLink E:In.Edges)
                    if (Sum[E.I]>1.e-7f) Pool[E.J]+=ReturnFraction*Load[E.I]*Area[E.I]*Free[E.J]/Sum[E.I];
                for (int32 I:Active) Load[I]-=FMath::Min(Pool[I],Free[I]);
            }
        }
        for (int32 I:Active)
        {
            const FSample& S=Contact[I];
            const float Target=FMath::Clamp(Load[I],-.32f*In.Cap[I],In.Cap[I]);
            const float Filter=FMath::Lerp(Previous[I],Target,Target>Previous[I]?Attack:Recovery);
            Depth[I]=FMath::Clamp(FMath::Max(Filter,S.Face<0?-.5f:-S.Gap*S.Weight),-.32f*In.Cap[I],In.Cap[I]);
        }
    }
};
}
}

namespace HybridCloth
{
struct FReleaseSkin
{
    FData Data;
    Compression::FInput In;
    TArray<float> PressureCap,BandMask;
    TArray<int32> Zones;
    int32 StepIndex=0;
    TUniquePtr<Compression::FResponse> T1;

    bool Load(const FString& Path, int32 Mode, int32 Count, int32 BodySize)
    {
        FStream S;
        int32 H[4];
        if (!S.Load(Path) || !S.Read(H,4) || H[0]!=BodySize || H[1]<=0 || H[2]<=0 || H[3]<=0) return false;
        In.N=BodySize;
        Data.N=Count;
        TArray<float> Deep;
        if (!S.Take(In.Cap,In.N) || !S.Take(Deep,In.N) || !S.Take(In.Body,H[1]) || !S.Take(In.Edges,H[2])
            || !S.Take(In.Cloth,H[3]) || !S.Take(In.Inverse,H[3]) || S.Offset!=S.Data.Num()) return false;
        for (auto E:In.Edges) if (!In.Cap.IsValidIndex(E.I) || !In.Cap.IsValidIndex(E.J)) return false;
        auto Valid=[](auto F,int32 N){return F.A>=0 && F.A<N && F.B>=0 && F.B<N && F.C>=0 && F.C<N;};
        for (auto F:In.Body) if (!Valid(F,BodySize)) return false;
        for (auto F:In.Cloth) if (!Valid(F,Count)) return false;
        for (int32 I=0; I<In.N; ++I)
        {
            if (Deep[I]<In.Cap[I] || In.Cap[I]<0) return false;

        }
        if (Mode==2) PressureCap=In.Cap;
        if (Mode>=2) In.Cap=MoveTemp(Deep);
        T1=MakeUnique<Compression::FResponse>(In,Data);
        return true;
    }
};
}

namespace HybridCloth
{
struct FMotionLayer
{
    FReleaseSkin Contact;
    TissueKinematics::FData Data;
    TissueKinematics::FMovement Movement;
    TArray<V> Base,Normals,ActiveNormals,Delta;
    TArray<float> Coord;
    int32 BandMode=0;
    // Optional presentation model. Offline studies retain the original integration.
    TFunction<void(int32,TissueKinematics::EMode,const float*)> VisualMotion;

    bool Load(const FString& Path,int32 Count,const TArray<V>& Body,int32 Mode,const FString& RigPath=FString())
    {
        BandMode=Mode;
        if (!Contact.Load(Path+TEXT(".skin"),1,Count,Body.Num()) ||
            !Data.Load(RigPath.IsEmpty() ? Path+TEXT(".input") : RigPath) || Data.N!=Body.Num()) return false;
        if (BandMode)
        {
            FStream S;
            if (!S.Load(Path+TEXT(".band")) || !S.Take(Contact.Zones,Data.N) ||
                !S.Take(Coord,Data.N) || S.Offset!=S.Data.Num()) return false;
        }
        Base.SetNumUninitialized(Data.N); Normals.SetNumUninitialized(Data.N);
        ActiveNormals.SetNumUninitialized(Data.A); Delta.SetNumUninitialized(Data.A);
        Data.Pose(0,Base,Normals,ActiveNormals);
        for (int32 I=0;I<Data.N;++I) if ((Base[I]-Body[I]).Size()>.0001f) return false;
        return true;
    }
    void Step(int32 Frame,const TArray<V>& Cloth,V* Output,float* Depth,float* Signals,bool Coupled=true,
              TissueKinematics::EMode Mode=TissueKinematics::EMode::Full)
    {
        auto& R=*Contact.T1;
        const bool Released=BandMode ? Frame>=1140 : Frame>1260;
        if (Released || BandMode==1 || (!BandMode && Cloth.IsEmpty()))
        {
            for (int32 I:R.Active) R.Depth[I]*=1.f-R.Recovery;
        }
        else if (Frame)
        {
            R.Prepare(Base.GetData(),BandMode!=0);
            if (BandMode)
            {
                const float U=FMath::Clamp((Frame-1104)/35.f,0.f,1.f);
                const float Centre=4.f*U*U*(3.f-2.f*U);
                for (int32 I:R.Active)
                    R.Load[I]=(FMath::Abs(Coord[I]-Centre)<=3.f ? R.PressureScale*FMath::Min(1.f,Frame/30.f) : 0.f)*R.In.Cap[I];
                R.Resolve(true,&Contact.Zones);
            }
            else
            {
                R.Gather(Base.GetData(),Cloth,false);
                R.Compress(true);
            }
        }
        constexpr int32 Count=TissueKinematics::Count;
        float Sum[Count]{};
        FMemory::Memzero(Signals,4*Count*sizeof(float));
        for (int32 K=0;K<Data.A;++K)
        {
            const int32 I=Data.Active[K];
            const float Ratio=R.In.Cap[I]>0 ? FMath::Max(R.Depth[I],0.f)/R.In.Cap[I] : 0;
            for (int32 J=0;J<Count;++J)
            {
                const float Weight=Data.Mask[K*Count+J];
                Signals[J]+=Weight*Ratio;
                Sum[J]+=Weight;
            }
        }
        for (int32 J=0;J<Count;++J) Signals[J]/=FMath::Max(Sum[J],1.e-6f);
        const int32 T=FMath::Min(Frame,1260);
        Data.Pose(T,Base,Normals,ActiveNormals);
        if (VisualMotion) VisualMotion(T,Mode,Coupled ? Signals : nullptr);
        else Movement.Step(Data,T,Mode,ActiveNormals,Delta,Coupled ? Signals : nullptr);
        for (int32 J=0;J<Count;++J)
            for (int32 K=0;K<3;++K) Signals[Count+3*J+K]=float(Movement.Q[J][K]);
        for (int32 K=0;K<Data.A;++K) Base[Data.Active[K]]+=Delta[K];
        R.Prepare(Base.GetData(),true);
        for (int32 I:R.Active) R.Skin[I]-=R.Depth[I]*R.Normal[I];
        FMemory::Memcpy(Output,R.Skin.GetData(),Data.N*sizeof(V));
        FMemory::Memcpy(Depth,R.Depth.GetData(),Data.N*sizeof(float));
    }
};
}
