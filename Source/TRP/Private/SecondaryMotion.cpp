// V02.3. Transient controller rig. No wardrobe assets or project settings are modified.
#if WITH_EDITOR
#include "CoreMinimal.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/MorphTarget.h"
#include "Animation/Skeleton.h"
#include "BoneControllers/AnimNode_AnimDynamics.h"
#include "BoneControllers/AnimNode_SpringBone.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"

namespace TRPSecondaryMotion
{
constexpr int32 Zones=16, Points=26767, Drivers=5;
constexpr float Dt=1.f/60, Hz=5.f, Ratio=.21f;
constexpr float Omega=UE_TWO_PI*Hz;
constexpr double UnitCm=.56; // one gravity response at 5.6 mm helper displacement
struct FController
{
    FAnimNode_SpringBone Spring;
    FAnimNode_AnimDynamics Dynamics;
    FVector Position=FVector::ZeroVector, Velocity=FVector::ZeroVector, Last=FVector::ZeroVector;

    FVector PrevSpeed=FVector::ZeroVector, RootLast=FVector::ZeroVector, RootSpeed=FVector::ZeroVector;
    FVector Offset[2]{FVector::ZeroVector,FVector::ZeroVector};
    FVector Rate[2]{FVector::ZeroVector,FVector::ZeroVector};

    void Setup(const FName Name, FAnimInstanceProxy& Proxy)
    {
        Spring.SpringBone.BoneName=Name;
        Spring.SpringBone.Initialize(Proxy.GetRequiredBones());
        Spring.SpringStiffness=Omega*Omega;
        Spring.SpringDamping=2*Ratio*Omega;
        Spring.Initialize_AnyThread(FAnimationInitializeContext(&Proxy));

        Dynamics.BoundBone.BoneName=Name;
        Dynamics.ChainEnd.BoneName=Name;
        Dynamics.bLinearSpring=true;
        Dynamics.LinearSpringConstant=Omega*Omega;
        Dynamics.bOverrideLinearDamping=true;
        Dynamics.LinearDampingOverride=1.f-FMath::Exp(-Spring.SpringDamping);
        Dynamics.GravityScale=0; // shared static response, applied once in analysis
        auto& Body=Dynamics.PhysicsBodyDefinitions[0];
        Body.BoundBone.BoneName=Name;
        Body.BoxExtents=FVector(2.);
        Body.LocalJointOffset=FVector::ZeroVector;
        auto& C=Body.ConstraintSetup;
        C.LinearXLimitType=C.LinearYLimitType=C.LinearZLimitType=AnimPhysLinearConstraintType::Free;
        Dynamics.Initialize_AnyThread(FAnimationInitializeContext(&Proxy));
    }

    bool Step(UAnimInstance* Instance, FComponentSpacePoseContext& Pose, int32 Index,
              const FTransform& Target, FVector RootPoint, double Boost, bool First, FVector3f* World, FVector3f* Local)
    {
        const FCompactPoseBoneIndex Bone(Index+1);
        Pose.Pose.SetComponentSpaceTransform(Bone,Target);
        const FVector P=Target.GetLocation();
        FAnimationUpdateContext Update(Pose.AnimInstanceProxy,First?0.f:Dt);
        TArray<FBoneTransform> Transforms;
        auto Read=[&](int32 K,const FTransform& Value)
        {
            if (!Value.IsValid()) return false;
            const FVector Delta=Value.GetLocation()-P;
            World[K*Zones+Index]=FVector3f(Delta);
            Local[K*Zones+Index]=FVector3f(Target.InverseTransformVectorNoScale(Delta)/UnitCm);
            return true;
        };
        auto Evaluate=[&](int32 K,auto& Node)
        {
            Node.PreUpdate(Instance);
            Node.UpdateInternal(Update);
            Transforms.Reset();
            Node.EvaluateSkeletalControl_AnyThread(Pose,Transforms);
            return Transforms.Num()==1 && Transforms[0].BoneIndex==Bone && Read(K,Transforms[0].Transform);
        };
        if (!Evaluate(0,Spring) || !Evaluate(1,Dynamics)) return false;
        if (First) Position=P;
        else FMath::SpringDamper(Position,Velocity,P,(P-Last)/Dt,Dt,Hz,Ratio);
        auto Helper=[&](int32 K,FVector V)
        {
            Pose.Pose.SetComponentSpaceTransform(Bone,FTransform(Target.GetRotation(),V));
            return Read(K,Pose.Pose.GetComponentSpaceTransform(Bone));
        };
        if (!Helper(2,Position)) return false;
        // Two alternative inputs to the engine damper, using only past/current positions.
        const FVector Speed=First?FVector::ZeroVector:(P-Last)/Dt;
        const FVector BaseSpeed=First?FVector::ZeroVector:(RootPoint-RootLast)/Dt;
        const FVector Inertial=(PrevSpeed-Speed)/Dt;
        FVector Extra=(RootSpeed-BaseSpeed)/Dt;
        Extra.X*=2.5;
        Extra.Y*=2.5;
        Extra.Z*=10;
        Extra=Extra.GetClampedToMaxSize(3000.)*Boost;
        for (int32 J=0;J<2;++J)
        {
            const FVector Equilibrium=(Inertial+Extra*double(J))*(UnitCm/981.);
            FMath::SpringDamper(Offset[J],Rate[J],Equilibrium,FVector::ZeroVector,Dt,Hz,Ratio);
            if (!Helper(3+J,P+Offset[J])) return false;
        }
        Last=P;
        PrevSpeed=Speed;
        RootLast=RootPoint;
        RootSpeed=BaseSpeed;
        return true;
    }
};

struct FFields
{
    TArray<UMorphTarget*> Morphs;
    bool Load(FArchive& In)
    {
        for (int32 I=0;I<3*Zones;++I)
        {
            int32 Count=0;
            In << Count;
            if (Count<1 || Count>Points) return false;
            auto* Morph=NewObject<UMorphTarget>(GetTransientPackage(),NAME_None,RF_Transient);
            auto& Model=Morph->GetMorphLODModels().AddDefaulted_GetRef();
            Model.NumBaseMeshVerts=Points;
            Model.Vertices.Reserve(Count);
            int32 Previous=-1;
            for (int32 J=0;J<Count;++J)
            {
                FMorphTargetDelta D{};
                In << D.SourceIdx;
                In.Serialize(&D.PositionDelta,sizeof(FVector3f));
                if (In.IsError() || int32(D.SourceIdx)<=Previous || D.SourceIdx>=Points ||
                    D.PositionDelta.ContainsNaN()) return false;
                Previous=int32(D.SourceIdx);
                Model.Vertices.Add(D);
            }
            if (Morph->GetMorphTargetDeltas(0).Num()!=Count) return false;
            Morphs.Add(Morph);
        }
        return true;
    }

    // Linear CPU blend in the active-vertex order before skinning. Signed coefficients.
    void Blend(const FVector3f* Local, TArray<FVector3f>& Values) const
    {
        Values.Reset();
        Values.AddZeroed(Points);
        for (int32 I=0;I<Morphs.Num();++I)
        {
            const float W=Local[I/3][I%3];
            if (W==0) continue;
            for (const auto& D:Morphs[I]->GetMorphTargetDeltas(0))
                Values[D.SourceIdx]+=D.PositionDelta*W;
        }
    }
};

static bool Track(const FString& Dir, FAnimInstanceProxy& Proxy, UAnimInstance* Instance,
                  const TArray<FString>& Names, const FFields& Fields)
{
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(Dir/TEXT("anchors.bin"))));
    if (!In || In->TotalSize()%(Zones*11*sizeof(double))) return false;
    const int32 Frames=In->TotalSize()/(Zones*11*sizeof(double));
    if (Frames<2 || Frames>10000) return false;
    TUniquePtr<FArchive> Out(IFileManager::Get().CreateFileWriter(*(Dir/TEXT("drivers.bin"))));
    TUniquePtr<FArchive> Shapes(IFileManager::Get().CreateFileWriter(*(Dir/TEXT("shapes.bin"))));
    if (!Out || !Shapes) return false;
    TArray<FController> Nodes;
    Nodes.SetNum(Zones);
    for (int32 I=0;I<Zones;++I) Nodes[I].Setup(FName(*Names[I]),Proxy);
    TArray<FVector3f> Values;
    double Start=FPlatformTime::Seconds();
    for (int32 F=0;F<Frames;++F)
    {
        FMemMark Mark(FMemStack::Get());
        FComponentSpacePoseContext Pose(&Proxy);
        Pose.ResetToRefPose();
        FVector3f World[Zones*Drivers], Local[Zones*Drivers];
        for (int32 I=0;I<Zones;++I)
        {
            double A[11];
            In->Serialize(A,sizeof(A));
            FTransform T(FQuat(A[3],A[4],A[5],A[6]),FVector(A[0],A[1],A[2]));
            if (In->IsError() || !T.IsValid() || !(A[10]>=0 && A[10]<=1) || !Nodes[I].Step(Instance,Pose,I,T,FVector(A[7],A[8],A[9]),A[10],F==0,World,Local))
            {
                UE_LOG(LogTemp,Error,TEXT("TRP_SECONDARY_NODE frame=%d zone=%d"),F,I);
                return false;
            }
        }
        Out->Serialize(World,sizeof(World));
        Out->Serialize(Local,sizeof(Local));
        for (int32 K=0;K<Drivers;++K)
        {
            Fields.Blend(Local+K*Zones,Values);
            Shapes->Serialize(Values.GetData(),Points*sizeof(FVector3f));
        }
        if (Out->IsError() || Shapes->IsError()) return false;
    }
    UE_LOG(LogTemp,Display,TEXT("TRP_SECONDARY track=%s frames=%d seconds=%.4f"),*Dir,Frames,FPlatformTime::Seconds()-Start);
    return In->AtEnd() && Out->Close() && Shapes->Close();
}

bool Run(UWorld* World,const FString& Path)
{
    TArray<FString> Names,Profiles;
    if (!FFileHelper::LoadFileToStringArray(Names,*(Path/TEXT("zones.txt"))) || Names.Num()!=Zones ||
        !FFileHelper::LoadFileToStringArray(Profiles,*(Path/TEXT("profiles.txt"))) || Profiles.IsEmpty()) return false;
    auto* Mesh=NewObject<USkeletalMesh>();
    TArray<FBoneIndexType> Required;
    {
        FReferenceSkeletonModifier Editor(Mesh->GetRefSkeleton(),nullptr);
        Editor.Add(FMeshBoneInfo(TEXT("root"),TEXT("root"),-1),FTransform::Identity);
        Required.Add(0);
        for (const FString& Name:Names)
        {
            Editor.Add(FMeshBoneInfo(FName(*Name),Name,0),FTransform::Identity);
            Required.Add(Required.Num());
        }
    }
    auto* Skeleton=NewObject<USkeleton>();
    if (!Skeleton->MergeAllBonesToBoneTree(Mesh,false)) return false;
    Mesh->SetSkeleton(Skeleton);
    auto* Actor=World->SpawnActor<AActor>();
    if (!Actor) return false;
    auto* Comp=NewObject<USkeletalMeshComponent>(Actor);
    Comp->RegisterComponent();
    auto* Instance=NewObject<UAnimSingleNodeInstance>(Comp);
    struct FBenchProxy : FAnimInstanceProxy
    {
        using FAnimInstanceProxy::FAnimInstanceProxy;
        using FAnimInstanceProxy::InitializeObjects;
    };
    FBenchProxy Proxy(Instance);
    Proxy.InitializeObjects(Instance);
    Proxy.GetRequiredBones().InitializeTo(Required,UE::Anim::FCurveFilterSettings(),*Mesh);
    for (const auto& Profile:Profiles)
    {
        TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*(Path/Profile/TEXT("fields.bin"))));
        FFields Fields;
        if (!In || !Fields.Load(*In) || !In->AtEnd()) return false;
        for (const auto* Clip:{TEXT("motion"),TEXT("roll")})
            if (!Track(Path/Profile/Clip,Proxy,Instance,Names,Fields)) return false;
    }
    Actor->Destroy();
    return true;
}
}
#endif
