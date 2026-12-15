#include "SleeveLength.h"
namespace StockCloth
{
bool ProbeSignal(const FString& Dir)
{
    FString Root,Table;
    if (!FParse::Value(FCommandLine::Get(),TEXT("StockInput="),Root) ||
        !FParse::Value(FCommandLine::Get(),TEXT("LengthTable="),Table)) return false;
    FString Log=TEXT("repeat,frame,pre_mm,post_mm,read_us,measure_us,step_ms,substeps\n");
    for (int32 Rep=1;Rep<=3;++Rep)
    {
        FInput In;
        FMesh Mesh;
        SleeveLength::FTable Lines;
        if (!In.Read(Root,34) || !Mesh.Build(In) || !Lines.Read(Table,In.Cloth.Num())) return false;
        AttachBody(Mesh,In);
        Pose(Mesh,In,0);
        Chaos::FClothingSimulationConfig Config;
        Setup(Config,Mesh,TEXT("substeps"));
        Chaos::FClothingSimulationCloth Cloth(&Config,&Mesh,{},0);
        Chaos::FClothingSimulationSolver Solver(&Config,false);
        Solver.SetGravity(Chaos::TVec3<float>(0,0,-981));
        Solver.AddCloth(&Cloth);
        Solver.Update(0);
        const int32 Id=Cloth.GetParticleRangeId(&Solver);
        if (Id==INDEX_NONE || !Solver.GetClothConstraints(Id).GetXAnisoSpringConstraints()) return false;
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*(Dir/FString::Printf(TEXT("trace_%d.bin"),Rep))));
        if (!File) return false;
        TArray<FVector3f> Frame;
        Frame.SetNumUninitialized(In.Cloth.Num());
        for (int32 I=0;I<=90;++I)
        {
            Pose(Mesh,In,I);
            const auto Before=Cloth.GetParticlePositions(&Solver);
            const float Pre=Lines.Measure([&](int32 J){return FVector3f(Before[Mesh.OriginalToSim[J]]);});
            const double T0=FPlatformTime::Seconds();
            if (I) Solver.Update(1.f/60);
            const double T1=FPlatformTime::Seconds();
            const auto X=Cloth.GetParticlePositions(&Solver);
            const double T2=FPlatformTime::Seconds();
            const float Post=Lines.Measure([&](int32 J){return FVector3f(X[Mesh.OriginalToSim[J]]);});
            const double T3=FPlatformTime::Seconds();
            for (int32 J=0;J<Frame.Num();++J)
            {
                Frame[J]=FVector3f(X[Mesh.OriginalToSim[J]]);
                if (Frame[J].ContainsNaN() || (!I && (Frame[J]-In.Cloth[J]).Size()>.0001f)) return false;
            }
            File->Serialize(Frame.GetData(),Frame.Num()*sizeof(FVector3f));
            Log+=FString::Printf(TEXT("%d,%d,%.8f,%.8f,%.6f,%.6f,%.6f,%d\n"),Rep,I,Pre,Post,
                1e6*(T2-T1),1e6*(T3-T2),1e3*(T1-T0),Solver.GetNumUsedSubsteps());
        }
        if (!File->Close()) return false;
    }
    return FFileHelper::SaveStringToFile(Log,*(Dir/TEXT("signal.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
}
