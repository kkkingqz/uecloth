#include "Garment/TissueMovement.h"
namespace TissueKinematics
{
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
