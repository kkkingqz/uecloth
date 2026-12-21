#if WITH_EDITOR
#include "SurfacePlayback.h"
#include "FrameStudyBridge.h"
#include "DressedMotionStudy.h"
#include "FabricLab.h"
#include "Garment/PatternCloth.h"
#include "ChaosCloth/ChaosClothConstraints.h"
#include "ChaosCloth/ChaosClothingSimulationCloth.h"
#include "ChaosCloth/ChaosClothingSimulationSolver.h"
#include "Misc/FileHelper.h"
#include "HAL/PlatformMemory.h"
#include "HAL/IConsoleManager.h"
#include "ShaderCompiler.h"
#include "RHI.h"
#include "UnrealClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

namespace TRPRoom { bool CheckDressedRig(); }
namespace TRPRoom::Free
{
using FVec=FVector3f;
static FVec Cm(FVec P){return FVec(P.Y,P.X,P.Z)*100.f;}
static FVec Meters(FVec P){return FVec(P.Y,P.X,P.Z)*.01f;}
struct FCase
{
    FString Id,Item,Clip,Level,Body,Option;
    int32 Count=0,Sub=0,It=0,Stride=0,Refresh=0,Kinematic=0,Blend=0,Change=0,Undo=0;
    bool Parse(const FString& Line)
    {
        TArray<FString> T;
        if (Line.ParseIntoArrayWS(T)!=15) return false;
        Id=T[0]; Item=T[1]; Clip=T[2]; Level=T[3]; Body=T[4]; Option=T[5];
        for (const FString& K:T)
            if (K.Contains(TEXT("/")) || K.Contains(TEXT("..")) || K.Contains(TEXT("\\"))) return false;
        int32 I=6;
        for (int32* V:{&Count,&Sub,&It,&Stride,&Refresh,&Kinematic,&Blend,&Change,&Undo})
            if (!LexTryParseString(*V,*T[I++])) return false;
        return Count>1 && Count<=500 && Sub>=1 && Sub<=8 && It>=1 && It<=12 &&
            Stride>=1 && Stride<=2 && Refresh>=1 && Refresh<=8;
    }
};

template<class T> static bool Read(FArchive& File,TArray<T>& X,int32 Limit)
{
    int32 N=0;
    File<<N;
    if (N<1 || N>Limit || File.IsError()) return false;
    X.SetNumUninitialized(N);
    File.Serialize(X.GetData(),int64(N)*sizeof(T));
    return !File.IsError();
}
struct FLayout
{
    TArray<FVec> Positions,Normals;
    TArray<uint32> Indices,PatternIndices,PatternToWeldedIndices;
    TArray<FVector2f> PatternPositions;
    TArray<FClothVertBoneData> BoneData;
};
#include "FabricWeights.inl"
struct FSolve
{
    FFabricMesh Mesh;
    Chaos::FClothingSimulationConfig Config;
    TUniquePtr<Chaos::FClothingSimulationCloth> Cloth;
    TUniquePtr<Chaos::FClothingSimulationSolver> Solver;
    TArray<int32> Ids,Skin,Links;
    TArray<float> Weights;
    TArray<FVec> Start,Proxy;
    int32 Range=INDEX_NONE,Dynamic=0,Sub=0,It=0;
    float Pin=0,Error=0,Mass=0;
    TRPGarment::FMaterial Material;
    ~FSolve(){if (Solver) Solver->RemoveCloth(Cloth.Get());}

    TRPGarment::FMaterial Fabric(const FString& Key) const
    {
        auto V=Material;
        if (Key==TEXT("warp")) V.Warp*=.15f;
        if (Key==TEXT("weft")) V.Weft*=.15f;
        if (Key==TEXT("bias")) V.Bias*=.15f;
        if (Key==TEXT("bend")) V.Bend=.08f;
        if (Key==TEXT("damping")) V.Damping=.6f;
        if (Key==TEXT("thickness")) V.Thickness=.55f;
        if (Key==TEXT("friction")) V.Friction=.95f;
        if (Key==TEXT("density")) V.Density*=2;
        return V;
    }
    static bool DynamicProp(Chaos::Softs::FCollectionPropertyFacade& Props,const TCHAR* Key,float Value)
    {
        const FName Name(Key);
        const int32 K=Props.GetKeyNameIndex(Name);
        if (K<0){UE_LOG(LogTemp,Error,TEXT("V07 Missing %s"),Key);return false;}
        Props.SetFlags(K,Props.GetFlags(K)|Chaos::Softs::ECollectionPropertyFlags::Animatable);
        Props.SetValue(K,Value);
        Props.SetDirty(K);
        return true;
    }
    static bool SkinOnly(const FString& Key)
    {
        return Key==TEXT("skin0") || Key==TEXT("skin95");
    }
    bool SkinFriction(const FString& Key,bool Restore)
    {
        // V08.3 changes cloth/body friction only. Preserve cloth/cloth friction.
        auto& P=Config.GetProperties();
        const FName SkinKey(TEXT("SelfCollisionKinematicColliderFriction"));
        const FName SelfKey(TEXT("SelfCollisionFriction"));
        const float Target=Restore?Material.Friction:(Key==TEXT("skin0")?0.f:.95f);
        if (!DynamicProp(P,TEXT("SelfCollisionKinematicColliderFriction"),Target)) return false;
        const float SkinValue=P.GetValue<float>(SkinKey,-1.f);
        const float SelfValue=P.GetValue<float>(SelfKey,-1.f);
        UE_LOG(LogTemp,Display,TEXT("V08_FRICTION skin=%.2f self=%.2f"),SkinValue,SelfValue);
        return SkinValue==Target && SelfValue==Material.Friction;
    }
    bool Set(const FString& Key,bool Restore)
    {
        if (SkinOnly(Key)) return SkinFriction(Key,Restore);
        const auto V=Restore?Material:Fabric(Key);
        auto& P=Config.GetProperties();
        if (Key==TEXT("warp")) return DynamicProp(P,TEXT("XPBDAnisoSpringStiffnessWarp"),V.Warp);
        if (Key==TEXT("weft")) return DynamicProp(P,TEXT("XPBDAnisoSpringStiffnessWeft"),V.Weft);
        if (Key==TEXT("bias")) return DynamicProp(P,TEXT("XPBDAnisoSpringStiffnessBias"),V.Bias);
        if (Key==TEXT("bend")) return DynamicProp(P,TEXT("BendingElementStiffness"),V.Bend) &&
                                      DynamicProp(P,TEXT("BucklingStiffness"),V.Bend);
        if (Key==TEXT("damping")) return DynamicProp(P,TEXT("DampingCoefficient"),V.Damping);
        if (Key==TEXT("thickness")) return DynamicProp(P,TEXT("SelfCollisionThickness"),V.Thickness) &&
                                           DynamicProp(P,TEXT("SelfCollisionKinematicColliderThickness"),V.Thickness);
        if (Key==TEXT("friction")) return DynamicProp(P,TEXT("SelfCollisionKinematicColliderFriction"),V.Friction);
        if (Key==TEXT("density")) return P.SetValue(FName(TEXT("MassValue")),V.Density*DensityScale)>=0;
        return false;
    }
    float DensityScale=1;
    bool Init(FSurfacePlayback& P,const FCase& Case,const FString& Level,int32 Step,bool Changed)
    {
        const auto& A=*P.Hybrid;
        const auto& X=P.Parts[1].Raw;
        Start=X;
        const FString Dir=P.ProfileDir/TEXT("input")/Case.Item;
        TUniquePtr<FArchive> M(IFileManager::Get().CreateFileReader(*(Dir/(Level+TEXT(".mesh")))));
        auto& L=Mesh.L;
        if (!M || !Read(*M,Ids,X.Num()) || !Read(*M,L.Indices,1500000) || !Read(*M,L.PatternPositions,1500000) ||
            !Read(*M,Links,3*X.Num()) || !Read(*M,Weights,3*X.Num()) || !M->AtEnd() ||
            Links.Num()!=3*X.Num() || Weights.Num()!=Links.Num() || L.Indices.Num()%3 ||
            L.Indices.Num()!=L.PatternPositions.Num()) return false;
        for (int32 K:Links) if (!Ids.IsValidIndex(K)) return false;
        struct FInput
        {
            TArray<FVec> Cloth,Body;
            TArray<uint32> BodyFaces;
            TArray<int32> Parents;
        } In;
        for (int32 Id:Ids)
        {
            if (!X.IsValidIndex(Id)) return false;
            In.Cloth.Add(Cm(X[Id]));
            Mesh.Limits.Add(A.Pinned[Id]?0.f:250.f);
            Dynamic+=!A.Pinned[Id];
            auto& Bone=L.BoneData.AddDefaulted_GetRef();
            Bone.NumInfluences=1;
            Bone.BoneIndices[0]=0;
            Bone.BoneWeights[0]=1;
        }
        L.Positions=In.Cloth;
        L.Normals.Init(FVec::ZeroVector,Ids.Num());
        double Area=0,Spatial=0;
        for (int32 I=0;I<L.Indices.Num();I+=3)
        {
            const auto* J=L.Indices.GetData()+I;
            for (int K=0;K<3;++K)
            {
                if (J[K]>=uint32(Ids.Num())) return false;
                L.PatternToWeldedIndices.Add(J[K]);
                L.PatternIndices.Add(I+K);
            }
            auto* U=L.PatternPositions.GetData()+I;
            Area+=FMath::Abs((U[1]-U[0])^(U[2]-U[0]));
            FVec N=(In.Cloth[J[2]]-In.Cloth[J[0]])^(In.Cloth[J[1]]-In.Cloth[J[0]]);
            Spatial+=N.Size();
            for (int K=0;K<3;++K) L.Normals[J[K]]+=N;
        }
        if (!(Spatial>0 && Area>0)) return false;
        for (auto& N:L.Normals) N.Normalize();
        TUniquePtr<FArchive> Collider(IFileManager::Get().CreateFileReader(*(Dir/(Case.Body+TEXT(".body")))));
        if (!Collider || !Read(*Collider,Skin,P.Parts[0].Raw.Num()) || !Read(*Collider,In.BodyFaces,1500000) ||
            !Collider->AtEnd() || In.BodyFaces.Num()%3) return false;
        for (int32 J:Skin) if (!P.Parts[0].Raw.IsValidIndex(J)) return false;
        for (uint32 J:In.BodyFaces) if (J>=uint32(Skin.Num())) return false;
        if (Case.Body==TEXT("caps") || Case.Body==TEXT("stance"))
        {
            TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*(Dir/(Case.Clip+TEXT(".caps")))));
            if (!File || !Read(*File,Proxy,5000000)) return false;
            if (Case.Body==TEXT("stance"))
            {
                if (Proxy.Num()!=Skin.Num() || !File->AtEnd()) return false;
            }
            else if (Proxy.Num()<Case.Count*Skin.Num()) return false;
        }
        for (int32 I=0;I<Skin.Num();++I) In.Body.Add(Cm(Proxy.IsEmpty()?P.Parts[0].Raw[Skin[I]]:Proxy[Proxy.Num()==Skin.Num()?I:Step*Skin.Num()+I]));
        TRPGarment::AttachBody(Mesh,In);
        Material={A.Density,A.Bend,.08f,.22f,.35f,A.Warp,A.Weft,A.Bias,.1f};
        DensityScale=Area/Spatial;
        TRPGarment::Setup(Config,Mesh,TEXT("substeps"),1.f,DensityScale,Changed?Fabric(Case.Option):Material);
        auto Collection=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
        Chaos::Softs::FCollectionPropertyMutableFacade Props(Collection);
        if (Props.SetValue(FName(TEXT("NumSubsteps")),Case.Sub)<0 ||
            Props.SetValue(FName(TEXT("NumIterations")),Case.It)<0 ||
            Props.SetValue(FName(TEXT("MaxNumIterations")),Case.It)<0) return false;
        if (Case.Option==TEXT("fabric") && (!P.Fabric ||
            !Mesh.ApplyFabric(P.ProfileDir/TEXT("chaos.bin"),Props,DensityScale))) return false;
        if (Case.Kinematic) Props.AddValue(FName(TEXT("SelfCollideAgainstKinematicCollidersOnly")),true);
        Config.Initialize({Collection},true);
        if (SkinOnly(Case.Option) && !SkinFriction(Case.Option,!Changed)) return false;
        Cloth=MakeUnique<Chaos::FClothingSimulationCloth>(&Config,&Mesh,TArray<Chaos::FClothingSimulationCollider*>(),0);
        Solver=MakeUnique<Chaos::FClothingSimulationSolver>(&Config,false);
        Solver->SetGravity(FVec(0,0,-981));
        Solver->AddCloth(Cloth.Get());
        Solver->Update(0);
        Range=Cloth->GetParticleRangeId(Solver.Get());
        if (Range==INDEX_NONE || Cloth->GetNumActiveDynamicParticles()!=Dynamic) return false;
        const auto& Rules=Solver->GetClothConstraints(Range);
        return Rules.GetXAnisoSpringConstraints() && Rules.GetSelfCollisionConstraints();
    }
    bool Advance(FSurfacePlayback& P,const FCase& C,int32 Step)
    {
        auto& Y=Mesh.L.Positions;
        const auto& A=*P.Hybrid;
        const int32 N=Ids.Num();
        for (int32 I=0;I<N;++I) if (A.Pinned[Ids[I]]) Y[I]=Cm(P.Parts[1].Raw[Ids[I]]);
        if (Step%C.Refresh==0)
            for (int32 I=0;I<Skin.Num();++I) Y[N+I]=Cm(Proxy.IsEmpty()?P.Parts[0].Raw[Skin[I]]:Proxy[Proxy.Num()==Skin.Num()?I:Step*Skin.Num()+I]);
        Solver->Update(float(C.Stride)/60);
        It=Solver->GetNumUsedIterations();
        Sub=Solver->GetNumUsedSubsteps();
        Pin=Error=Mass=0;
        const auto X=Solver->GetParticleXsView(Range);
        const auto Inv=Solver->GetParticleInvMassesView(Range);
        for (int32 I=0;I<X.Num();++I)
        {
            if (X[I].ContainsNaN() || X[I].SizeSquared()>1.e6f) return false;
            if (I>=N) Error=FMath::Max(Error,(X[I]-Y[I]).Size());
            else if (A.Pinned[Ids[I]]) Pin=FMath::Max(Pin,(X[I]-Y[I]).Size());
            else if (Inv[I]>0) Mass+=1.f/Inv[I];
        }
        return true;
    }
    uint32 StateCRC() const
    {
        const auto X=Solver->GetParticleXsView(Range);
        const auto V=Solver->GetParticleVsView(Range);
        return FCrc::MemCrc32(V.GetData(),V.Num()*sizeof(V[0]),
            FCrc::MemCrc32(X.GetData(),X.Num()*sizeof(X[0])));
    }
    void Present(FSurfacePlayback& P,int32 Blend,TArray<FVec>& Unmixed,float Adaptive)
    {
        auto& Raw=P.Parts[1].Raw;
        const auto X=Solver->GetParticleXsView(Range);
        for (int32 I=0;I<Raw.Num();++I)
        {
            if (P.Hybrid->Pinned[I])
            {
                if (Blend==3) Unmixed.Add(Raw[I]);
                continue;
            }
            FVec D=FVec::ZeroVector;
            for (int32 J=I*3;J<I*3+3;++J)
                D+=(Meters(X[Links[J]])-Start[Ids[Links[J]]])*Weights[J];
            const float W=P.Hybrid->Weight[I];
            float Alpha=Blend==1?1.f:Blend==2?FMath::RoundToFloat(W*3)/3:W;
            if (Blend==3)
            {
                // V08.4. Reduce the visual pull of the guide when cloth departs from it.
                // Both ends stay exact. No change to the state of the solver.
                Unmixed.Add(Start[I]+D);
                const float GapMm=(Raw[I]-(Start[I]+D)).Size()*1000.f;
                Alpha+=Adaptive*W*(1.f-W)*FMath::SmoothStep(4.f,18.f,GapMm);
            }
            Raw[I]=FMath::Lerp(Raw[I],Start[I]+D,Alpha);
        }
    }
};

struct FStudy
{
    TArray<FString> Lines;
    int32 Index=0,Step=0,Warm=0;
    FCase Case;
    FFrameStudyBridge Bridge;
    TUniquePtr<FDressedMotionStudy> Motion;
    const bool RigCheck=CheckDressedRig();
    const bool TimingOnly=FPlatformMisc::GetEnvironmentVariable(TEXT("TRP_FRAME_TIMING"))==TEXT("1");
    const bool Dressing=FParse::Param(FCommandLine::Get(),TEXT("TRPDressingCheck"));
    const bool ShoulderCheck=FParse::Param(FCommandLine::Get(),TEXT("TRPShoulderCheck"));
    TUniquePtr<FSolve> Active;
    TArray<FVec> Positions,Unmixed;
    FString Rows,Level;
    uint32 PreviousState=0;
    double Last=0;
    bool Tick(FSurfacePlayback& P,UWorld* World)
    {
        if (!Warm)
        {
            if (!Bridge.Open() || (!RigCheck && !GSupportsTimestampRenderQueries) || !FFileHelper::LoadFileToStringArray(Lines,*(P.ProfileDir/TEXT("plan.txt"))) || Lines.IsEmpty()) return false;
            if (FParse::Param(FCommandLine::Get(),TEXT("TRPDressedMotion")))
            {
                if (Dressing || Bridge.Handle<0) return false;
                Motion=MakeUnique<FDressedMotionStudy>();
            }
            int32 W=0,H=0;
            World->GetFirstPlayerController()->GetViewportSize(W,H);
            UE_LOG(LogTemp,Display,TEXT("V07_BEGIN %dx%d cases=%d"),W,H,Lines.Num());
        }
        if (TimingOnly && !Motion) return false;
        if (Warm<72)
        {
            ++Warm;
            if (GShaderCompilingManager && GShaderCompilingManager->IsCompiling()) Warm=1;
            return true;
        }
        if (P.ShoulderLab)
        {
            if (!Motion || (!ShoulderCheck && Lines.Num()!=1)) return false;
            if (P.ShoulderPaused && !P.ShoulderStep) { P.Camera(World,false); return true; }
            P.ShoulderStep=false;
            if (!ShoulderCheck && Step==Case.Count && Step>0)
            {
                Active.Reset();
                Step=0;
            }
        }
        const double Now=FPlatformTime::Seconds();
        if (Step)
        {
            const double Gpu=RigCheck ? 0. : FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
            Rows+=FString::Printf(TEXT(",%.6f,%.6f\n"),(Now-Last)*1000,Gpu);
            if (Step==Case.Count)
            {
                const FString Stem=P.ProfileDir/Case.Id;
                if (!TimingOnly)
                {
                    TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(Stem+TEXT(".bin"))));
                    if (!Out) return false;
                    Out->Serialize(Positions.GetData(),Positions.Num()*sizeof(FVec));
                    if (!Out->Close()) return false;
                    if (Case.Blend==3)
                    {
                        if (Unmixed.Num()!=Positions.Num()) return false;
                        TUniquePtr<FArchive> Raw(IFileManager::Get().CreateFileWriter(*(Stem+TEXT(".solver"))));
                        if (!Raw) return false;
                        Raw->Serialize(Unmixed.GetData(),Unmixed.Num()*sizeof(FVec));
                        if (!Raw->Close()) return false;
                    }
                }
                if (!RigCheck && !FFileHelper::SaveStringToFile(Rows,*(Stem+TEXT(".csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
                UE_LOG(LogTemp,Display,TEXT("V07_END %s"),*Case.Id);
                Active.Reset();
                Step=0;
                ++Index;
                return true;
            }
        }
        if (Index==Lines.Num())
        {
            Motion.Reset();
            UE_LOG(LogTemp,Display,TEXT("V07_COMPLETE %d"),Index);
            FPlatformMisc::RequestExit(false);
            return true;
        }
        if (!Step)
        {
            if (!Case.Parse(Lines[Index])) return false;
            UE_LOG(LogTemp,Display,TEXT("V07_START %s"),*Lines[Index]);
            P.SetMode(0);
            if (P.Item!=Case.Item && !P.ChangePair(P.BodyKey,Case.Item)) return false;
            const int32 K=Motion ? 0 : P.Clips.IndexOfByPredicate([this](const auto& Clip){return Clip.Key==Case.Clip;});
            if (K<0) return false;
            if (Motion)
            {
                const bool Bound=Case.Option==TEXT("bound");
                if (P.Clips.Num()!=1 || P.Clips[0].Count!=1 || (Bound ? bool(P.Hybrid) : !P.Hybrid) ||
                    !Motion->Begin(World,P.ProfileDir,Case.Clip,Case.Count)) return false;
                if (P.ShoulderLab)
                {
                    if (Motion->Model.Body.Shoulders.Spine==INDEX_NONE || !Motion->Joined) return false;
                    if (ShoulderCheck)
                    {
                        if (Index==1) P.ShoulderGain=0;
                        if (Index==2) P.ShoulderGain=.5f;
                    }
                    UE_LOG(LogTemp,Display,TEXT("TRP_SHOULDER_START %d %.2f"),Index,P.ShoulderGain);
                }
                UE_LOG(LogTemp,Display,TEXT("V962_SINGLE %s %s %d"),*Case.Item,*Case.Clip,Case.Count);
            }
            else if (Dressing)
            {
                // The input contains a single equipped stance and no motion history.
                if (Bridge.Handle>=0 || P.Clips.Num()!=1 || P.Clips[K].Count!=1 ||
                    (!P.Hybrid && Case.Option!=TEXT("record"))) return false;
            }
            else if (P.Clips[K].Count<Case.Count || !P.Hybrid) return false;
            P.Select(K,false);
            if (TimingOnly && (Case.Clip!=TEXT("whole") || Case.Option!=TEXT("base"))) return false;
            const int32 Samples=TimingOnly ? 1 : Case.Count;
            Positions.Reset(Samples*P.Parts[1].Raw.Num());
            Unmixed.Reset(Case.Blend==3 ? Samples*P.Parts[1].Raw.Num() : 0);
            Rows=TEXT("step,draw_ms,chaos_ms,rss_mib,cache_mib,dynamic,particles,proxy,sub,it,pin_mm,proxy_mm,mass_kg,ispc,level,restart,interval_ms,gpu_ms\n");
            if (Bridge.Handle>=0) Rows.ReplaceInline(TEXT(",interval_ms"),TEXT(",input_ms,output_ms,submit_ms,interval_ms"));
            Level.Empty();
        }
        auto* ISPC=IConsoleManager::Get().FindConsoleVariable(TEXT("p.Chaos.XPBDSpring.ISPC"));
        if (!Step && ISPC) ISPC->Set(Case.Option==TEXT("scalar")?0:1,ECVF_SetByCode);
        // The studio camera is orthographic. Use projected size for near/far LOD.
        const bool Wardrobe=P.ShoulderLab || (P.Fabric && P.Fabric->Shared);
        if (!Wardrobe) P.Display.Zoom=(Case.Option==TEXT("lod") && Step>=Case.Change && Step<Case.Undo)?2.5f:1.f;
        P.Camera(World,false);
        const FString Target=!Wardrobe && P.Display.Zoom>1.5f?FString(TEXT("q25")):Case.Level;
        const bool Rebuild=Level!=Target || (Case.Option==TEXT("rebuild") && (Step==Case.Change || Step==Case.Undo));
        const double Begin=FPlatformTime::Seconds();
        if (Motion && !Step) UE_LOG(LogTemp,Display,TEXT("V966_OPEN %s %d %.6f"),*Case.Id,int(TimingOnly),(Begin-Now)*1000);
        if (TimingOnly) Unmixed.Reset();
        auto& G=P.Parts[1].Raw;
        auto& X=P.Parts[0].Raw;
        const bool Connected=Bridge.Handle>=0;
        if (Connected)
        {
            if (P.ShoulderLab)
            {
                P.ShoulderFrame=Step;
                Motion->Model.Settings.ShoulderFollow=P.ShoulderGain;
                Motion->Reference->Settings.ShoulderFollow=P.ShoulderGain;
            }
            if (Motion && !Motion->Send(Bridge,Index,Step)) return false;
            if (Case.Blend!=3 || Case.Stride!=1 || Case.Refresh!=1 || Case.Body!=TEXT("all") ||
                Case.Option==TEXT("record") || !Bridge.Exchange(Index,Step,false,X,G)) return false;
        }
        else
        {
            P.Stream->Seek(P.Current().Offset+(Dressing?0:Step*P.Stride));
            for (auto& Part:P.Parts) P.Stream->Serialize(Part.Raw.GetData(),Part.Raw.Num()*sizeof(FVec));
            if (P.Stream->IsError()) return false;
        }
        if (Dressing && !Step)
        {
            UE_LOG(LogTemp,Display,TEXT("V961_STANCE %s %08x %08x"),*Case.Id,
                FCrc::MemCrc32(X.GetData(),X.Num()*sizeof(FVec)),
                FCrc::MemCrc32(G.GetData(),G.Num()*sizeof(FVec)));
        }
        const bool Routed=Motion && Motion->Routed();
        const bool Cold=Routed && Motion->Reset;
        const bool Restart=Rebuild || Cold;
        // A fully fitted inner layer has no dynamic particles or Chaos state.
        const bool Bound=Motion && Case.Option==TEXT("bound");
        if (Routed && !Bound && Step && (!Active || Active->StateCRC()!=PreviousState || Rebuild)) return false;
        const double T=FPlatformTime::Seconds();
        if (Bound)
        {
            if (Active || Case.Blend!=3 || (Step && Rebuild)) return false;
            Level=Target;
            Unmixed.Append(G);
        }
        else if (Case.Option!=TEXT("record"))
        {
            if (TimingOnly && Step && Restart) return false;
            if (Restart)
            {
                // Route control starts from this pose's guide. Normal LOD rebuilds keep the displayed drape.
                auto Input=G;
                if (Step && !Cold) for (int32 I=0;I<G.Num();++I)
                    if (!P.Hybrid->Pinned[I]) G[I]=Positions[(Step-1)*G.Num()+I];
                Level=Target;
                Active=MakeUnique<FSolve>();
                FCase Settings=Case;
                if (Settings.Option==TEXT("rebuild")) Settings.Option=TEXT("density");
                if (!Active->Init(P,Settings,Level,Step,Step>=Case.Change && Step<Case.Undo)) return false;
                G=MoveTemp(Input);
            }
            else if ((Step==Case.Change || Step==Case.Undo) && !Active->Set(Case.Option,Step==Case.Undo)) return false;
            if (Step && !Cold && Step%Case.Stride==0 && !Active->Advance(P,Case,Step)) return false;
            if (Step && !Cold) Active->Present(P,Case.Blend,Unmixed,Bridge.Adaptive/1000.f);
            else if (Case.Blend==3) Unmixed.Append(G);
        }
        const double Cost=(FPlatformTime::Seconds()-T)*1000;
        if (Routed && !Bound) PreviousState=Active->StateCRC();
        const double BeforeOutput=FPlatformTime::Seconds();
        if (Connected && !Bridge.Exchange(Index,Step,true,X,G)) return false;
        const double BeforeSubmit=FPlatformTime::Seconds();
        if (P.Fabric)
        {
            if (!P.Fabric->Submit()) return false;
        }
        else for (int I=0;I<2;++I) if (!P.Parts[I].Submit(*P.Display.Mesh,I,Connected || Dressing)) return false;
        const double Cpu=(FPlatformTime::Seconds()-Begin)*1000;
        if (!TimingOnly) Positions.Append(G);
        const auto* A=Active.Get();
        Rows+=FString::Printf(TEXT("%d,%.6f,%.6f,%.3f,%.3f,%d,%d,%d,%d,%d,%.8f,%.8f,%.8f,%d,%s,%d"),
            Step,Cpu,Cost,FPlatformMemory::GetStats().UsedPhysical/1048576.,Positions.GetAllocatedSize()/1048576.,
            A?A->Dynamic:0,A?A->Ids.Num():0,A?A->Skin.Num():0,A?A->Sub:0,A?A->It:0,
            A?10.*A->Pin:0.,A?10.*A->Error:0.,A?double(A->Mass):0.,ISPC?ISPC->GetInt():-1,*Target,int(Restart));
        if (Connected) Rows+=FString::Printf(TEXT(",%.6f,%.6f,%.6f"),
            (T-Begin)*1000,(BeforeSubmit-BeforeOutput)*1000,(FPlatformTime::Seconds()-BeforeSubmit)*1000);
        Last=Now;
        ++Step;
        return true;
    }
};
}

namespace TRPRoom
{
#include "FabricTick.inl"
bool TickFreeStudy(FSurfacePlayback& P,UWorld* World)
{
    static TUniquePtr<Free::FStudy> Study;
    if (!Study) Study=MakeUnique<Free::FStudy>();
    return Study->Tick(P,World);
}
}
#endif
