// V06.2. Evaluate actual UE drivers on relative rotations. No assets are saved.
#if WITH_EDITOR
#include "CoreMinimal.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimData/IAnimationDataController.h"
#include "Animation/PoseAsset.h"
#include "Animation/Skeleton.h"
#include "AnimationRuntime.h"
#include "AnimNodes/AnimNode_PoseDriver.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "RBF/RBFSolver.h"

namespace TRPPoseStudy
{
constexpr int32 Expanded=12;
struct FSource : FAnimNode_Base
{
    FQuat Q=FQuat::Identity;
    virtual void Evaluate_AnyThread(FPoseContext& Output) override
    {
        Output.ResetToRefPose();
        Output.Pose[FCompactPoseBoneIndex(1)].SetRotation(Q);
    }
};
struct FProxy : FAnimInstanceProxy
{
    using FAnimInstanceProxy::FAnimInstanceProxy;
    using FAnimInstanceProxy::InitializeObjects;
};

// Each pose drives a different helper's X by one cm. Its translation reads
// back the actual blend, including any pruning/normalization in the asset.
static UPoseAsset* MakeAsset(USkeleton* Skeleton,const TArray<FName>& Names)
{
    const int32 N=Names.Num();
    auto* Sequence=NewObject<UAnimSequence>(GetTransientPackage(),NAME_None,RF_Transient);
    Sequence->SetSkeleton(Skeleton);
    auto& Controller=Sequence->GetController();
    Controller.InitializeModel();
    Controller.OpenBracket(FText::FromString(TEXT("TRP pose basis")),false);
    Controller.SetFrameRate(FFrameRate(60,1),false);
    Controller.SetNumberOfFrames(FFrameNumber(N-1),false);
    TArray<FVector3f> T,S;
    TArray<FQuat4f> R;
    R.Init(FQuat4f::Identity,N);
    S.Init(FVector3f::OneVector,N);
    bool Ok=true;
    for (int32 I=0;I<N;++I)
    {
        T.Init(FVector3f::ZeroVector,N);
        T[I].X=1;
        Ok &= Controller.AddBoneCurve(Names[I],false);
        Ok &= Controller.SetBoneTrackKeys(Names[I],T,R,S,false);
    }
    Controller.NotifyPopulated();
    Controller.CloseBracket(false);
    if (!Ok) return nullptr;
    auto* Asset=NewObject<UPoseAsset>(GetTransientPackage(),NAME_None,RF_Transient);
    Asset->CreatePoseFromAnimation(Sequence,&Names);
    UE_LOG(LogTemp,Display,TEXT("TRP_POSE_ASSET poses=%d tracks=%d"),Asset->GetNumPoses(),Asset->GetNumTracks());
    return Asset->GetNumPoses()==N && Asset->GetNumTracks()==N ? Asset : nullptr;
}

static bool AssetWeights(UPoseAsset* Asset,FProxy& Proxy,const TArray<FName>& Names,const float* In,float* Out)
{
    const int32 N=Names.Num();
    FPoseContext Pose(&Proxy);
    Pose.ResetToRefPose();
    FAnimationPoseData Data(Pose);
    FAnimExtractContext Context;
    for (int32 I=0;I<N;++I)
        Context.PoseCurves.Emplace(Asset->GetPoseIndexByName(Names[I]),Names[I],In[I]);
    if (!Asset->GetAnimationPose(Data,Context)) return false;
    for (int32 I=0;I<N;++I)
        Out[I]=Pose.Pose[FCompactPoseBoneIndex(2+I)].GetTranslation().X;
    return true;
}

static bool Evaluate(FProxy& Proxy,UPoseAsset* Asset,const TArray<FName>& Names,const FString& Path)
{
    const int32 N=Names.Num();
    TUniquePtr<FArchive> Input(IFileManager::Get().CreateFileReader(*(Path/TEXT("rotations.bin"))));
    TUniquePtr<FArchive> Output(IFileManager::Get().CreateFileWriter(*(Path/TEXT("weights.bin"))));
    if (!Input || !Output) return false;
    int32 Groups=0,Count=0;
    *Input << Groups << Count;
    if (Groups<1 || Groups>256 || Count<1 || Count>100000 ||
        Input->TotalSize()!=8+int64(Groups)*(N*16+Count*20)) return false;
    for (int32 G=0;G<Groups;++G)
    {
        FMemMark SolverMark(FMemStack::Get());
        FSource Source;
        FAnimNode_PoseDriver Node;
        Node.DriveOutput=EPoseDriverOutput::DriveCurves;
        Node.SourcePose.SetLinkNode(&Source);
        FBoneReference& Bone=Node.SourceBones.AddDefaulted_GetRef();
        Bone.BoneName=TEXT("joint");
        Bone.Initialize(Proxy.GetRequiredBones());
        FRBFParams& Params=Node.RBFParams;
        Params.TargetDimensions=3;
        Params.SolverType=ERBFSolverType::Interpolative;
        Params.DistanceMethod=ERBFDistanceMethod::Quaternion;
        Params.Function=ERBFFunctionType::Gaussian;
        Params.bAutomaticRadius=false;
        Params.Radius=45;
        Params.NormalizeMethod=ERBFNormalizeMethod::AlwaysNormalize;
        Params.WeightThreshold=0.f;
        TArray<FRBFTarget> Targets;
        for (int32 I=0;I<N;++I)
        {
            FQuat4f Q;
            *Input << Q;
            if (!Q.IsNormalized()) return false;
            FPoseDriverTarget& Target=Node.PoseTargets.AddDefaulted_GetRef();
            Target.DrivenName=Names[I];
            const FRotator Rot=FQuat(Q).Rotator();
            Target.BoneTransforms.AddDefaulted_GetRef().TargetRotation=Rot;
            Targets.AddDefaulted_GetRef().AddFromRotator(Rot);
        }
        auto Solver=FRBFSolver::InitSolver(Params,Targets);
        if (!Solver.IsValid()) return false;
        for (int32 K=0;K<Count;++K)
        {
            FMemMark Mark(FMemStack::Get());
            FQuat4f Q;
            float Angle=0;
            *Input << Q << Angle;
            if (Input->IsError() || !Q.IsNormalized() || !FMath::IsFinite(Angle)) return false;
            Source.Q=FQuat(Q);
            float W[5][Expanded]={};
            const float U=FMath::Clamp(Angle/30.f,0.f,3.f);
            const int32 Index=FMath::Min(FMath::FloorToInt(U),2);
            W[0][Index]=1.f-(U-Index);
            W[0][Index+1]=U-Index;
            FRBFEntry Entry;
            Entry.AddFromRotator(Source.Q.Rotator());
            TArray<FRBFOutputWeight> Weights;
            FRBFSolver::Solve(*Solver,Params,Targets,Entry,Weights);
            for (const auto& Item:Weights) W[1][Item.TargetIndex]=Item.TargetWeight;
            FPoseContext Result(&Proxy);
            Node.Evaluate_AnyThread(Result);
            for (int32 I=0;I<N;++I) W[2][I]=Result.Curve.Get(Names[I]);
            if (!AssetWeights(Asset,Proxy,Names,W[0],W[3]) ||
                !AssetWeights(Asset,Proxy,Names,W[2],W[4])) return false;
            for (auto& Row:W) Output->Serialize(Row,N*sizeof(float));
        }
    }
    if (!Input->AtEnd() || !Output->Close()) return false;
    UE_LOG(LogTemp,Display,TEXT("TRP_POSE_COMPLETE groups=%d frames=%d"),Groups,Count);
    return true;
}

bool Run(UWorld* World,const FString& Path)
{
    const int32 N=FParse::Param(FCommandLine::Get(),TEXT("TRPPoseTwist"))?Expanded:4;
    TArray<FName> Names;
    for (int32 I=0;I<N;++I) Names.Add(FName(*FString::Printf(TEXT("basis_%d"),I)));
    auto* Mesh=NewObject<USkeletalMesh>();
    TArray<FBoneIndexType> Required;
    {
        FReferenceSkeletonModifier Mod(Mesh->GetRefSkeleton(),nullptr);
        Mod.Add(FMeshBoneInfo(TEXT("root"),TEXT("root"),-1),FTransform::Identity);
        Mod.Add(FMeshBoneInfo(TEXT("joint"),TEXT("joint"),0),FTransform::Identity);
        for (FName Name:Names)
            Mod.Add(FMeshBoneInfo(Name,Name.ToString(),0),FTransform::Identity);
        for (int32 I=0;I<N+2;++I) Required.Add(I);
    }
    auto* Skeleton=NewObject<USkeleton>();
    if (!Skeleton->MergeAllBonesToBoneTree(Mesh,false)) return false;
    Mesh->SetSkeleton(Skeleton);
    auto* Asset=MakeAsset(Skeleton,Names);
    if (!Asset) return false;
    auto* Actor=World->SpawnActor<AActor>();
    if (!Actor) return false;
    auto* Comp=NewObject<USkeletalMeshComponent>(Actor);
    Comp->RegisterComponent();
    auto* Instance=NewObject<UAnimSingleNodeInstance>(Comp);
    FProxy Proxy(Instance);
    Proxy.InitializeObjects(Instance);
    Proxy.GetRequiredBones().InitializeTo(Required,UE::Anim::FCurveFilterSettings(),*Mesh);
    const bool Ok=Evaluate(Proxy,Asset,Names,Path);
    Actor->Destroy();
    return Ok;
}
}
#endif
