#pragma once
#include "ClothMesh.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Chaos/PBDCollisionSpringConstraints.h"

namespace TRPNative
{
// Measurement only. No extra corrections to the positions or velocities.
struct FTissueProbe
{
    float Radius=0, Density=.35f, Floor=.0001f;
    int32 Order=0;
    // UE scales kg/m² to kg/cm² before FPBDFlatWeightMapView tests the
    // density range against 1e-4. Keep a wide interval even for close values.
    FVector2f Bounds() const { return {FMath::Min(.35f,Density),FMath::Max(1.4f,Density)}; }
    FString Rows;
    bool Enable=false;

    bool Prepare(FMesh& Mesh,int32 N,int32 Faces,const TArray<float>& Depth)
    {
        Enable=true;
        FParse::Value(FCommandLine::Get(),TEXT("TRPStopRadius="),Radius);
        FParse::Value(FCommandLine::Get(),TEXT("TRPSkinDensity="),Density);
        FParse::Value(FCommandLine::Get(),TEXT("TRPMassFloor="),Floor);
        FParse::Value(FCommandLine::Get(),TEXT("TRPLayerOrder="),Order);
        if (!(Radius>=0 && Radius<=100 && Density>0 && Density<=20 && Floor>=0 && Floor<=.001f)
            || Order < -1 || Order>1 || Depth.Num()!=N) return false;
        const FVector2f Range=Bounds();
        Mesh.MassWeights.Init((Density-Range.X)/(Range.Y-Range.X),N);
        Mesh.MassWeights.AddZeroed(Mesh.Points.Num()-N);
        if (Range.X<.35f)
            for (int32 I=N; I<Mesh.Points.Num(); ++I) Mesh.MassWeights[I]=(.35f-Range.X)/(Range.Y-Range.X);
        if (Radius>0)
        {
            Mesh.StopDistance=Depth;
            Mesh.StopRadius.Init(Radius,N);
            Mesh.StopRadius.AddZeroed(Mesh.Points.Num()-N);
            Mesh.StopDistance.AddZeroed(Mesh.Points.Num()-N);
        }
        if (Order)
        {
            // TRP triangles have an outward cross product, opposite UE's front face.
            Mesh.LayerOrder.Init(Order>0?1:0,Faces);
            for (int32 I=Faces; I<Mesh.Indices.Num()/3; ++I) Mesh.LayerOrder.Add(Order>0?0:1);
        }
        Rows=TEXT("frame,depth_mm,excess_mm,excess_count,sphere_overlap_mm,inside_count,slide_mm,pairs,wrong_side\n");
        return true;
    }

    bool Check(const FMesh& Mesh,Chaos::FClothingSimulationSolver& Solver,int32 Id,int32 N,bool Rigid=false)
    {
        const bool Active=Solver.GetClothConstraints(Id).GetBackstopConstraints().IsValid();
        const auto Inv=Solver.GetParticleInvMassesView(Id);
        TArray<double> Area;
        Area.Init(0,Inv.Num());
        for (int32 J=0; J<Mesh.Indices.Num(); J+=3)
        {
            const auto* T=Mesh.Indices.GetData()+J;
            const auto& A=Mesh.Points[T[0]];
            const double Share=((Mesh.Points[T[1]]-A)^(Mesh.Points[T[2]]-A)).Size()/60000.;
            for (int32 K=0; K<3; ++K) Area[T[K]]+=Share;
        }
        for (int32 Layer=0; Layer<2; ++Layer)
        {
            double Actual=0,Expected=0,Unclamped=0;
            int32 Count=0,Clamped=0;
            for (int32 I=Layer?N:0; I<(Layer?Inv.Num():N); ++I)
            {
                if (Inv[I]==0) continue;
                ++Count;
                const double M=Area[I]*(Layer?.35:Density);
                Actual+=1./Inv[I];
                Unclamped+=M;
                Expected+=FMath::Max(M,double(Floor));
                if (M<Floor) ++Clamped;
            }
            UE_LOG(LogTemp,Display,TEXT("TRP_MASS layer=%d count=%d clamped=%d raw=%.8f expected=%.8f actual=%.8f"),
                Layer,Count,Clamped,Unclamped,Expected,Actual);
            if (Rigid && Layer==0)
            {
                if (Count) return false;
                continue;
            }
            if (!Count || !(Actual>0) || FMath::Abs(Expected-Actual)>1.e-5*Expected) return false;
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_PROBE backstop=%d radius=%.2f order=%d density=%.3f floor=%.8f"),int(Active),Radius,Order,Density,Floor);
        return Active==(Radius>0);
    }

    void Sample(Chaos::FClothingSimulationSolver& Solver,int32 Id,int32 Frame,const FMesh& Mesh,const TArray<float>& Depth)
    {
        const auto X=Solver.GetParticleXsView(Id);
        const auto A=Solver.GetAnimationPositionsView(Id);
        const auto Normals=Solver.GetAnimationNormalsView(Id);
        int32 Excess=0, Inside=0, Pairs=0, Wrong=0;
        float Peak=0, Over=0, In=0, Slide=0;
        const int32 N=Depth.Num();
        for (int32 I=0; I<N; ++I)
        {
            if (Mesh.Limits[I]<=0) continue;
            const FVector3f D=X[I]-A[I], Normal=Normals[I];
            const float Z=-(D|Normal);
            Peak=FMath::Max(Peak,Z);
            Slide=FMath::Max(Slide,(D+Z*Normal).Size());
            Over=FMath::Max(Over,Z-Depth[I]);
            if (Z>Depth[I]+.01f) ++Excess;
            if (Radius>0)
            {
                const float Gap=Radius-(D+(Radius+Depth[I])*Normal).Size();
                In=FMath::Max(In,Gap);
                if (Gap>.01f) ++Inside;
            }
        }
        if (const auto& C=Solver.GetClothConstraints(Id).GetSelfCollisionConstraints())
        {
            for (int32 J=0; J<C->GetConstraints().Num(); ++J)
            {
                const auto& T=C->GetConstraints()[J];
                if ((T[0]<N)==(T[1]<N)) continue;
                ++Pairs;
                // Skin point inside a garment face needs a flipped correction.
                if (C->GetFlipNormals()[J]!=(T[0]<N)) ++Wrong;
            }
        }
        Rows.Appendf(TEXT("%d,%.6f,%.6f,%d,%.6f,%d,%.6f,%d,%d\n"),Frame,10*Peak,10*Over,Excess,10*In,Inside,10*Slide,Pairs,Wrong);
    }
};
}
