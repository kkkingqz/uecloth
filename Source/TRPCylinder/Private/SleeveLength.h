#pragma once
#include "CoreMinimal.h"
#include "Misc/FileHelper.h"

// Local experiment only. Cached material segments span nine warp lines, 220 mm each.
namespace SleeveLength
{
struct FSegment { int32 Line,A,B,C; };
struct FKey { float Angle,Fixed,Minimum,Lengths[9]; };
struct FTable
{
    TArray<FSegment> Tri;
    TArray<FVector2f> W;
    TArray<FKey> Keys;
    bool Read(const FString& Path,int32 Count)
    {
        TArray<uint8> Bytes;
        if (!FFileHelper::LoadFileToArray(Bytes,*Path) || Bytes.Num()<8) return false;
        int32 H[2];
        FMemory::Memcpy(H,Bytes.GetData(),8);
        if (H[0]<1 || H[0]>100000 || H[1]!=18 ||
            Bytes.Num()!=8+H[0]*(sizeof(FSegment)+sizeof(FVector2f))+H[1]*sizeof(FKey)) return false;
        Tri.SetNumUninitialized(H[0]);
        W.SetNumUninitialized(H[0]);
        Keys.SetNumUninitialized(H[1]);
        const uint8* P=Bytes.GetData()+8;
        FMemory::Memcpy(Tri.GetData(),P,Tri.Num()*sizeof(FSegment));
        P+=Tri.Num()*sizeof(FSegment);
        FMemory::Memcpy(W.GetData(),P,W.Num()*sizeof(FVector2f));
        P+=W.Num()*sizeof(FVector2f);
        FMemory::Memcpy(Keys.GetData(),P,Keys.Num()*sizeof(FKey));
        for (FSegment T:Tri)
            if (T.Line<0 || T.Line>=9 || T.A<0 || T.A>=Count || T.B<0 || T.B>=Count || T.C<0 || T.C>=Count) return false;
        for (int32 I=0;I<Keys.Num();++I)
            if (Keys[I].Angle!=4*I || (I && Keys[I].Minimum<=Keys[I-1].Minimum)) return false;
        return true;
    }
    template<class TPoint> float Measure(TPoint Point) const
    {
        float L[9]={};
        for (int32 K=0;K<Tri.Num();++K)
        {
            const FSegment T=Tri[K];
            const FVector3f A=Point(T.A);
            L[T.Line]+=((Point(T.B)-A)*W[K].X+(Point(T.C)-A)*W[K].Y).Size();
        }
        float Result=0;
        for (float Length:L) Result=FMath::Max(Result,Length);
        return 10*Result;
    }
};
}
