#pragma once
#include "BodyStiffness.h"
#include "ClothMesh.h"
#include "ShirtLimits.h"
#include "Chaos/PBDCollisionSpringConstraints.h"
#include "Misc/FileHelper.h"

namespace TRPNative::Astra
{
// Static Anny A only. In both cases compute the same one-way estimate of
// indentation. Only mode 1 updates the next kinematic surface. Units are cm.
struct FTorso
{
    bool Live=false;
    TArray<int32> Nodes;
    TArray<TArray<int32>> Adj;
    TArray<FVector3f> Rest;
    TArray<float> Depth,Gain,Load,Indent,Filtered,Scratch,Weft;
    TArray<int32> Count;
    TUniquePtr<FArchive> Drive;
    FString Stats,Dir;
    static constexpr int32 N=13348,ClothN=5260;
    bool Init(const FString& Path,int32 Mode,const FMesh& Mesh,TConstArrayView<uint8> Levels,
              TConstArrayView<float> Thickness,const FShirtLimits& Limits)
    {
        FBodyStiffness Map;
        if (!Map.Load(Path) || Map.Keys.Num()!=19 || Map.Weights.Num()!=N*19 || Levels.Num()!=N ||
            Thickness.Num()!=N || Mesh.Points.Num()!=N+ClothN || Limits.Grain.Num()!=20736 ||
            Limits.Sweep.SkinFaces!=26692 || (Mode!=0 && Mode!=1)) return false;
        const TCHAR* Keys[]={TEXT("abdomen"),TEXT("flank"),TEXT("back"),TEXT("spine"),
            TEXT("ribcage"),TEXT("breast"),TEXT("sternum"),TEXT("pelvis")};
        for (int32 K=0; K<8; ++K) if (Map.Keys[K]!=Keys[K]) return false;
        Dir=Path; Live=Mode==1;
        Rest.Append(Mesh.Points.GetData(),N);
        Adj.SetNum(N); Depth.Init(0,N); Gain.Init(0,N);
        Load.Init(0,N); Indent.Init(0,N); Filtered.Init(0,N); Scratch.Init(0,N);
        Count.Init(0,ClothN); Weft.Init(0,ClothN);
        for (int32 K=1; K<Limits.Grain.Num(); K+=2)
        {
            const auto& G=Limits.Grain[K];
            ++Count[G.A]; ++Count[G.B]; ++Count[G.C];
        }
        for (int32 I=0; I<N; ++I)
        {
            double Region=0,Trunk=0;
            for (int32 K=0; K<8; ++K) Region+=Map.Weights[I*19+K];
            const auto& W=Mesh.Bones[I];
            for (int32 K=0; K<W.NumInfluences; ++K)
            {
                const int32 Bone=W.BoneIndices[K];
                if (Bone==0 || Bone==1 || Bone==21 || (Bone>=41 && Bone<=45)) Trunk+=W.BoneWeights[K];
            }
            if (Region<=.5 || Trunk<=.5) continue;
            if (!(Thickness[I]>0 && Mesh.Normals[I].IsNormalized())) return false;
            Nodes.Add(I); Depth[I]=Thickness[I]; Gain[I]=5.f*FMath::Pow(2.f,(13.f-Levels[I])*.5f);
        }
        if (Nodes.IsEmpty()) return false;
        for (int32 J=0; J<3*26692; J+=3)
            for (int32 K=0; K<3; ++K)
            {
                const int32 A=Mesh.Indices[J+K],B=Mesh.Indices[J+(K+1)%3];
                if (Depth[A]>0) Adj[A].AddUnique(B);
                if (Depth[B]>0) Adj[B].AddUnique(A);
            }
        FString Table=TEXT("id,level,cap_mm,nx,ny,nz\n");
        for (const int32 I:Nodes)
        {
            const auto& U=Mesh.Normals[I];
            if (!Adj[I].Num()) return false;
            Table.Appendf(TEXT("%d,%d,%.8f,%.9f,%.9f,%.9f\n"),I,int(Levels[I]),10.f*Depth[I],U.X,U.Y,U.Z);
        }
        if (!FFileHelper::SaveStringToFile(Table,*(Path/TEXT("torso-nodes.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
        Drive.Reset(IFileManager::Get().CreateFileWriter(*(Path/TEXT("torso.raw"))));
        Stats=TEXT("frame,phase,candidates,nearby,loaded,max_strain,requested_mm,applied_mm,error_mm,solver_us,limits_us,feedback_us\n");
        UE_LOG(LogTemp,Display,TEXT("TRP_ASTRA_TORSO mode=%d nodes=%d start=91"),Mode,Nodes.Num());
        return Drive.IsValid();
    }
    bool Update(int32 Tick,int32 Phase,FMesh& Mesh,const FShirtLimits& Limits,
                TConstArrayView<FShirtLimits::FPoint> X,const Chaos::Softs::FPBDCollisionSpringConstraints* C,
                double SolverTime,double LimitsTime)
    {
        const double Start=FPlatformTime::Seconds();
        if (!C || !C->GetKinematicColliderTriangleMesh() || X.Num()!=N+ClothN) return false;
        const auto& Tri=C->GetKinematicColliderTriangleMesh()->GetElements();
        const auto& Timers=C->GetKinematicColliderTimers();
        for (int32 I:Nodes) Load[I]=0;
        for (float& S:Weft) S=0;
        for (int32 K=1; K<Limits.Grain.Num(); K+=2)
        {
            const auto& G=Limits.Grain[K];
            const auto F=(X[N+G.B]-X[N+G.A])*G.U+(X[N+G.C]-X[N+G.A])*G.V;
            const float S=F.Size()*1.6f-1.f;
            Weft[G.A]+=S; Weft[G.B]+=S; Weft[G.C]+=S;
        }
        int32 Near=0,Loaded=0;
        float Peak=0,Target=0,Applied=0,Error=0;
        for (int32 I:C->GetKinematicCollidingParticles())
        {
            if (I<N || I>=X.Num() || !Timers.IsValidIndex(I) || Count[I-N]<=0) return false;
            double Best=.2*.2;
            int32 Face=INDEX_NONE;
            for (const auto& Entry:Timers[I])
            {
                if (!Tri.IsValidIndex(Entry.Key)) return false;
                const auto& T=Tri[Entry.Key];
                const FVector P(X[I]);
                const double D=(P-FMath::ClosestPointOnTriangleToPoint(P,FVector(X[T[0]]),FVector(X[T[1]]),FVector(X[T[2]]))).SizeSquared();
                if (D<Best) { Face=Entry.Key; Best=D; }
            }
            if (Face==INDEX_NONE) continue;
            const auto& T=Tri[Face];
            if (Depth[T[0]]+Depth[T[1]]+Depth[T[2]]<=0) continue;
            ++Near;
            const float S=Weft[I-N]/Count[I-N];
            if (S<=0) continue;
            ++Loaded;
            Peak=FMath::Max(Peak,S);
            for (int32 J=0; J<3; ++J) if (Depth[T[J]]>0) Load[T[J]]+=S/3.f;
        }
        // Spread the estimated contact load over adjacent body vertices.
        for (int32 I:Nodes) Filtered[I]=Load[I];
        for (int32 Pass=0; Pass<2; ++Pass)
        {
            for (int32 I:Nodes)
            {
                float Sum=0;
                for (int32 J:Adj[I]) Sum+=Filtered[J];
                Scratch[I]=.5f*(Filtered[I]+Sum/Adj[I].Num());
            }
            Swap(Filtered,Scratch);
        }
        const float Alpha=1.f-FMath::Exp(-1.f/(.08f*240));
        for (int32 I:Nodes)
        {
            Error=FMath::Max(Error,(X[I]-Mesh.Points[I]).Size());
            Applied=FMath::Max(Applied,(X[I]-Rest[I]).Size());
            const float Request=Tick>=91 ? FMath::Min(Depth[I],Gain[I]*Filtered[I]) : 0;
            Indent[I]+=Alpha*(Request-Indent[I]);
            Target=FMath::Max(Target,Indent[I]);
            if (Live) Mesh.Points[I]=Rest[I]-Mesh.Normals[I]*Indent[I];
        }
        const double End=FPlatformTime::Seconds();
        for (int32 I:Nodes) Drive->Serialize(&Indent[I],sizeof(float));
        Stats.Appendf(TEXT("%d,%d,%d,%d,%d,%.7f,%.7f,%.7f,%.8f,%.3f,%.3f,%.3f\n"),Tick,Phase,
            C->GetKinematicCollidingParticles().Num(),Near,Loaded,Peak,10*Target,10*Applied,10*Error,
            1.e6*SolverTime,1.e6*LimitsTime,1.e6*(End-Start));
        return !Drive->IsError();
    }
    bool Finish()
    {
        return Drive->Close() && FFileHelper::SaveStringToFile(Stats,*(Dir/TEXT("torso-timing.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
};
}
