// Static, fully dynamic garment on a kinematic Anny surface. Local fixtures only.
#include "ReleaseSkin.h"
#include "GarmentMotion.h"
#include "Async/Async.h"

namespace StockCloth
{
struct FRelease
{
    FMesh Mesh;
    FInput In;
    Chaos::FClothingSimulationConfig Config;
    FReleaseStep Skin;
    FMotionStep Motion;
    int32 MotionBand=0;
    FString Output;
    double Prep=0;
    int32 Mode=0,Variant=0;
    bool Band=false;
    FString Test;
    TArray<FVector3f> Guide;
    TArray<float> InitialDepth,WristWeights;

    bool Prepare(const FString& Dir,const FString& Line)
    {
        const double Start=FPlatformTime::Seconds();
        TArray<FString> Fields;
        Line.ParseIntoArray(Fields,TEXT("|"));
        if (Fields.Num()!=3 && Fields.Num()!=4) return false;
        if (Fields.Num()==4) Test=Fields[3];
        for (const FString& S:Fields)
            for (TCHAR C:S) if (!FChar::IsAlnum(C) && C!='_') return false;
        Mode=FCString::Atoi(*Fields[1]);
        if (Mode<0 || Mode>3) return false;
        const bool Moving=Test==TEXT("moving") || Test==TEXT("sliding") || Test==TEXT("openband");
        if (Moving)
        {
            MotionBand=Test==TEXT("moving") ? 0 : Test==TEXT("openband") ? 1 : 2;
            Test=TEXT("four");
        }
        Band=Test.StartsWith(TEXT("band"));
        if (Band || Test.StartsWith(TEXT("volume")))
        {
            if (Test.Len()!=(Band ? 5 : 7) || (Mode!=1 && Mode!=3)) return false;
            Variant=Test[Test.Len()-1]-'0';
            if (Variant<1 || Variant>3) return false;
        }
        else if (!Test.IsEmpty())
        {
            static const TArray<FString> Tests={
                TEXT("base"),TEXT("free"),TEXT("weightless"),TEXT("stiff"),TEXT("steps"),TEXT("wrist"),
                TEXT("cross"),TEXT("crossdeep"),TEXT("combined"),TEXT("equal"),TEXT("four"),TEXT("iter"),
                TEXT("eight"),TEXT("rigid8"),TEXT("cross8"),TEXT("wrist8")};
            if (!Tests.Contains(Test)) return false;
            const int32 Expected=Test==TEXT("rigid8") ? 0 : Test==TEXT("crossdeep") ? 3 : 1;
            if (Mode!=Expected) return false;
        }
        Output=Dir/Fields[2];
        FReader File(Dir/(Fields[0]+TEXT(".bin")));
        if (File.Bytes.Num()<16) return false;
        const auto H=File.Take<int32>(4);
        for (int32 Size:H) if (Size<=0 || Size>60000) return false;
        const int32 N=H[0];
        In.Cloth=File.Take<FVector3f>(N);
        In.Body=File.Take<FVector3f>(H[1]);
        In.BodyFaces=File.Take<uint32>(3*H[2]);
        Mesh.L.Indices=File.Take<uint32>(3*H[3]);
        Mesh.L.PatternPositions=File.Take<FVector2f>(3*H[3]);
        if (File.Offset!=File.Bytes.Num()) return false;
        for (uint32 I:In.BodyFaces) if (I>=uint32(H[1])) return false;
        // The 3D mesh is stitched. Keep a separate 2D coordinate for every corner.
        Mesh.L.PatternToWeldedIndices=Mesh.L.Indices;
        Mesh.L.Positions=In.Cloth;
        Mesh.L.Normals.Init(FVector3f::ZeroVector,N);
        Mesh.Limits.Init(150.f,N);
        for (int32 I=0;I<N;++I)
        {
            auto& Bone=Mesh.L.BoneData.AddDefaulted_GetRef();
            Bone.NumInfluences=1;
            Bone.BoneIndices[0]=0;
            Bone.BoneWeights[0]=1;
        }
        // Match total cloth mass to the pattern. Local mass shares still follow 3D area.
        const bool Eight=Variant || Test==TEXT("wrist8") || Test==TEXT("eight") || Test==TEXT("rigid8") || Test==TEXT("cross8");
        const bool Equal=Eight || Test==TEXT("equal") || Test==TEXT("four") || Test==TEXT("iter");
        double PatternArea=0,SpatialArea=0;
        for (int32 I=0;I<Mesh.L.Indices.Num();I+=3)
        {
            const uint32* T=Mesh.L.Indices.GetData()+I;
            for (int32 J=0;J<3;++J) if (T[J]>=uint32(N)) return false;
            const auto Normal=(In.Cloth[T[2]]-In.Cloth[T[0]])^(In.Cloth[T[1]]-In.Cloth[T[0]]);
            if (Equal)
            {
                const FVector2f* P=Mesh.L.PatternPositions.GetData()+I;
                const auto U=P[1]-P[0],V=P[2]-P[0];
                PatternArea+=FMath::Abs(U.X*V.Y-U.Y*V.X);
                SpatialArea+=Normal.Size();
            }
            for (int32 J=0;J<3;++J)
            {
                Mesh.L.Normals[T[J]]+=Normal;
                Mesh.L.PatternIndices.Add(I+J);
            }
        }
        for (auto& Normal:Mesh.L.Normals) Normal.Normalize();
        const bool Stiff=Test==TEXT("stiff") || Test==TEXT("combined");
        const bool Cross=Test==TEXT("cross8") || Test==TEXT("cross") || Test==TEXT("crossdeep") || Test==TEXT("combined");
        if (Moving)
        {
            Motion=MakeGarmentMotion(Dir/Fields[0],N,In.Body,MotionBand);
            if (!Motion) return false;
        }
        else if (Mode)
        {
            const FString Path=Dir/(Fields[0]+TEXT(".depth"));
            if (!Test.IsEmpty() && IFileManager::Get().FileExists(*Path))
            {
                FReader Z(Path);
                if (Z.Bytes.Num()!=In.Body.Num()*sizeof(float)) return false;
                InitialDepth=Z.Take<float>(In.Body.Num());
            }
            Skin=MakeReleaseSkin(Dir/(Fields[0]+TEXT(".skin")),Mode,N,In.Body,Cross,InitialDepth,Variant,Band);
            if (!Skin) return false;
        }
        AttachBody(Mesh,In);
        if (Equal && !(PatternArea>0 && SpatialArea>0)) return false;
        const FString Setting=Eight ? TEXT("eight") : Test==TEXT("iter") ? TEXT("iterations") :
            (Test==TEXT("steps") || Test==TEXT("four")) ? TEXT("substeps") : TEXT("base");
        Setup(Config,Mesh,Setting,Stiff ? 40.f : 1.f,Equal ? float(PatternArea/SpatialArea) : 1.f);
        if (Test==TEXT("wrist") || Test==TEXT("wrist8"))
        {
            FReader G(Dir/(Fields[0]+TEXT(".guide")));
            if (G.Bytes.Num()!=N*sizeof(FVector3f)) return false;
            Guide=G.Take<FVector3f>(N);
            if (Test==TEXT("wrist8"))
            {
                FReader W(Dir/(Fields[0]+TEXT(".weights")));
                if (W.Bytes.Num()!=N*sizeof(float)) return false;
                WristWeights=W.Take<float>(N);
            }
        }
        Prep=1000*(FPlatformTime::Seconds()-Start);
        return true;
    }

    // For bands the entire load is prescribed. Otherwise start here after
    // removing the garment and retain only the same unloaded skin dynamics.
    bool RecordVolume(int32 Steps)
    {
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Output+TEXT(".response"))));
        if (!File || !Skin) return false;
        TArray<float> Depth;
        Depth.Init(0,In.Body.Num());
        const TArray<FVector3f> Empty;
        FString Timings=TEXT("frame,prep_ms,skin_ms\n");
        for (int32 I=Band ? 1 : Steps+1;I<=Steps+120;++I)
        {
            const double T0=FPlatformTime::Seconds();
            Skin(I<=Steps ? In.Cloth : Empty,Mesh.L.Positions.GetData()+In.Cloth.Num(),Depth.GetData());
            const double Ms=1000*(FPlatformTime::Seconds()-T0);
            File->Serialize(Depth.GetData(),Depth.Num()*sizeof(float));
            Timings+=FString::Printf(TEXT("%d,%.5f,%.6f\n"),I,Prep,Ms);
        }
        return File->Close() && FFileHelper::SaveStringToFile(Timings,*(Output+TEXT(".response.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }

    bool RecordMotion(int32 Begin,int32 End)
    {
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Output+TEXT(".response"))));
        if (!File || !Motion) return false;
        TArray<float> Depth;
        Depth.SetNumUninitialized(In.Body.Num());
        FVector3f* Body=Mesh.L.Positions.GetData()+In.Cloth.Num();
        FString Timings=TEXT("frame,prep_ms,skin_ms\n");
        for (int32 I=Begin;I<=End;++I)
        {
            float Signals[28];
            const double T=FPlatformTime::Seconds();
            Motion(I,In.Cloth,Body,Depth.GetData(),Signals);
            const double Ms=1.e3*(FPlatformTime::Seconds()-T);
            File->Serialize(Signals,sizeof(Signals));
            File->Serialize(Depth.GetData(),Depth.Num()*sizeof(float));
            File->Serialize(Body,Depth.Num()*sizeof(FVector3f));
            Timings+=FString::Printf(TEXT("%d,%.5f,%.6f\n"),I,Prep,Ms);
        }
        return File->Close() && FFileHelper::SaveStringToFile(Timings,*(Output+TEXT(".response.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }

    bool Trial(int32 Steps)
    {
        if (MotionBand) return RecordMotion(0,1260);
        if (Motion) Steps=1260;
        if (Band) return RecordVolume(Steps);
        const int32 N=In.Cloth.Num(),B=In.Body.Num();
        const double Start=FPlatformTime::Seconds();
        Chaos::FClothingSimulationCloth Cloth(&Config,&Mesh,{},0);
        Chaos::FClothingSimulationSolver Solver(&Config,false);
        Solver.SetGravity(Chaos::TVec3<float>(0,0,Test==TEXT("weightless") ? 0.f : -981.f));
        Solver.AddCloth(&Cloth);
        Solver.Update(0);
        const int32 Id=Cloth.GetParticleRangeId(&Solver);
        if (Id==INDEX_NONE || Cloth.GetNumActiveDynamicParticles()!=N) return false;
        const auto& Rules=Solver.GetClothConstraints(Id);
        if (!Rules.GetXAnisoSpringConstraints() || !Rules.GetSelfCollisionConstraints()) return false;
        const double Init=1000*(FPlatformTime::Seconds()-Start);
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Output+TEXT(".bin"))));
        if (!File) return false;
        TUniquePtr<FArchive> Before;
        if (!Test.IsEmpty())
        {
            Before.Reset(IFileManager::Get().CreateFileWriter(*(Output+TEXT(".before"))));
            if (!Before) return false;
            const auto Inv=Solver.GetParticleInvMassesView(Id);
            double Mass=0;
            for (int32 J=0;J<N;++J)
            {
                if (Inv[J]<=0) return false;
                Mass+=1./Inv[J];
            }
            UE_LOG(LogTemp,Display,TEXT("TRP_RELEASE_SETUP %s mass_kg=%.7f gravity=%.2f"),
                   *FPaths::GetCleanFilename(Output),Mass,double(Solver.GetGravity().Z));
        }
        TArray<FVector3f> Frame=In.Cloth;
        TArray<float> Depth;
        if (InitialDepth.IsEmpty()) Depth.Init(0,B);
        else Depth=InitialDepth;
        FString Log=TEXT("frame,prep_ms,init_ms,skin_ms,chaos_ms,record_ms,substeps,max_skin_error_cm,hold\n");
        for (int32 I=0;I<=Steps;++I)
        {
            const double T0=FPlatformTime::Seconds();
            float Signals[28];
            if (Motion) Motion(I,Frame,Mesh.L.Positions.GetData()+N,Depth.GetData(),Signals);
            if (I && Skin) Skin(Frame,Mesh.L.Positions.GetData()+N,Depth.GetData());
            const double T1=FPlatformTime::Seconds();
            if (I) Solver.Update(1.f/60);
            if (I==1 && !Test.IsEmpty())
                UE_LOG(LogTemp,Display,TEXT("TRP_RELEASE_RESOLUTION %s iterations=%d substeps=%d"),
                       *FPaths::GetCleanFilename(Output),Solver.GetNumUsedIterations(),Solver.GetNumUsedSubsteps());
            const double T2=FPlatformTime::Seconds();
            auto X=Solver.GetParticleXsView(Id);
            auto V=Solver.GetParticleVsView(Id);
            if (X.Num()!=N+B) return false;
            // Gradually release the external positional hold. Rest lengths never change.
            const float U=FMath::Min(1.f,I/30.f);
            const float Hold=Test==TEXT("free") ? 0.f : 1.f-U*U*(3.f-2.f*U);
            if (Before && I<=30) Before->Serialize(X.GetData(),N*sizeof(FVector3f));
            for (int32 J=0;J<N;++J)
            {
                if (X[J].ContainsNaN() || (X[J]-In.Cloth[J]).Size()>(I ? 200.f : .0001f)) return false;
                if (I>0 && Hold>0)
                {
                    FVector3f Goal=In.Cloth[J];
                    if (Guide.Num()) Goal+=FMath::Min(1.f,U*2.f)*Guide[J];
                    const float Blend=WristWeights.IsEmpty() ? Hold : FMath::Max(Hold,WristWeights[J]);
                    X[J]=FMath::Lerp(X[J],Goal,Blend);
                    V[J]*=1.f-Blend;
                }
                Frame[J]=X[J];
            }
            float Err=0;
            for (int32 J=N;J<N+B;++J)
            {
                if (X[J].ContainsNaN()) return false;
                Err=FMath::Max(Err,(X[J]-Mesh.L.Positions[J]).SizeSquared());
            }
            File->Serialize(Frame.GetData(),N*sizeof(FVector3f));
            if (Mode) File->Serialize(Depth.GetData(),B*sizeof(float));
            if (Motion)
            {
                File->Serialize(Signals,sizeof(Signals));
                File->Serialize(Mesh.L.Positions.GetData()+N,B*sizeof(FVector3f));
            }
            const double T3=FPlatformTime::Seconds();
            Log+=FString::Printf(TEXT("%d,%.5f,%.5f,%.6f,%.6f,%.6f,%d,%.8f,%.8f\n"),
                I,Prep,Init,1000*(T1-T0),1000*(T2-T1),1000*(T3-T2),I ? Solver.GetNumUsedSubsteps() : 0,FMath::Sqrt(Err),Hold);
        }
        Solver.RemoveCloth(&Cloth);
        if (Motion && !RecordMotion(1261,1380)) return false;
        if (Variant && !RecordVolume(Steps)) return false;
        return (!Before || Before->Close()) && File->Close() && FFileHelper::SaveStringToFile(Log,*(Output+TEXT(".csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
};

bool Release(const FString& Dir)
{
    int32 Batch=12,Steps=330;
    FParse::Value(FCommandLine::Get(),TEXT("ReleaseJobs="),Batch);
    FParse::Value(FCommandLine::Get(),TEXT("ReleaseSteps="),Steps);
    if (Batch<1 || Batch>16 || Steps<1 || Steps>330) return false;
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines,*(Dir/TEXT("cases.txt"))) || !Lines.Num()) return false;
    for (int32 I=0;I<Lines.Num();I+=Batch)
    {
        const double Start=FPlatformTime::Seconds();
        TArray<TUniquePtr<FRelease>> Jobs;
        for (int32 J=I;J<FMath::Min(I+Batch,Lines.Num());++J)
        {
            Jobs.Add(MakeUnique<FRelease>());
            if (!Jobs.Last()->Prepare(Dir,Lines[J])) return false;
        }
        TArray<TFuture<bool>> Futures;
        for (auto& Job:Jobs)
            Futures.Add(Async(EAsyncExecution::Thread,[Trial=Job.Get(),Steps](){return Trial->Trial(Steps);}));
        bool Valid=true;
        for (int32 K=0;K<Futures.Num();++K)
            if (!Futures[K].Get()) { UE_LOG(LogTemp,Warning,TEXT("TRP_RELEASE_STOP %s"),*Lines[I+K]); Valid=false; }
        UE_LOG(LogTemp,Display,TEXT("TRP_RELEASE_BATCH %d/%d %.3fs %.1fMiB"),I+Jobs.Num(),Lines.Num(),
               FPlatformTime::Seconds()-Start,double(FPlatformMemory::GetStats().UsedPhysical)/1048576.);
        if (!Valid) return false;
    }
    return true;
}
}
