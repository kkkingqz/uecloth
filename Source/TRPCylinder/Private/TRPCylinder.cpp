#include "CoreMinimal.h"
#include "Engine/World.h"
#include "Chaos/TriangleMesh.h"
#include "Chaos/PBDCollisionSpringConstraintsBase.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"

namespace TRPCylinder
{
using namespace Chaos::Softs;
constexpr int32 Skin = 21;
constexpr int32 Band = 5;
constexpr int32 Rings = Skin + Band;
constexpr int32 Middle = Skin / 2;
constexpr int32 BandStart = Middle - Band / 2;
constexpr float Rest = 8.5f;
constexpr float Thickness = 0.18f;
constexpr float Dt = 1.f / 60;
using FProfile = TStaticArray<float, Rings>;

// Volume of stacked polygonal frusta with fixed end caps, in cm^3.
float Volume(const FProfile& R, float AreaFactor)
{
    float Sum = 0;
    for (int32 I = 1; I < Skin; ++I)
        Sum += R[I-1]*R[I-1] + R[I]*R[I-1] + R[I]*R[I];
    return AreaFactor * Sum / 3;
}

float Gradient(const FProfile& R, int32 I, float AreaFactor)
{
    return AreaFactor * (R[I-1] + 4*R[I] + R[I+1]) / 3;
}

enum class ESupport { Return, Pressure, Volume };

struct FScene
{
    int32 Sides;
    float AreaFactor;
    FSolverParticles Particles;
    TArray<FSolverVec3> Directions, Reference;
    TArray<int32> Layers;
    Chaos::FTriangleMesh Mesh;

    explicit FScene(int32 N) : Sides(N), AreaFactor(0.5f * N * FMath::Sin(2*PI/N))
    {
        TArray<Chaos::TVec3<int32>> Faces;
        Particles.AddParticles(Rings*N);
        for (int32 J = 0; J < N; ++J)
            Directions.Emplace(FMath::Cos(2*PI*J/N), FMath::Sin(2*PI*J/N), 0.f);

        for (int32 I = 0; I < Rings; ++I)
        {
            const bool bSkin = I < Skin;
            const int32 Z = bSkin ? I : BandStart + I - Skin;
            for (int32 J = 0; J < N; ++J)
            {
                const int32 K = I*N + J;
                Reference.Add(Directions[J] * (bSkin ? 10.f : 12.f) + FSolverVec3(0, 0, Z));
                Particles.M(K) = Particles.InvM(K) = Particles.PAndInvM(K).InvM = 1;
                Particles.V(K) = FSolverVec3(0);
                if (I == Skin-1 || I == Rings-1) continue; // No stitching between surfaces.
                const int32 Next = I*N + (J+1)%N;
                // UE layer ordering uses the reverse of the Chaos triangle normal.
                Faces.Emplace(K, K+N, Next);
                Faces.Emplace(Next, K+N, Next+N);
                Layers.Add(bSkin ? 0 : 1);
                Layers.Add(bSkin ? 0 : 1);
            }
        }
        Mesh.Init(MoveTemp(Faces));
    }

    // Restrict both surfaces to radial degrees of freedom. Inter-layer contact
    // is evaluated on the full triangle mesh using the engine's PBD constraints.
    int32 Contact(FProfile& R, FPBDTriangleMeshCollisions& Search, FPBDCollisionSpringConstraintsBase& ContactRule)
    {
        for (int32 K = 0; K < Rings*Sides; ++K)
        {
            const FSolverVec3 X = Directions[K%Sides] * R[K/Sides] + FSolverVec3(0,0,Reference[K].Z);
            Particles.SetX(K, X);
            Particles.SetP(K, X);
        }
        Search.Init(Particles, ContactRule.GetThicknessWeighted());
        ContactRule.Init(Particles, Dt, Search.GetCollidableSubMesh(), Search.GetDynamicSpatialHash(),
            Search.GetKinematicColliderSpatialHash(), Search.GetVertexGIAColors(), Search.GetTriangleGIAColors());
        ContactRule.Apply(Particles, Dt);
        int32 Count = 0;
        for (const auto& C : ContactRule.GetConstraints())
            if ((C[0] < Skin*Sides) != (C[1] < Skin*Sides)) ++Count;
        for (int32 I = 0; I < Rings; ++I)
        {
            double Sum = 0;
            for (int32 J = 0; J < Sides; ++J)
                Sum += Particles.P(I*Sides+J).Dot(Directions[J]);
            R[I] = float(Sum / Sides);
        }
        return Count;
    }

    bool Run(ESupport Mode, const TCHAR* Name, float Stiffness, FString& Rows, FString& Shapes)
    {
        FPBDTriangleMeshCollisions Search(0, Rings*Sides, Mesh, false, false);
        // Exclude incident faces before Chaos keeps the nearest three candidates.
        TSet<Chaos::TVec2<int32>> Excluded;
        for (int32 K = 0; K < Rings*Sides; ++K)
        {
            Excluded.Emplace(Chaos::TVec2<int32>(K, K));
            for (int32 Neighbor : Mesh.GetNRing(K, 1)) Excluded.Emplace(Chaos::TVec2<int32>(K, Neighbor));
        }
        FPBDCollisionSpringConstraintsBase ContactRule(0, Rings*Sides, Mesh, &Reference,
            MoveTemp(Excluded), {}, {}, Layers, FSolverVec2(Thickness), 0.9f);
        FProfile R{}, Goal{};
        for (int32 I = 0; I < Rings; ++I) R[I] = I < Skin ? 10.f : 12.f;
        for (int32 Step = 0; Step <= 420; ++Step)
        {
            auto Ramp = [Step](int32 Start, int32 End)
            {
                return FMath::Clamp(float(Step - Start) / (End - Start), 0.f, 1.f);
            };
            const float Tight = Ramp(60,130) - Ramp(310,380);
            const float Activation = Ramp(170,210) - Ramp(250,290);
            const float Guide = FMath::Lerp(12.f, Rest, Tight);
            for (int32 I = 0; I < Skin; ++I)
                Goal[I] = 10.f + Activation * FMath::Max(0.f, 1.f - FMath::Square((I-Middle)/8.f));
            const float Target = Volume(Goal, AreaFactor);
            int32 Candidates = 0;
            // Quasistatic relaxation. No assertion about real-time material response.
            for (int32 Sweep = 0; Sweep < 4; ++Sweep)
            {
                const FProfile Prev = R;
                for (int32 I = 1; I < Skin-1; ++I)
                {
                    const float Return = Stiffness * (Goal[I]-Prev[I]);
                    const float Smooth = 0.12f * (Prev[I-1]+Prev[I+1]-2*Prev[I]);
                    const float Load = Mode == ESupport::Pressure ?
                        0.02f * Gradient(Prev,I,AreaFactor)/(20*AreaFactor) : 0.f;
                    R[I] += Return + Smooth + Load;
                }
                if (Mode == ESupport::Volume)
                {
                    float Norm2 = 0;
                    for (int32 I = 1; I < Skin-1; ++I)
                        Norm2 += FMath::Square(Gradient(R,I,AreaFactor));
                    const float Correction = (Target - Volume(R,AreaFactor)) / Norm2;
                    const FProfile Before = R;
                    for (int32 I = 1; I < Skin-1; ++I)
                        R[I] += Correction * Gradient(Before,I,AreaFactor);
                }
                for (int32 I = 1; I < Skin-1; ++I) R[I] = FMath::Max(Goal[I]-2.f, R[I]);
                for (int32 I = Skin; I < Rings; ++I)
                {
                    const float Smooth = 0.1f * (Prev[FMath::Max(Skin,I-1)] + Prev[FMath::Min(Rings-1,I+1)] - 2*Prev[I]);
                    R[I] = FMath::Max(Guide, Prev[I] + 0.1f*(Rest-Prev[I]) + Smooth);
                }
                Candidates = Contact(R, Search, ContactRule);
                for (float Radius : R)
                    if (!FMath::IsFinite(Radius) || Radius <= 0) return false;
            }
            float MeanBand = 0;
            float MinGap = MAX_flt;
            for (int32 I = 0; I < Band; ++I)
            {
                MeanBand += R[Skin+I]/Band;
                MinGap = FMath::Min(MinGap, R[Skin+I]-R[BandStart+I]);
            }
            if (Step == 60 || Step == 170 || Step == 250 || Step == 420)
            {
                for (int32 I = 0; I < Skin; ++I)
                {
                    Shapes.Appendf(TEXT("%s,%d,%.2f,%d,%d,%.6f,%.6f,"), Name, Sides, Stiffness, Step, I, Goal[I], R[I]);
                    if (I >= BandStart && I < BandStart + Band)
                        Shapes.Appendf(TEXT("%.6f"), R[Skin+I-BandStart]);
                    Shapes.AppendChar('\n');
                }
            }
            Rows.Appendf(TEXT("%s,%d,%.2f,%d,%.4f,%.4f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d\n"),
                Name, Sides, Stiffness, Step, Guide, Activation, Goal[Middle]-R[Middle],
                R[BandStart-1]-Goal[BandStart-1], 100*(Volume(R,AreaFactor)/Target-1),
                100*(MeanBand/Rest-1), MinGap, R[Middle], Candidates);
        }
        return true;
    }
};

bool Capture(const FString& Path)
{
    FString Shapes(TEXT("mode,sides,return_gain,step,z_cm,goal_cm,skin_cm,band_cm\n"));
    FString Rows(TEXT("mode,sides,return_gain,step,guide_cm,activation,indent_cm,shoulder_cm,volume_delta_pct,band_strain_pct,min_radial_gap_cm,center_cm,cross_candidates\n"));
    for (int32 N : {24, 48})
    {
        FScene Scene(N);
        for (float Gain : {0.05f, 0.15f})
        {
            if (!Scene.Run(ESupport::Return, TEXT("return"), Gain, Rows, Shapes)
                || !Scene.Run(ESupport::Pressure, TEXT("pressure"), Gain, Rows, Shapes)
                || !Scene.Run(ESupport::Volume, TEXT("volume"), Gain, Rows, Shapes)) return false;
        }
    }
    const FString ShapePath = FPaths::Combine(FPaths::GetPath(Path), TEXT("rings.csv"));
    return FFileHelper::SaveStringToFile(Shapes, *ShapePath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
        && FFileHelper::SaveStringToFile(Rows, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
}

namespace HybridCloth { bool CheckCompression(const FString& Dir); bool CheckWardrobe(const FString& Dir); bool Run(const FString& Dir); }
namespace HybridCloth::Motion { bool CheckShirts(const FString& Dir); }
namespace HybridCloth::Motion { bool Run(const FString& Dir); }
namespace TissueKinematics { bool Run(const FString& Dir); }
namespace HybridCloth { bool MotionReplay(const FString& Dir); }
namespace StockCloth { bool Release(const FString& Dir); }
namespace StockCloth { bool ProbeSignal(const FString& Dir); }
namespace StockCloth { bool Run(const FString& Dir); }
namespace TRPNative { bool Capture(const FString& Dir); }
namespace TRPCuff { bool Capture(const FString& Dir); }
bool TRPExportBodyIdle(const FString& Path);
bool TRPExportMira(const FString& Path);
namespace TRPMetaHuman { bool Capture(const FString& Path); }

class FTRPCylinderModule final : public IModuleInterface
{
    FString Path;
    struct FExperiment
    {
        const TCHAR* Option;
        const TCHAR* Name;
        bool (*Execute)(const FString&);
    };
    const FExperiment* Selected = nullptr;
public:
    virtual void StartupModule() override
    {
        static const FExperiment Experiments[] = {
            {TEXT("TRPMiraBody="), TEXT("MIRA_BODY"), TRPExportBodyIdle},
            {TEXT("TRPMiraGeometry="), TEXT("MIRA_GEOMETRY"), TRPExportMira},
            {TEXT("TRPMiraMotion="), TEXT("MIRA_MOTION"), TRPMetaHuman::Capture},
            {TEXT("TRPCompression="), TEXT("COMPRESSION"), HybridCloth::CheckCompression},
            {TEXT("TRPTransfer="), TEXT("TRANSFER"), HybridCloth::CheckWardrobe},
            {TEXT("TRPHybrid="), TEXT("HYBRID"), HybridCloth::Run},
            {TEXT("TRPShirts="), TEXT("SHIRTS"), HybridCloth::Motion::CheckShirts},
            {TEXT("TRPSleeveMotion="), TEXT("SLEEVE_MOTION"), HybridCloth::Motion::Run},
            {TEXT("TRPKinematics="), TEXT("KINEMATICS"), TissueKinematics::Run},
            {TEXT("TRPMotionReplay="), TEXT("MOTION_REPLAY"), HybridCloth::MotionReplay},
            {TEXT("TRPRelease="), TEXT("RELEASE"), StockCloth::Release},
            {TEXT("TRPClothSignal="), TEXT("CLOTH_SIGNAL"), StockCloth::ProbeSignal},
            {TEXT("TRPStock="), TEXT("STOCK"), StockCloth::Run},
            {TEXT("TRPNative="), TEXT("NATIVE"), TRPNative::Capture},
            {TEXT("TRPCuff="), TEXT("CUFF"), TRPCuff::Capture},
            {TEXT("TRPCylinder="), TEXT("CYLINDER"), TRPCylinder::Capture},
        };
        for (const FExperiment& Experiment : Experiments)
        {
            if (!FParse::Value(FCommandLine::Get(), Experiment.Option, Path)) continue;
            Selected = &Experiment;
            FWorldDelegates::OnWorldTickStart.AddRaw(this, &FTRPCylinderModule::Run);
            break;
        }
    }
    virtual void ShutdownModule() override
    {
        FWorldDelegates::OnWorldTickStart.RemoveAll(this);
    }
    void Run(UWorld* World, ELevelTick, float)
    {
        if (!World || !World->IsGameWorld() || !World->HasBegunPlay() || IsEngineExitRequested()) return;
        const bool bOK = Selected->Execute(Path);
        UE_LOG(LogTemp, Display, TEXT("TRP_%s_%s"), Selected->Name,
            bOK ? TEXT("COMPLETE") : TEXT("FAILED"));
        FPlatformMisc::RequestExitWithStatus(false, bOK ? 0 : 1);
    }
};
IMPLEMENT_MODULE(FTRPCylinderModule, TRPCylinder)
