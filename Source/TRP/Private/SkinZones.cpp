#include "CuffScene.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryReader.h"

namespace TRPNative
{
bool FSceneModel::LoadZones(const FString& Path)
{
    TArray<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes,*Path) || Bytes.Num()!=12*(7*SkinCount+20)) return false;
    FMemoryReader Input(Bytes);
    auto Read = [&] {
        FVector3f V;
        Input << V.X << V.Y << V.Z;
        return V;
    };
    for (int32 I=0; I<5; ++I)
    {
        const int32 Cols=I<3 ? Sides : 2*Sides;
        auto& Zone=Regions.AddDefaulted_GetRef();
        Zone.Origin = FVector(Read());
        for (auto& V:Zone.Basis) V = FVector(Read());
        for (int32 K=0; K<SkinRows*Cols; ++K)
        {
            const auto V=Read();
            if (V.ContainsNaN() || V.Size2D()>25 || V.Size2D()<1) return false;
            Zone.Rest.Add(V);
        }
        const auto* Ring = Zone.Rest.GetData()+SkinRows/2*Cols;
        for (int32 K=0; K<Cols; ++K) Zone.Length += (Ring[K]-Ring[(K+1)%Cols]).Size();
    }
    Select(0);
    return !Input.IsError();
}

void FSceneModel::Select(int32 Index)
{
    Active=Index;
    const auto& Region=Regions[Index];
    Center=Region.Origin;
    for (int32 J=0; J<3; ++J) Axis[J]=Region.Basis[J];
    Pose=Region.Rest;
}

bool CheckRegions(FSceneModel& M,const FString& Dir)
{
    FString Unused;
    for (int32 I=0; I<M.Regions.Num(); ++I)
    {
        M.Select(I);
        const float Length=M.Regions[I].Length;
        for (int32 Drive : {55,74,90,0})
        {
            FCuffSimulation Test(FTrial{TEXT("cloth"),Length,Drive!=0,Unused,M.Pose,true});
            if (!Test.IsReady()) return false;
            Test.SetDrive(Drive ? Drive*.01f : .74f);
            TArray<uint8> Trace;
            const double Start=FPlatformTime::Seconds();
            for (int32 Step=0; Step<=420; ++Step)
            {
                const float Ratio=Step<=60 ? 1.f : Step<=150 ? .9f : Step<=240 ? .82f : Step<=330 ? 1.06f : 1.f;
                if (Step) Test.Step(NextSize(Test.SizeCm(),Length*Ratio));
                const auto X=Test.Positions();
                for (const auto& V:X) if (V.ContainsNaN()) return false;
                Trace.Append(reinterpret_cast<const uint8*>(X.GetData()), X.Num()*sizeof(FVector3f));
            }
            UE_LOG(LogTemp,Display,TEXT("TRP_ZONE %d drive=%d circumference=%.2f seconds=%.3f"),
                I,Drive,Length,(FPlatformTime::Seconds()-Start));
            if (!FFileHelper::SaveArrayToFile(Trace,*(Dir/FString::Printf(TEXT("region%d-drive%d.f32"),I,Drive)))) return false;
        }
    }
    return true;
}
}
