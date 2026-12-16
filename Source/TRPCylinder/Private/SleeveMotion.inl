#include "SleeveLength.h"

// Stage 6. No visual observations participate in the mechanical bound.
namespace HybridCloth::Motion
{
struct FArm
{
    V Pivot,Axis;
    float Rest=0;
    TArray<V> Body;
    TArray<int32> Child,Ids;
    TArray<float> Weights;
    bool Read(const FString& Cache)
    {
        FStream S;
        int32 H[3];
        if (!S.Load(Cache/TEXT("arm.bin")) || !S.Read(H,3) || H[0]!=13718 || H[2]!=104 ||
            !S.Read(&Pivot,1) || !S.Read(&Axis,1) || !S.Read(&Rest,1) || !S.Take(Child,H[2]) ||
            !S.Take(Body,H[0]) || !S.Take(Ids,8*H[0]) || !S.Take(Weights,8*H[0])) return false;
        for (int32 I:Ids) if (!Child.IsValidIndex(I)) return false;
        return S.Offset==S.Data.Num();
    }
    void Skin(const FBone* M,TArray<V>& X) const
    {
        for (int32 I=0;I<Body.Num();++I)
        {
            V Sum(0);
            for (int32 J=I*8;J<(I+1)*8;++J) Sum+=M[Ids[J]].Apply(Body[I])*Weights[J];
            X[I]=Sum;
        }
    }
    void Correct(FBone* M,int32 Upper,float Degrees) const
    {
        if (Degrees==0) return;
        const V Center=M[Upper].Apply(Pivot);
        const FQuat4f Q(M[Upper].Rotate(Axis).GetSafeNormal(),FMath::DegreesToRadians(Degrees));
        for (int32 I=0;I<Child.Num();++I) if (Child[I])
            for (int32 C=0;C<4;++C)
            {
                auto& R=M[I].R;
                V Col(R[0][C],R[1][C],R[2][C]);
                Col=C==3 ? Center+Q.RotateVector(Col-Center):Q.RotateVector(Col);
                for (int32 J=0;J<3;++J) R[J][C]=Col[J];
            }
    }
};

struct FModel
{
    FArm Arm;
    FData D;
    Compression::FInput Skin;
    SleeveLength::FTable Table;
    bool Load(const FString& Root,const FString& Track,const FString& Cache,int32 Size)
    {
        const FString Base=FString::FromInt(Size);
        if (!D.Load(Root/(Base+TEXT(".bin")),Root/(Track+TEXT(".bin"))) ||
            !Arm.Read(Cache) || Arm.Child.Num()!=D.Bones ||
            !Table.Read(Cache/(Base+TEXT("_budget.bin")),D.N)) return false;
        FStream S;
        int32 H[4];
        if (!S.Load(Cache/(Base+TEXT("_contact.bin"))) || !S.Read(H,4) || H[0]!=Arm.Body.Num()) return false;
        Skin.N=H[0];
        if (!S.Take(Skin.Cap,H[0]) || !S.Take(Skin.Body,H[1]) || !S.Take(Skin.Edges,H[2]) ||
            !S.Take(Skin.Cloth,H[3]) || !S.Take(Skin.Inverse,H[3]) || S.Offset!=S.Data.Num()) return false;
        for (auto T:Skin.Body)
            if (!Skin.Cap.IsValidIndex(T.A) || !Skin.Cap.IsValidIndex(T.B) || !Skin.Cap.IsValidIndex(T.C)) return false;
        for (auto T:Skin.Cloth)
            if (!D.Rest.IsValidIndex(T.A) || !D.Rest.IsValidIndex(T.B) || !D.Rest.IsValidIndex(T.C)) return false;
        for (auto E:Skin.Edges) if (!Skin.Cap.IsValidIndex(E.I) || !Skin.Cap.IsValidIndex(E.J)) return false;
        return true;
    }
};
struct FState
{
    const FModel& Model;
    FData Data;
    FDriver Driver;
    Compression::FDriverResponse Tissue;
    TArray<V> Rigid;
    float Limit=0,Actual=0,Reserve=0,Baked=0,Live=0,Takeup=0,Indent=0,Projected=0;
    bool Dressed;
    FState(const FModel& M,float Tape,bool Wear):Model(M),Data(M.D),Driver(Data,2),Tissue(M.Skin,Data),
        Limit(Tape),Dressed(Wear)
    {
        Rigid.SetNumUninitialized(M.Skin.N);
    }
    FBone* Skeleton(int32 I){return Data.Poses.GetData()+I*Data.Bones;}
    // Invert the envelope only for the explicit inextensible guide. Knit capacity remains unknown.
    void Resolve(int32 I)
    {
        const auto& K=Model.Table.Keys;
        const float Requested=Model.D.Angles[I].X;
        auto Lower=[&](float A){return FMath::Clamp(FMath::FloorToInt(A/4),0,K.Num()-2);};
        const int32 Id=Lower(Requested);
        Actual=Requested;
        Reserve=0;
        if (Limit>0)
        {
            Reserve=Limit-FMath::Lerp(K[Id].Minimum,K[Id+1].Minimum,(Requested-K[Id].Angle)/4);
            if (Reserve<0)
            {
                int32 J=Id;
                while (J>0 && K[J].Minimum>Limit) --J;
                Actual=K[J].Angle+4*(Limit-K[J].Minimum)/(K[J+1].Minimum-K[J].Minimum);
            }
        }
        const int32 J=Lower(Actual);
        const float T=(Actual-K[J].Angle)/4;
        Baked=0;
        if (Dressed) for (int32 L=0;L<9;++L)
            Baked=FMath::Max(Baked,FMath::Lerp(K[J].Lengths[L],K[J+1].Lengths[L],T));
        Data.Angles[I].X=Actual;
        FBone* M=Skeleton(I);
        FMemory::Memcpy(M,Model.D.Poses.GetData()+I*Data.Bones,sizeof(FBone)*Data.Bones);
        Model.Arm.Correct(M,Data.Upper,Actual-Requested);
        // A sliding end stop and compressible guide liner. Track the free end even without drawing.
        if (Limit>0)
        {
            const float Arc=Model.Arm.Rest+FMath::DegreesToRadians(Actual);
            const float Need=160+65*Arc-Limit;
            Takeup=FMath::Clamp(FMath::Max(Need,Takeup*.915f),0.f,15.f);
            Indent=FMath::Clamp((Need-Takeup)/Arc,0.f,3.f);
        }
    }
    void Step(int32 I,bool Signal,int32 Level,float View)
    {
        Resolve(I);
        Live=-1;
        if (Dressed && (Signal || Level))
        {
            Driver.Tick(I);
            if (Signal) Live=Model.Table.Measure([&](int32 J){return Driver.X[J];});
        }
        if (Level)
        {
            Model.Arm.Skin(Skeleton(I),Rigid);
            if (Dressed)
            {
                if (Level==2) Tissue.Step(Driver,Rigid.GetData(),false,false,false,1,false);
                for (int32 J=0;J<Data.Weld.Num();++J) Driver.Visible[J]=Driver.X[Data.Weld[J]];
            }
            const V Right(FMath::Cos(View),FMath::Sin(View),0);
            const TArray<V>& Points=Dressed?Driver.Visible:Rigid;
            Projected=-FLT_MAX;
            for (const V& P:Points) Projected=FMath::Max(Projected,P|Right);
        }
    }
};

bool Capture(const FModel& M,const FString& Out,int32 Kind)
{
    const bool Wear=Kind!=0;
    const float Length=Kind==3?240.f:Kind==4?270.f:0.f;
    if (!IFileManager::Get().MakeDirectory(*Out,true)) return false;
    FString Log=TEXT("repeat,frame,request,angle,reserve_mm,c1_mm,live_mm,slide_mm,takeup_mm,indent_mm,ms,bones,cloth,skin\n");
    for (int32 Rep=1;Rep<=3;++Rep)
    {
        FState S(M,Length,Wear);
        TUniquePtr<FArchive> Bones,Body,Cloth,Soft;
        if (Rep==1)
        {
            auto File=[&](const TCHAR* Name){return IFileManager::Get().CreateFileWriter(*(Out/Name));};
            Bones.Reset(File(TEXT("bones.bin")));
            Body.Reset(File(TEXT("rigid.bin")));
            if (!Bones || !Body) return false;
            if (Wear)
            {
                Cloth.Reset(File(TEXT("trace_1.bin")));
                Soft.Reset(File(TEXT("body_1.bin")));
                if (!Cloth || !Soft) return false;
            }
        }
        for (int32 I=0;I<=720;++I)
        {
            const double Start=FPlatformTime::Seconds();
            S.Step(I,true,2,0);
            const double Time=1.e3*(FPlatformTime::Seconds()-Start);
            const int32 Bytes=M.D.Bones*sizeof(FBone),N=M.Skin.N*sizeof(V);
            if (Rep==1)
            {
                Bones->Serialize(S.Skeleton(I),Bytes);
                Body->Serialize(S.Rigid.GetData(),N);
                if (Wear)
                {
                    Cloth->Serialize(S.Driver.X.GetData(),M.D.N*sizeof(V));
                    Soft->Serialize(S.Tissue.Skin.GetData(),N);
                }
            }
            if (!FMath::IsFinite(S.Live) || !FMath::IsFinite(S.Projected)) return false;
            const uint32 A=FCrc::MemCrc32(S.Skeleton(I),Bytes);
            const uint32 B=Wear?FCrc::MemCrc32(S.Driver.X.GetData(),M.D.N*sizeof(V)):0;
            const uint32 C=FCrc::MemCrc32(Wear?S.Tissue.Skin.GetData():S.Rigid.GetData(),N);
            Log+=FString::Printf(TEXT("%d,%d,%.7f,%.7f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%u,%u,%u\n"),
                Rep,I,M.D.Angles[I].X,S.Actual,S.Reserve,S.Baked,S.Live,10*S.Driver.Slide,S.Takeup,S.Indent,Time,A,B,C);
        }
        for (FArchive* File:{Bones.Get(),Body.Get(),Cloth.Get(),Soft.Get()}) if (File && !File->Close()) return false;
    }
    return FFileHelper::SaveStringToFile(Log,*(Out/TEXT("motion.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
bool Bench(const FModel& M,const FString& Dir)
{
    const TCHAR* Labels[]={TEXT("C1"),TEXT("C2"),TEXT("full"),TEXT("camera"),TEXT("budget")};
    TArray<uint32> Reference;
    Reference.Init(0,721);
    for (int32 Count:{1,2,4})
    for (int32 Variant=0;Variant<5;++Variant)
    {
        FString Log=TEXT("repeat,frame,count,full,low,off,forced,ms,rss_mib,first_angle,first_live,first_view,crc\n");
        for (int32 Rep=1;Rep<=3;++Rep)
        {
            TArray<TUniquePtr<FState>> People;
            for (int32 J=0;J<Count;++J) People.Add(MakeUnique<FState>(M,240,true));
            const double Memory=FPlatformMemory::GetStats().UsedPhysical/1048576.;
            for (int32 I=0;I<=720;++I)
            {
                int32 Levels[3]={};
                const bool Force=Variant==4 && I>=321 && I<=450;
                const double Start=FPlatformTime::Seconds();
                for (int32 J=0;J<Count;++J)
                {
                    int32 Level=Variant<2?0:2;
                    float View=0;
                    if (Variant==3)
                    {
                        Level=(I/45+J)%3;
                        View=I*.045f+J;
                    }
                    if (Variant==4 && (Force || (FPlatformTime::Seconds()-Start)>.004)) Level=0;
                    ++Levels[Level];
                    People[J]->Step(I,Variant!=0,Level,View);
                }
                const double Ms=1000*(FPlatformTime::Seconds()-Start);
                for (const auto& P:People)
                {
                    const uint32 Hash=FCrc::MemCrc32(P->Skeleton(I),M.D.Bones*sizeof(FBone));
                    if (Count==1 && Variant==0 && Rep==1) Reference[I]=Hash;
                    else if (Reference[I]!=Hash) return false;
                }
                Log+=FString::Printf(TEXT("%d,%d,%d,%d,%d,%d,%d,%.8f,%.2f,%.7f,%.6f,%.6f,%u\n"),
                    Rep,I,Count,Levels[2],Levels[1],Levels[0],int(Force),Ms,Memory,People[0]->Actual,
                    People[0]->Live,People[0]->Projected,Reference[I]);
            }
        }
        const FString Name=FString::Printf(TEXT("%s_%d.csv"),Labels[Variant],Count);
        if (!FFileHelper::SaveStringToFile(Log,*(Dir/Name),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    }
    return true;
}
bool Run(const FString& Dir)
{
    FString Loose,Tight,Cache,Mode;
    if (!FParse::Value(FCommandLine::Get(),TEXT("LooseRoot="),Loose) ||
        !FParse::Value(FCommandLine::Get(),TEXT("TightRoot="),Tight) ||
        !FParse::Value(FCommandLine::Get(),TEXT("LengthCache="),Cache) ||
        !FParse::Value(FCommandLine::Get(),TEXT("MotionMode="),Mode)) return false;
    if (Mode==TEXT("benchmark"))
    {
        FModel M;
        return M.Load(Loose,TEXT("common"),Cache,34) && Bench(M,Dir);
    }
    if (Mode!=TEXT("movement")) return false;
    const TCHAR* Names[]={TEXT("bare"),TEXT("loose"),TEXT("tight"),TEXT("guide"),TEXT("long")};
    for (FString Track:{FString(TEXT("common")),FString(TEXT("paths"))})
    {
        FModel A,B;
        if (!A.Load(Loose,Track,Cache,34) || !B.Load(Tight,Track,Cache,30)) return false;
        for (int32 K=0;K<5;++K)
        {
            const FString Out=Dir/(Track+TEXT("_")+Names[K]);
            if (!Capture(K==2?B:A,Out,K)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_MOTION_SAVED %s"),*Out);
        }
    }
    return true;
}
}

// Stage 7 uses the same capture path for every cut. Closure belongs to the fitted item.
namespace HybridCloth::Motion
{
bool CheckShirts(const FString& Dir)
{
    FString Inputs;
    if (!FParse::Value(FCommandLine::Get(),TEXT("ShirtFits="),Inputs)) return false;
    for (const TCHAR* Item:{TEXT("teagan"),TEXT("closed"),TEXT("relaxed"),TEXT("open")})
    {
        const FString Root=Inputs/(FString(Item)+TEXT("_1"))/TEXT("paths");
        for (const TCHAR* Track:{TEXT("common"),TEXT("paths")})
        {
            const FString Name=FString(Track)+TEXT("_")+Item;
            FModel Model;
            if (!Model.Load(Root,Track,Root,34) || !Capture(Model,Dir/Name,1)) return false;
            UE_LOG(LogTemp,Display,TEXT("TRP_SHIRT_SAVED %s"),*Name);
        }
    }
    return CheckWardrobe(Dir);
}
}
