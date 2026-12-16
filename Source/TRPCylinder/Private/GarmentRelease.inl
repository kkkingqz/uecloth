// Static, fully dynamic garment on a kinematic Anny surface. Local fixtures only.
#include "ReleaseSkin.h"
#include "Async/Async.h"

namespace StockCloth
{
struct FRelease
{
    FMesh Mesh;
    FInput In;
    Chaos::FClothingSimulationConfig Config;
    FReleaseStep Skin;
    FString Output;
    double Prep=0;
    int32 Mode=0;

    bool Prepare(const FString& Dir,const FString& Line)
    {
        const double Start=FPlatformTime::Seconds();
        TArray<FString> Fields;
        if (Line.ParseIntoArray(Fields,TEXT("|"))!=3) return false;
        for (const FString& S:Fields)
            for (TCHAR C:S) if (!FChar::IsAlnum(C) && C!='_') return false;
        Mode=FCString::Atoi(*Fields[1]);
        if (Mode<0 || Mode>3) return false;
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
        for (int32 I=0;I<Mesh.L.Indices.Num();I+=3)
        {
            const uint32* T=Mesh.L.Indices.GetData()+I;
            for (int32 J=0;J<3;++J) if (T[J]>=uint32(N)) return false;
            const auto Normal=(In.Cloth[T[2]]-In.Cloth[T[0]])^(In.Cloth[T[1]]-In.Cloth[T[0]]);
            for (int32 J=0;J<3;++J)
            {
                Mesh.L.Normals[T[J]]+=Normal;
                Mesh.L.PatternIndices.Add(I+J);
            }
        }
        for (auto& Normal:Mesh.L.Normals) Normal.Normalize();
        AttachBody(Mesh,In);
        Setup(Config,Mesh,TEXT("base"));
        if (Mode)
        {
            Skin=MakeReleaseSkin(Dir/(Fields[0]+TEXT(".skin")),Mode,N,In.Body);
            if (!Skin) return false;
        }
        Prep=1000*(FPlatformTime::Seconds()-Start);
        return true;
    }

    bool Trial(int32 Steps)
    {
        const int32 N=In.Cloth.Num(),B=In.Body.Num();
        const double Start=FPlatformTime::Seconds();
        Chaos::FClothingSimulationCloth Cloth(&Config,&Mesh,{},0);
        Chaos::FClothingSimulationSolver Solver(&Config,false);
        Solver.SetGravity(Chaos::TVec3<float>(0,0,-981));
        Solver.AddCloth(&Cloth);
        Solver.Update(0);
        const int32 Id=Cloth.GetParticleRangeId(&Solver);
        if (Id==INDEX_NONE || Cloth.GetNumActiveDynamicParticles()!=N) return false;
        const auto& Rules=Solver.GetClothConstraints(Id);
        if (!Rules.GetXAnisoSpringConstraints() || !Rules.GetSelfCollisionConstraints()) return false;
        const double Init=1000*(FPlatformTime::Seconds()-Start);
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Output+TEXT(".bin"))));
        if (!File) return false;
        TArray<FVector3f> Frame=In.Cloth;
        TArray<float> Depth;
        Depth.Init(0,B);
        FString Log=TEXT("frame,prep_ms,init_ms,skin_ms,chaos_ms,record_ms,substeps,max_skin_error_cm,hold\n");
        for (int32 I=0;I<=Steps;++I)
        {
            const double T0=FPlatformTime::Seconds();
            if (I && Skin) Skin(Frame,Mesh.L.Positions.GetData()+N,Depth.GetData());
            const double T1=FPlatformTime::Seconds();
            if (I) Solver.Update(1.f/60);
            const double T2=FPlatformTime::Seconds();
            auto X=Solver.GetParticleXsView(Id);
            auto V=Solver.GetParticleVsView(Id);
            if (X.Num()!=N+B) return false;
            // Gradually release the external positional hold. Rest lengths never change.
            const float U=FMath::Min(1.f,I/30.f);
            const float Hold=1.f-U*U*(3.f-2.f*U);
            for (int32 J=0;J<N;++J)
            {
                if (X[J].ContainsNaN() || (X[J]-In.Cloth[J]).Size()>(I ? 200.f : .0001f)) return false;
                if (I>0 && Hold>0)
                {
                    X[J]=FMath::Lerp(X[J],In.Cloth[J],Hold);
                    V[J]*=1.f-Hold;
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
            const double T3=FPlatformTime::Seconds();
            Log+=FString::Printf(TEXT("%d,%.5f,%.5f,%.6f,%.6f,%.6f,%d,%.8f,%.8f\n"),
                I,Prep,Init,1000*(T1-T0),1000*(T2-T1),1000*(T3-T2),I ? Solver.GetNumUsedSubsteps() : 0,FMath::Sqrt(Err),Hold);
        }
        Solver.RemoveCloth(&Cloth);
        return File->Close() && FFileHelper::SaveStringToFile(Log,*(Output+TEXT(".csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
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
