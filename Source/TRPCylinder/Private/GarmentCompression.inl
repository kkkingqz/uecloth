// Local stage 5 probe. Coordinates and displacement are in cm, positive depth points inward.
namespace HybridCloth
{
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
            const float Pressure=S.Face<0 ? 0.f:S.Weight*(PressureCap ? PressureCap[I] : In.Cap[I])*.86f*Strain[S.Face];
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
            else Pool[I]=.55f*Area[I]*Load[I];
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
                    if (Sum[E.I]>1.e-7f) Pool[E.J]+=.55f*Load[E.I]*Area[E.I]*Free[E.J]/Sum[E.I];
                for (int32 I:Active) Load[I]-=FMath::Min(Pool[I],Free[I]);
            }
        }
        for (int32 I:Active)
        {
            const FSample& S=Contact[I];
            const float Target=FMath::Clamp(Load[I],-.32f*In.Cap[I],In.Cap[I]);
            const float Filter=FMath::Lerp(Previous[I],Target,Target>Previous[I]?.32f:.16f);
            Depth[I]=FMath::Clamp(FMath::Max(Filter,S.Face<0?-.5f:-S.Gap*S.Weight),-.32f*In.Cap[I],In.Cap[I]);
        }
    }
    void Feedback()
    {
        Mass.Init(0,D.N); Correction.Init(0,D.N);
        for (int32 I:Active)
        {
            const FSample& S=Contact[I];
            if (S.Face<0) continue;
            const FFace F=In.Cloth[S.Face];
            const int32 Ids[]={F.A,F.B,F.C};
            // Follow newly freed space, push out at residual contact. Absolute correction to glide.
            for (int32 K=0;K<3;++K)
            {
                const int32 J=Ids[K];
                const float Weight=S.Bary[K]*S.Weight*Area[I];
                const float Limit=Offset[J]+S.Gap+Depth[I]-.24f;
                Correction[J]+=Weight*FMath::Min(.78f*Depth[I],Limit);
                Mass[J]+=Weight;
            }
        }
        for (int32 J=0;J<D.N;++J) Correction[J]/=(.32f+Mass[J]);
        Mass.Init(0,D.N);
        for (FLink E:D.Links) Mass[E.I]+=Correction[E.J];
        for (int32 J=0;J<D.N;++J)
            Offset[J]=FMath::Clamp(.56f*Correction[J]+.44f*Mass[J]/FMath::Max(1.f,Count[J]),-.35f,.5f);
    }
    TArray<float> Count;
    void Step(FDriver& Driver,const V* Body,bool FeedbackOn,bool ReturnVolume,bool Cheap,int32 Passes,bool Removed)
    {
        Prepare(Body,Cheap || Removed);
        if (Removed)
        {
            for (int32 I:Active) Depth[I]*=.84f;
            Offset.Init(0,D.N);
        }
        else
        {
            if (!Count.Num()) Count=Driver.Degree;
            const TArray<V>& Base=Driver.X;
            TArray<V> Trial;
            if (FeedbackOn && !Cheap) Offset.Init(0,D.N);
            for (int32 K=0;K<Passes;++K)
            {
                Gather(Body,K==0?Base:Trial,Cheap);
                if (Cheap) break;
                Compress(ReturnVolume);
                if (!FeedbackOn) break;
                Feedback();
                if (K+1<Passes)
                {
                    Trial.SetNumUninitialized(D.N);
                    for (int32 I=0;I<D.N;++I) Trial[I]=Base[I]-Offset[I]*Outward[I];
                }
            }
            if (FeedbackOn)
                for (int32 I=0;I<D.N;++I) Driver.X[I]-=Offset[I]*Outward[I];
        }
        for (int32 I:Active) Skin[I]-=Depth[I]*Normal[I];
    }
};
}
bool CheckCompression(const FString& Dir)
{
    FString Input,Track;
    if (!FParse::Value(FCommandLine::Get(),TEXT("HybridInput="),Input) ||
        !FParse::Value(FCommandLine::Get(),TEXT("HybridTrack="),Track)) return false;
    const double Start=FPlatformTime::Seconds();
    FData D;
    Compression::FInput Mesh;
    if (!D.Load(Input,Track) || !Mesh.Read(Dir,D.N)) return false;
    const double LoadMs=1000*(FPlatformTime::Seconds()-Start);
    const TCHAR* Names[]={TEXT("T0"),TEXT("S2_T1"),TEXT("B3_T1"),TEXT("B3_T1x2"),TEXT("S2_T2"),TEXT("B3_T2"),TEXT("LOD_T2")};
    FString Log=TEXT("mode,record,repeat,frame,load_ms,init_ms,cpu_ms,rss_mb,depth_mm,rise_mm,area_load_ml,offset_mm,crc\n");
    for (int32 Mode=0;Mode<7;++Mode)
    {
        const FString Out=Dir/Names[Mode];
        if (!IFileManager::Get().MakeDirectory(*Out,true)) return false;
        for (int32 Record=1;Record>=0;--Record)
        for (int32 Rep=1;Rep<=3;++Rep)
        {
            const double Init=FPlatformTime::Seconds();
            FDriver Driver(D,2);
            Compression::FResponse Layer(Mesh,D);
            const double InitMs=1000*(FPlatformTime::Seconds()-Init);
            TUniquePtr<FArchive> Garment,Body;
            if (Record)
            {
                Garment.Reset(IFileManager::Get().CreateFileWriter(*(Out/FString::Printf(TEXT("trace_%d.bin"),Rep))));
                Body.Reset(IFileManager::Get().CreateFileWriter(*(Out/FString::Printf(TEXT("body_%d.bin"),Rep))));
                if (!Garment || !Body) return false;
            }
            uint32 Hash=0;
            const double Memory=double(FPlatformMemory::GetStats().UsedPhysical)/1048576.;
            for (int32 I=0;I<=960;++I)
            {
                const int32 Frame=FMath::Min(I,720);
                const V* Rigid=Mesh.Frames.GetData()+Frame*Mesh.N;
                const double Begin=FPlatformTime::Seconds();
                Driver.Tick(Frame);
                if (Mode) Layer.Step(Driver,Rigid,Mode>=2 && Mode!=4,Mode>=4,Mode==6 && I>300 && I<=450,
                                      Mode==3?2:1,I>720 && I<=840);
                for (int32 J=0;J<D.Weld.Num();++J) Driver.Visible[J]=Driver.X[D.Weld[J]];
                const double Ms=1000*(FPlatformTime::Seconds()-Begin);
                const V* Current=Mode?Layer.Skin.GetData():Rigid;
                float Depth=0,Rise=0,Offset=0;
                double Load=0;
                for (int32 J:Layer.Active)
                {
                    if (Current[J].ContainsNaN()) return false;
                    Depth=FMath::Max(Depth,Layer.Depth[J]);
                    Rise=FMath::Max(Rise,-Layer.Depth[J]);
                    Load+=Layer.Area[J]*FMath::Max(0.f,Layer.Depth[J]);
                }
                for (int32 J=0;J<D.N;++J)
                {
                    if (Driver.X[J].ContainsNaN()) return false;
                    Offset=FMath::Max(Offset,FMath::Abs(Layer.Offset[J]));
                }
                if (Record)
                {
                    Garment->Serialize(Driver.X.GetData(),sizeof(V)*D.N);
                    Body->Serialize(const_cast<V*>(Current),sizeof(V)*Mesh.N);
                }
                Hash=FCrc::MemCrc32(Driver.Visible.GetData(),sizeof(V)*D.Weld.Num(),Hash);
                Hash=FCrc::MemCrc32(Current,sizeof(V)*Mesh.N,Hash);
                Log+=FString::Printf(TEXT("%s,%d,%d,%d,%.5f,%.5f,%.6f,%.2f,%.8f,%.8f,%.8f,%.6f,%u\n"),
                    Names[Mode],Record,Rep,I,LoadMs,InitMs,Ms,Memory,10*Depth,10*Rise,Load,10*Offset,Hash);
            }
            if (Record && (!Garment->Close() || !Body->Close())) return false;
        }
        UE_LOG(LogTemp,Display,TEXT("Compression finished %s"),Names[Mode]);
        if (!FFileHelper::SaveStringToFile(Log,*(Out/TEXT("profile.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        Log=Log.Left(Log.Find(TEXT("\n"))+1);
    }
    return true;
}
}
#include "SleeveMotion.inl"
