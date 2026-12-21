#include "TissueModel.h"
#if WITH_EDITOR
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/Skeleton.h"
#include "BoneControllers/AnimNode_SpringBone.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "UObject/StrongObjectPtr.h"

namespace TRPTissue
{
// Optional metadata, generated from the named joints of this particular 2403 profile.
// Existing archives without a sidecar keep their original poses.
bool FShoulderRig::Read(const FString& File,int32 Version)
{
    if (!IFileManager::Get().FileExists(*File)) return true;
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*File));
    if (!In || Version!=2403) return false;
    int32 Tag=0;
    *In << Tag << Spine;
    if (Tag!=2403) return false;
    TSet<int32> Used;
    Used.Add(Spine);
    for (int Side=0;Side<2;++Side)
    {
        *In << Arm[Side] << Breast[Side];
        for (int K=0;K<3;++K) *In << HeadCm[Side][K];
        if (HeadCm[Side].ContainsNaN()) return false;
        Used.Add(Arm[Side]);
        Used.Add(Breast[Side]);
    }
    for (int32 Bone:Used) if (Bone<0 || Bone>=104) return false;
    return Used.Num()==5 && In->AtEnd() && !In->IsError();
}

void FShoulderRig::Apply(FMatrix34* Pose,float Gain) const
{
    if (Spine==INDEX_NONE || Gain==0) return;
    const auto& Trunk=Pose[Spine];
    const FVector Up=FVector(Trunk.A[0][2],Trunk.A[1][2],Trunk.A[2][2]).GetSafeNormal();
    for (int Side=0;Side<2;++Side)
    {
        const auto& Shoulder=Pose[Arm[Side]];
        FVector Relative=FVector::ZeroVector;
        for (int R=0;R<3;++R)
            for (int K=0;K<4;++K)
                Relative[R]+=(Shoulder.A[R][K]-Trunk.A[R][K])*(K==3?1.:HeadCm[Side][K]);
        const double Height=FVector::DotProduct(Relative,Up);
        if (Height<.001) continue;
        for (int R=0;R<3;++R)
            Pose[Breast[Side]].A[R][3]=float(Pose[Breast[Side]].A[R][3]+Gain*Height*Up[R]);
    }
}

bool FBody::Read(const FString& File,const TArray<FString>& Keys)
{
    TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*File));
    if (!In) return false;
    auto Get=[&](auto& V,int32 N)
    {
        V.SetNumUninitialized(N);
        In->Serialize(V.GetData(),int64(N)*sizeof(V[0]));
        return !In->IsError();
    };
    TArray<int32> H;
    TArray<float> W;
    if (!Get(H,5) || (H[0]!=2401 && H[0]!=2402 && H[0]!=2403)) return false;
    // 2401 Anny, 2402 full MakeHuman, 2403 MakeHuman without facial bones.
    if (!Shoulders.Read(FPaths::ChangeExtension(File,TEXT("shoulder")),H[0])) return false;
    NBone=H[0]==2402 ? 163 : 104;
    Slots=H[0]==2401 ? 8 : 12;
    if (H[1]!=NV || H[2]!=NActive || H[3]<0 || H[3]>NV || H[4]!=Keys.Num() ||
        !Get(Rest,NV) || !Get(Faces,137100*3) || !Get(Index,NV*Slots) || !Get(Skin,NV*Slots) ||
        !Get(Joints,H[3]) || !Get(Active,NActive) || !Get(Group,NAnchor) || !Get(Bone,NAnchor) ||
        !Get(Coeff,NAnchor*NBone*4) || !Get(W,NActive*NAnchor) || !Get(Fields,NActive*3)) return false;
    for (int32 I:Faces) if (!Rest.IsValidIndex(I)) return false;
    for (int32 I:Index) if (I>=NBone) return false;
    for (int32 I:Bone) if (I<0 || I>=NBone) return false;
    for (int32 I:Group) if (I<0 || I>=NZone) return false;
    for (const auto& J:Joints)
        if (!(J.Id>=0 && J.Id<NV && J.A>=0 && J.A<NBone && J.B>=0 && J.B<NBone)) return false;
    Dominant.Init(-1,NV);
    for (int32 I=0;I<NActive;++I)
    {
        if (!Rest.IsValidIndex(Active[I]) || (I && Active[I]<=Active[I-1])) return false;
        Starts.Add(Links.Num());
        float Sum=0, Best=0;
        for (int32 K=0;K<NAnchor;++K)
        {
            float Weight=W[I*NAnchor+K];
            if (!(Weight>=0 && Weight<=1.00001f)) return false;
            Sum+=Weight;
            if (Weight>0) Links.Add({K,Weight});
            if (Weight>Best) { Best=Weight; Dominant[Active[I]]=Group[K]; }
        }
        if (!FMath::IsNearlyEqual(Sum,1.f,.0001f)) return false;
    }
    Starts.Add(Links.Num());
    for (const auto& Key:Keys)
    {
        int32 N=0;
        *In << N;
        auto& C=Clips.AddDefaulted_GetRef();
        C.Key=Key;
        C.NBone=NBone;
        if (N<1 || N>5000 || !Get(C.Data,N*NBone)) return false;
    }
    return In->AtEnd() && !Clips.IsEmpty();
}

FVector3f FBody::SkinPoint(int32 I,const FMatrix34* M,FVector3f P,float W) const
{
    FVector3f V=FVector3f::ZeroVector;
    for (int32 J=Slots*I;J<Slots*(I+1);++J)
        if (Skin[J]>0) V+=M[Index[J]].Apply(P,W)*Skin[J];
    return V;
}

struct FChannel
{
    FAnimNode_SpringBone Node;
    FVector Previous, Speed, Root, RootSpeed;
    FVector Local=FVector::ZeroVector, Rate=FVector::ZeroVector;
    FVector Boosted=FVector::ZeroVector, BoostRate=FVector::ZeroVector;
};
struct FProxy : FAnimInstanceProxy
{
    using FAnimInstanceProxy::FAnimInstanceProxy;
    using FAnimInstanceProxy::InitializeObjects;
};
struct FDrive
{
    TStrongObjectPtr<USkeletalMesh> Mesh;
    TStrongObjectPtr<UAnimSingleNodeInstance> Instance;
    TWeakObjectPtr<AActor> Owner;
    TUniquePtr<FProxy> Proxy;
    TArray<FChannel> Channels;
    FVector Rest[NAnchor];
    FName Name(int K) const { return FName(*FString::Printf(TEXT("tissue_%02d"),K)); }
    bool Init(UWorld* World)
    {
        Mesh.Reset(NewObject<USkeletalMesh>());
        TArray<FBoneIndexType> Required;
        {
            FReferenceSkeletonModifier Ref(Mesh->GetRefSkeleton(),nullptr);
            Ref.Add(FMeshBoneInfo(TEXT("root"),TEXT("root"),-1),FTransform::Identity);
            Required.Add(0);
            for (int K=0;K<NAnchor;++K)
            {
                Ref.Add(FMeshBoneInfo(Name(K),Name(K).ToString(),0),FTransform::Identity);
                Required.Add(K+1);
            }
        }
        auto* Skeleton=NewObject<USkeleton>();
        if (!Skeleton->MergeAllBonesToBoneTree(Mesh.Get(),false)) return false;
        Mesh->SetSkeleton(Skeleton);
        Owner=World->SpawnActor<AActor>();
        if (!Owner.IsValid()) return false;
        auto* Comp=NewObject<USkeletalMeshComponent>(Owner.Get());
        Comp->RegisterComponent();
        Instance.Reset(NewObject<UAnimSingleNodeInstance>(Comp));
        Proxy=MakeUnique<FProxy>(Instance.Get());
        Proxy->InitializeObjects(Instance.Get());
        Proxy->GetRequiredBones().InitializeTo(Required,UE::Anim::FCurveFilterSettings(),*Mesh);
        return true;
    }
    void Reset(const FBody& Body)
    {
        Channels.Reset();
        Channels.SetNum(NAnchor);
        for (int K=0;K<NAnchor;++K)
        {
            auto& C=Channels[K];
            C.Node.SpringBone.BoneName=Name(K);
            C.Node.SpringBone.Initialize(Proxy->GetRequiredBones());
            C.Node.Initialize_AnyThread(FAnimationInitializeContext(Proxy.Get()));
            Rest[K]=FVector::ZeroVector;
            for (int J=0;J<Body.NBone;++J)
            {
                const double* W=Body.Coeff.GetData()+4*(K*Body.NBone+J);
                Rest[K]+=FVector(W[0],W[1],W[2]);
            }
        }
    }
};

bool FModel::Init(UWorld* World,const FString& Path)
{
    Root=Path;
    Drive=MakeShared<FDrive>();
    return FFileHelper::LoadFileToStringArray(Profiles,*(Root/TEXT("profiles.txt"))) &&
        FFileHelper::LoadFileToStringArray(Keys,*(Root/TEXT("clips.txt"))) && Drive->Init(World) && Select(0);
}

bool FModel::Select(int32 Index)
{
    FBody Loaded;
    if (!Profiles.IsValidIndex(Index) || !Loaded.Read(Root/(Profiles[Index]+TEXT(".bin")),Keys)) return false;
    Body=MoveTemp(Loaded);
    Profile=Index;
    CurrentPose.SetNumUninitialized(Body.NBone);
    Base.SetNumUninitialized(NV);
    Points.SetNumUninitialized(NV);
    Delta.SetNumUninitialized(NActive);
    return Start(0);
}

bool FModel::Start(int32 Index)
{
    if (!Body.Clips.IsValidIndex(Index)) return false;
    Clip=Index;
    Frame=0;
    Drive->Reset(Body);
    return Pose(true);
}

bool FModel::Advance(bool Surface)
{
    if (Frame>=Last()) return false;
    ++Frame;
    return Pose(false,Surface);
}

bool FModel::Seek(int32 Target,int32 From)
{
    if (From<0 || Target<From || Target>Last()) return false;
    Drive->Reset(Body);
    // Normal seeking replays from zero. V06.3 can cold-start at a later frame.
    for (Frame=From;Frame<Target;++Frame)
        if (!Pose(Frame==From,false)) return false;
    return Pose(Frame==From);
}

bool FModel::Pose(bool First,bool Surface)
{
    // Always start with the immutable clip. Seeking and reapplying must not accumulate lift.
    FMemory::Memcpy(Matrices(),Body.Clips[Clip].Data.GetData()+Frame*Body.NBone,Body.NBone*sizeof(FMatrix34));
    Body.Shoulders.Apply(Matrices(),Settings.ShoulderFollow);
    const auto* M=Matrices();
    if (Surface)
    {
        for (int I=0;I<NV;++I) Base[I]=Body.SkinPoint(I,M,Body.Rest[I],1);
        for (const auto& J:Body.Joints)
        {
            const int I=int(J.Id);
            const FVector3f P=Body.Rest[I];
            const auto& A=M[int(J.A)];
            const auto& B=M[int(J.B)];
            // V01.4 leaves the vertex as skinned when the joint itself is straight.
            bool Bent=false;
            for (int R=0;R<3 && !Bent;++R)
                for (int K=0;K<4;++K)
                    if (FMath::Abs(A.A[R][K]-B.A[R][K])>1.e-6f) { Bent=true; break; }
            if (!Bent) continue;
            Base[I]+= (FMath::Lerp(A.Apply(P),B.Apply(P),J.Alpha)-Base[I])*J.Mix;
        }
    }
    FMemMark Mark(FMemStack::Get());
    FComponentSpacePoseContext PoseCtx(Drive->Proxy.Get());
    PoseCtx.ResetToRefPose();
    FAnimationUpdateContext Update(Drive->Proxy.Get(),First?0.f:Dt);
    TArray<FBoneTransform> Result;
    for (int K=0;K<NAnchor;++K)
    {
        FVector P=FVector::ZeroVector;
        for (int J=0;J<Body.NBone;++J)
        {
            const double* W=Body.Coeff.GetData()+4*(K*Body.NBone+J);
            for (int L=0;L<3;++L) for (int Q=0;Q<4;++Q) P[L]+=W[Q]*M[J].A[L][Q];
        }
        const auto RootPoint=FVector(M[0].Apply(FVector3f(Drive->Rest[K])));
        if (P.ContainsNaN() || RootPoint.ContainsNaN()) return false;
        auto& C=Drive->Channels[K];
        const auto* V=Settings.V[Body.Group[K]];
        const float Omega=UE_TWO_PI*V[frequency];
        C.Node.SpringStiffness=Omega*Omega;
        C.Node.SpringDamping=2*Omega*V[damping];
        const FCompactPoseBoneIndex Bone(K+1);
        PoseCtx.Pose.SetComponentSpaceTransform(Bone,FTransform(P));
        Result.Reset();
        C.Node.PreUpdate(Drive->Instance.Get());
        C.Node.UpdateInternal(Update);
        C.Node.EvaluateSkeletalControl_AnyThread(PoseCtx,Result);
        if (Result.Num()!=1 || Result[0].BoneIndex!=Bone) return false;
        Raw[K]=FVector3f(Result[0].Transform.GetTranslation()-P);
        const FVector Speed=First?FVector::ZeroVector:(P-C.Previous)/Dt;
        const FVector BaseSpeed=First?FVector::ZeroVector:(RootPoint-C.Root)/Dt;
        if (!First)
        {
            const FVector Inertial=(C.Speed-Speed)/Dt;
            FVector Added=(C.RootSpeed-BaseSpeed)/Dt;
            Added.X*=2.5; Added.Y*=2.5; Added.Z*=10;
            const double Unit=.56/981.;
            FMath::SpringDamper(C.Local,C.Rate,Inertial*Unit,FVector::ZeroVector,Dt,V[frequency],V[damping]);
            FMath::SpringDamper(C.Boosted,C.BoostRate,Added.GetClampedToMaxSize(3000.)*Unit,
                FVector::ZeroVector,Dt,V[frequency],V[damping]);
        }
        Accel[K]=FVector3f(C.Local);
        Extra[K]=FVector3f(C.Boosted);
        C.Previous=P; C.Speed=Speed; C.Root=RootPoint; C.RootSpeed=BaseSpeed;
    }
    return !Surface || Apply();
}

bool FModel::Apply()
{
    const auto* M=Matrices();
    FVector3f Motion[NAnchor], Local[NAnchor], Down[NAnchor];
    for (int K=0;K<NAnchor;++K)
    {
        const float* V=Settings.V[Body.Group[K]];
        const auto& R=M[Body.Bone[K]];
        Motion[K]=Settings.Mode==Spring ? Raw[K]+Accel[K]*(V[inertia]-1) : Accel[K]*V[inertia]+Extra[K]*V[extra];
        Motion[K]*=V[amplitude];
        Local[K]=R.Local(Motion[K])/.56f;
        Down[K]=R.Local(FVector3f(0,0,-V[gravity]));
    }
    Peak=0;
    for (float& Value:PeakZone) Value=0;
    Points=Base;
    for (int I=0;I<NActive;++I)
    {
        const int Id=Body.Active[I];
        const FVector3f* Field=Body.Fields.GetData()+I*3;
        auto Map=[&](FVector3f G){return Field[0]*G.X+Field[1]*G.Y+Field[2]*G.Z;};
        const float Side=FMath::Clamp(Body.Rest[Id].X/4.f,-1.f,1.f);
        float Sum=0, Cap=0;
        FVector3f G=FVector3f::ZeroVector, D=FVector3f::ZeroVector;
        for (int J=Body.Starts[I];J<Body.Starts[I+1];++J)
        {
            const auto& Link=Body.Links[J];
            const int K=Link.K;
            const float* V=Settings.V[Body.Group[K]];
            const float W=V[blend]==1 ? Link.Weight : FMath::Pow(Link.Weight,V[blend]);
            const float A=W*(1+Side*V[asymmetry]);
            G+=Down[K]*W;
            if (Settings.Mode==Morph) G+=Local[K]*A;
            else D+=Motion[K]*(A*Field[2].Z/.56f);
            Sum+=W;
            Cap+=W*V[limit];
        }
        const FVector3f Offset=(Body.SkinPoint(Id,M,Map(G),0)+D)/Sum;
        if (Offset.ContainsNaN()) return false;
        Delta[I]=Offset.GetClampedToMaxSize(.1f*Cap/Sum);
        Points[Id]+=Delta[I];
        const float Size=Delta[I].Size()*10;
        Peak=FMath::Max(Peak,Size);
        float& Zone=PeakZone[Body.Dominant[Id]];
        Zone=FMath::Max(Zone,Size);
    }
    return true;
}
}
#endif
