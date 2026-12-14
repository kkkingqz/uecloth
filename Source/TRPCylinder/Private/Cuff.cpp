#include "CoreMinimal.h"
#include "Chaos/TriangleMesh.h"
#include "Chaos/PBDSpringConstraints.h"
#include "Chaos/PBDCollisionSpringConstraintsBase.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

namespace TRPCuff
{
using namespace Chaos::Softs;
constexpr int32 N = 96;
constexpr int32 Iterations = 4;
constexpr float Dt = 1.f / 60.f;

using FPoints = TArray<FSolverVec3>;
enum class EVolume { Global, Weighted, Regional, Free };

// The paired OBJ exporter specifies the row order. Reconstruct triangles
// below to avoid splitting simulation vertices at the texture seam.
static bool ReadGrid(const FString& File, FPoints& Out)
{
    TArray<FString> Lines;
    if (!FFileHelper::LoadFileToStringArray(Lines, *File)) return false;
    for (const FString& Line : Lines)
    {
        if (!Line.StartsWith(TEXT("v "))) continue;
        TArray<FString> Fields;
        if (Line.ParseIntoArrayWS(Fields) != 4) return false;
        Out.Emplace(FCString::Atof(*Fields[1]), FCString::Atof(*Fields[2]), FCString::Atof(*Fields[3]));
        if (Out.Last().ContainsNaN()) return false;
    }
    return Out.Num() >= 2*N && Out.Num()%N == 0;
}

static int32 Side(int32 I, int32 Delta)
{
    return I - I%N + (I+N+Delta)%N;
}

template<int32 Refinement>
struct FTrial
{
    static constexpr int32 SkinRows = 48*Refinement+1;
    static constexpr int32 SkinCount = N*SkinRows;
    using FSections = TStaticArray<double, SkinRows>;
    FSolverParticles P;
    FPoints Initial, Rest, Radial;
    Chaos::FTriangleMesh Mesh;
    TArray<int32> Layers;
    TArray<Chaos::TVec2<int32>> Links;
    TArray<float> Shift;
    EVolume Volume = EVolume::Global;
    FSections RestAreas{};
    TStaticArray<bool, SkinRows> Covered{};
    TArray<FSections> Kernel;
    int32 Count = 0;
    float TightCm = 0;
    int32 RampSteps = 60;

    bool Load(const FString& Dir, const FString& Shape)
    {
        if (!ReadGrid(Dir / (TEXT("arm-")+Shape+TEXT(".obj")), Initial) || Initial.Num()!=SkinCount) return false;
        Rest = Initial;
        if (!ReadGrid(Dir / (TEXT("cuff-")+Shape+TEXT(".obj")), Initial) ||
            !ReadGrid(Dir / TEXT("cuff-rest.obj"), Rest)) return false;
        Count = Initial.Num();
        if (Count != Rest.Num() || Count <= SkinCount+N || Count > 2*SkinCount) return false;
        P.AddParticles(Count);
        Shift.SetNumZeroed(SkinCount);
        TArray<Chaos::TVec3<int32>> Triangles;
        for (int32 I = 0; I < Count; ++I)
        {
            const bool bSkin = I < SkinCount;
            P.M(I) = 1.f/Refinement;
            P.InvM(I) = P.PAndInvM(I).InvM = Refinement;
            P.V(I) = FSolverVec3(0);
            P.SetX(I, Rest[I]);
            P.SetP(I, Rest[I]);
            if (bSkin) Radial.Add(FSolverVec3(Initial[I].X,0,Initial[I].Z).GetSafeNormal());
            const int32 J = Side(I,1);
            if (!bSkin) Links.Emplace(I,J);
            if (I+N >= (bSkin ? SkinCount : Count)) continue;
            // Reverse OBJ winding for Chaos layer convention.
            Triangles.Emplace(I,I+N,J);
            Triangles.Emplace(J,I+N,J+N);
            Layers.Add(bSkin ? 0 : 1);
            Layers.Add(bSkin ? 0 : 1);
            if (!bSkin)
            {
                Links.Emplace(I,I+N);
                Links.Emplace(I,J+N);
                Links.Emplace(J,I+N);
            }
        }
        Mesh.Init(MoveTemp(Triangles));
        return true;
    }

    // Integrated polygonal cross-sectional area by trapezoids, equal dz.
    // The omitted common scale cancels in the volume constraint.
    double AreaSum(bool bInitial) const
    {
        double Result = 0;
        for (int32 I=0; I<SkinCount; ++I)
        {
            const int32 J = Side(I,1);
            const auto A = bInitial ? Initial[I] : P.P(I);
            const auto B = bInitial ? Initial[J] : P.P(J);
            Result += (double(A.Z)*B.X - double(A.X)*B.Z) * (I<N || I>=SkinCount-N ? .5 : 1.);
        }
        return Result;
    }

    // Twice the signed polygon area. End rows are pinned, so only interior
    // rows contribute to the change in the trapezoidal volume estimate.
    double Section(int32 Row, bool bInitial) const
    {
        double Area = 0;
        for (int32 I=Row*N; I<(Row+1)*N; ++I)
        {
            const int32 J = Side(I,1);
            const auto A = bInitial ? Initial[I] : P.P(I);
            const auto B = bInitial ? Initial[J] : P.P(J);
            Area += double(A.Z)*B.X - double(A.X)*B.Z;
        }
        return Area;
    }

    void PrepareKernel(double SigmaCm)
    {
        Kernel.SetNum(SkinRows);
        for (int32 R=1; R<SkinRows-1; ++R)
        {
            RestAreas[R] = Section(R,true);
            double Sum = 0;
            for (int32 S=1; S<SkinRows-1; ++S)
            {
                const double D = (Initial[R*N].Y-Initial[S*N].Y)/SigmaCm;
                Kernel[R][S] = FMath::Exp(-.5*D*D);
                Sum += Kernel[R][S];
            }
            for (int32 S=1; S<SkinRows-1; ++S) Kernel[R][S] /= Sum;
        }
    }

    void Support(bool bSoft, double Target)
    {
        if (!bSoft) return;
        // Halving the axial step multiplies the axial Laplacian by four.
        // Split the explicit update to keep it stable at the finer spacing.
        constexpr int32 Substeps = Refinement*Refinement;
        for (int32 K=0; K<Substeps; ++K)
        {
            for (int32 I=0; I<SkinCount; ++I)
                Shift[I] = (P.P(I)-Initial[I]).Dot(Radial[I]);
            for (int32 I=N; I<SkinCount-N; ++I)
            {
                const float Axial = Shift[I-N]+Shift[I+N]-2*Shift[I];
                const float Around = Shift[Side(I,-1)]+Shift[Side(I,1)]-2*Shift[I];
                P.P(I) += Radial[I] * (.12f*Axial + (.12f*Around - .008f*Shift[I])/Substeps);
            }
        }
        FSections Weight{};
        if (Volume != EVolume::Global)
        {
            FSections Deficit{};
            for (int32 R=1; R<SkinRows-1; ++R)
            {
                const double Diff = RestAreas[R]-Section(R,false);
                Deficit[R] = Volume==EVolume::Regional ? Diff : FMath::Max(0.,Diff);
            }
            for (int32 R=1; R<SkinRows-1; ++R)
                for (int32 S=1; S<SkinRows-1; ++S)
                    Weight[R] += Kernel[R][S]*Deficit[S];
        }
        double Slope = 0, WeightedSlope = 0;
        FSections RowSlope{};
        for (int32 I=N; I<SkinCount-N; ++I)
        {
            const auto D = P.P(Side(I,1)) - P.P(Side(I,-1));
            const double G = Radial[I].Z*D.X - Radial[I].X*D.Z;
            Slope += G;
            RowSlope[I/N] += G;
        }
        if (Volume==EVolume::Regional)
        {
            // Restore a fraction of the neighborhood's signed area error.
            // The global projection below removes the remaining volume error.
            for (int32 R=1; R<SkinRows-1; ++R)
            {
                const float Local = float(.05*Weight[R]/RowSlope[R]);
                for (int32 I=R*N; I<(R+1)*N; ++I) P.P(I) += Radial[I]*Local;
            }
        }
        const double Error = Target - AreaSum(false);
        if ((Volume==EVolume::Weighted || Volume==EVolume::Free) && Error>0)
        {
            for (int32 R=1; R<SkinRows-1; ++R)
            {
                if (Volume==EVolume::Free && Covered[R]) Weight[R]=0;
                WeightedSlope += RowSlope[R]*Weight[R];
            }
        }
        for (int32 R=1; R<SkinRows-1; ++R)
        {
            const float Correction = float(WeightedSlope>0 ? Error*Weight[R]/WeightedSlope : Error/Slope);
            for (int32 I=R*N; I<(R+1)*N; ++I) P.P(I) += Radial[I]*Correction;
        }
    }

    bool Run(const FString& Dir, const FString& Name, bool bSoft, float Thickness, int32 Neighbors, FString& Trace)
    {
        // Build spring lengths from the relaxed mesh before opening the cuff.
        FPBDSpringConstraints Springs(P,0,Count,Links,{},FSolverVec2(.8f));
        Springs.ApplyProperties(Dt,Iterations);
        TSet<Chaos::TVec2<int32>> Disabled;
        for (int32 I=0; I<Count; ++I)
        {
            Disabled.Emplace(Chaos::TVec2<int32>(I,I));
            for (int32 J : Mesh.GetNRing(I,Neighbors)) Disabled.Emplace(Chaos::TVec2<int32>(I,J));
            P.SetX(I,Initial[I]);
            P.SetP(I,Initial[I]);
        }
        FPBDTriangleMeshCollisions Search(0,Count,Mesh,false,false);
        FPBDCollisionSpringConstraintsBase Contact(0,Count,Mesh,&Initial,
            MoveTemp(Disabled),{},{},Layers,FSolverVec2(Thickness),.9f);
        const double Target = AreaSum(true);
        if (!(Target>0)) return false;
        double RestCm = 0;
        for (int32 I=SkinCount; I<SkinCount+N; ++I)
            RestCm += (Rest[I]-Rest[Side(I,1)]).Size();
        if (!(RestCm>0)) return false;
        FPoints Resized;
        if (TightCm>0) Resized=Rest;
        const int32 LastStep = TightCm>0 ? 540 : 180;
        float LastBlend=0;
        const double StartTime=FPlatformTime::Seconds();
        double SolveSeconds=0;
        for (int32 Step=0; Step<=LastStep; ++Step)
        {
            const double Before=FPlatformTime::Seconds();
            // The spring targets change in place. Keep all particle positions
            // and velocities, including at both ends of the size transition.
            const float T = TightCm>0 ? FMath::Clamp(float(FMath::Min(Step-180,360+RampSteps-Step))/RampSteps,0.f,1.f) : 0.f;
            const float Blend = T*T*(3.f-2.f*T);
            const double Requested = RestCm + Blend*(TightCm-RestCm);
            if (Blend!=LastBlend)
            {
                const float Scale = float(Requested/RestCm);
                for (int32 I=SkinCount; I<Count; ++I)
                {
                    Resized[I].X=Rest[I].X*Scale;
                    Resized[I].Z=Rest[I].Z*Scale;
                }
                Springs.ResetRestLengths(Resized);
                LastBlend=Blend;
            }
            int32 Cross=0;
            float Change=0;
            if (Step>0)
            {
                for (int32 I=0; I<Count; ++I)
                    P.SetP(I, P.X(I) + P.V(I)*(Dt*(I<SkinCount ? .5f : .85f)));
                Search.Init(P,Contact.GetThicknessWeighted());
                Contact.Init(P,Dt,Search.GetCollidableSubMesh(),Search.GetDynamicSpatialHash(),
                    Search.GetKinematicColliderSpatialHash(),Search.GetVertexGIAColors(),Search.GetTriangleGIAColors());
                // Use the current proximity pairs, without assuming a cuff position.
                Covered = {};
                for (const auto& C : Contact.GetConstraints())
                {
                    if ((C[0]<SkinCount)==(C[1]<SkinCount)) continue;
                    ++Cross;
                    if (Volume==EVolume::Free)
                        for (int32 J=0; J<4; ++J)
                            if (C[J]<SkinCount) Covered[C[J]/N]=true;
                }
                for (int32 Pass=0; Pass<Iterations; ++Pass)
                {
                    Springs.Apply(P,Dt);
                    Support(bSoft,Target);
                    Contact.Apply(P,Dt);
                    // Constrain cloth to transverse motion and skin to radial motion.
                    // Rigid control uses the same contact rule, with positions pinned.
                    for (int32 I=0; I<SkinCount; ++I)
                    {
                        const float R = bSoft && I>=N && I<SkinCount-N ?
                            (P.P(I)-Initial[I]).Dot(Radial[I]) : 0.f;
                        P.SetP(I, Initial[I]+Radial[I]*R);
                    }
                    for (int32 I=SkinCount; I<Count; ++I) P.P(I).Y=Initial[I].Y;
                }
                for (int32 I=0; I<Count; ++I)
                {
                    const auto Move = P.P(I)-P.X(I);
                    if (Move.ContainsNaN()) return false;
                    Change = FMath::Max(Change,Move.Size());
                    P.V(I) = Move/Dt;
                    P.SetX(I,P.P(I));
                }
            }
            SolveSeconds+=FPlatformTime::Seconds()-Before;
            double Center=0;
            for (int32 I=(SkinRows/2)*N; I<(SkinRows/2+1)*N; ++I)
                Center+=(Initial[I]-P.P(I)).Dot(Radial[I]);
            double Length=0;
            for (int32 I=SkinCount; I<Count; ++I) Length += (P.P(I)-P.P(Side(I,1))).Size();
            Length /= (Count-SkinCount)/N;
            Trace.Appendf(TEXT("%s,%d,%d,%d,%.8f,%.8f,%.8f,%.6f,%.8f\n"),*Name,Step,Cross,Contact.GetConstraints().Num()-Cross,Length,
                100*(AreaSum(false)/Target-1),10*Change,Requested,10*Center/N);
            if (Step==0 || Step==30 || Step==90 || Step==180 ||
                (Step>180 && Step%30==0))
            {
                FString Data(TEXT("x_cm,y_cm,z_cm\n"));
                for (int32 I=0; I<Count; ++I)
                {
                    const auto X=P.P(I);
                    Data.Appendf(TEXT("%.8f,%.8f,%.8f\n"),X.X,X.Y,X.Z);
                }
                const FString File=Dir / FString::Printf(TEXT("%s-%03d.csv"),*Name,Step);
                if (!FFileHelper::SaveStringToFile(Data,*File,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
            }
        }
        UE_LOG(LogTemp,Display,TEXT("TRP_CUFF_TRIAL %s solve_ms_per_step=%.4f total_s=%.3f"),
            *Name,1000*SolveSeconds/LastStep,FPlatformTime::Seconds()-StartTime);
        return true;
    }
};

template<int32 Refinement>
bool CaptureGrid(const FString& Dir)
{
    float TightCm=0;
    int32 RampSteps=60;
    FParse::Value(FCommandLine::Get(),TEXT("TRPCuffCycle="),TightCm);
    FParse::Value(FCommandLine::Get(),TEXT("TRPCuffRamp="),RampSteps);
    if (TightCm<0 || !FMath::IsFinite(TightCm) || RampSteps<1 || RampSteps>180) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_CUFF_GRID rows=%d cycle_cm=%.3f ramp=%d"),FTrial<Refinement>::SkinRows,TightCm,RampSteps);
    float GapMm = 3.6f;
    int32 Neighbors = 4;
    FString Mode = TEXT("global");
    float SigmaMm = 10.f;
    FParse::Value(FCommandLine::Get(),TEXT("TRPCuffVolume="),Mode);
    FParse::Value(FCommandLine::Get(),TEXT("TRPCuffSigmaMm="),SigmaMm);
    if (!FMath::IsFinite(SigmaMm) || SigmaMm<=0 ||
        (Mode!=TEXT("global") && Mode!=TEXT("weighted") && Mode!=TEXT("regional") && Mode!=TEXT("free"))) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_CUFF_VOLUME mode=%s sigma_mm=%f"),*Mode,SigmaMm);
    FParse::Value(FCommandLine::Get(),TEXT("TRPCuffGapMm="),GapMm);
    FParse::Value(FCommandLine::Get(),TEXT("TRPCuffNeighbors="),Neighbors);
    if (!FMath::IsFinite(GapMm) || GapMm<=0 || (Neighbors!=2 && Neighbors!=4)) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_CUFF_SETTINGS gap_mm=%f neighbors=%d"), GapMm, Neighbors);
    FString Trace(TEXT("trial,step,cross_candidates,same_candidates,cuff_cm,volume_change_pct,max_step_mm,rest_cm,center_mm\n"));
    for (const FString Shape : {TEXT("base"),TEXT("slim"),TEXT("muscle"),TEXT("full")})
    {
        for (bool bSoft : {false,true})
        {
            FTrial<Refinement> Trial;
            Trial.TightCm=TightCm;
            Trial.RampSteps=RampSteps;
            if (!Trial.Load(Dir,Shape)) return false;
            if (Mode==TEXT("weighted")) Trial.Volume=EVolume::Weighted;
            if (Mode==TEXT("regional")) Trial.Volume=EVolume::Regional;
            if (Mode==TEXT("free")) Trial.Volume=EVolume::Free;
            if (bSoft && Trial.Volume!=EVolume::Global) Trial.PrepareKernel(.1*SigmaMm);
            if (!Trial.Run(Dir,Shape+(bSoft ? TEXT("-soft") : TEXT("-rigid")),bSoft,.05f*GapMm,Neighbors,Trace)) return false;
        }
    }
    return FFileHelper::SaveStringToFile(Trace,*(Dir / TEXT("trace.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

bool Capture(const FString& Dir)
{
    int32 Rows=49;
    FParse::Value(FCommandLine::Get(),TEXT("TRPCuffRows="),Rows);
    if (Rows==49) return CaptureGrid<1>(Dir);
    if (Rows==97) return CaptureGrid<2>(Dir);
    return false;
}
}
