#pragma once
#include "Room.h"
#include "Garment/TissueMovement.h"

namespace TRPRoom
{
// The oscillator state stays in cm, before artistic amplitude and mesh limits.
// It is never fed back from a clipped vertex or a compressed surface.
struct FTissueOscillator
{
    using V=FVector3d;
    using P=FVector3f;
    using FRig=TissueKinematics::FData;
    static constexpr int32 Count=TissueKinematics::Count;
    struct FGradient { int32 Zone; double U,W; };
    struct FFace { int32 A,B,C,Start,End; V Projection=V::ZeroVector; };

    FParameters Parameters;
    V Position[Count]{}, Velocity[Count]{}, Pulse=V::ZeroVector;
    TArray<FFace> Faces;
    TArray<FGradient> Slopes;

    void Bind(const FRig& Rig)
    {
        TArray<int32> Index;
        Index.Init(INDEX_NONE,Rig.N);
        for (int32 K=0;K<Rig.A;++K) Index[Rig.Active[K]]=K;
        for (int32 I=0;I<Rig.Tri.Num();I+=3)
        {
            const int32 A=Rig.Tri[I],B=Rig.Tri[I+1],C=Rig.Tri[I+2];
            if (Index[A]<0 && Index[B]<0 && Index[C]<0) continue;
            const int32 Start=Slopes.Num();
            for (int32 J=0;J<Count;++J)
            {
                auto Weight=[&](int32 N)->double {return Index[N]<0?0.:Rig.Mask[Index[N]*Count+J];};
                const double U=Weight(B)-Weight(A), W=Weight(C)-Weight(A);
                if (U!=0 || W!=0) Slopes.Add({J,U,W});
            }
            if (Start!=Slopes.Num()) Faces.Add({A,B,C,Start,Slopes.Num()});
        }
    }

    // Exact step for a constant target, including critical and overdamped contact.
    static void Advance(V& X,V& Speed,const V& Target,double W,double Decay)
    {
        constexpr double Dt=1./60;
        const V Y=X-Target;
        const double D=Decay*Decay-W*W, R=FMath::Sqrt(FMath::Abs(D));
        double C,S;
        if (D>1.e-9)
        {
            const double A=FMath::Exp((-Decay+R)*Dt), B=FMath::Exp((-Decay-R)*Dt);
            C=(A+B)*.5;
            S=(A-B)/(2.*R);
        }
        else
        {
            const double E=FMath::Exp(-Decay*Dt);
            C=E*FMath::Cos(R*Dt);
            S=E*(R<1.e-4?Dt:FMath::Sin(R*Dt)/R);
        }
        X=Target+Y*(C+Decay*S)+Speed*S;
        Speed=Speed*(C-Decay*S)-Y*(W*W*S);
    }

    // Bound the loss of signed area on the posed triangle before cloth pressure.
    // Each zone contributes one rank-one update. Include pairwise cross terms
    // where two masks overlap. Only shrinking terms enter the conservative bound.
    void Limit(const TArray<P>& Base,V* Q)
    {
        double Scale[Count];
        for (double& S:Scale) S=1.;
        for (auto& F:Faces)
        {
            const V U=V(Base[F.B])-V(Base[F.A]), W=V(Base[F.C])-V(Base[F.A]), N=U^W;
            const double Area2=N.SizeSquared();
            F.Projection=Area2<1.e-18?V::ZeroVector:N/Area2;
            if (Area2<1.e-18) continue;
            double Loss=0;
            for (int32 I=F.Start;I<F.End;++I)
            {
                const auto& A=Slopes[I];
                const V T=Q[A.Zone];
                Loss+=FMath::Max(0.,-(N|((T^W)*A.U+(U^T)*A.W)));
                for (int32 K=F.Start;K<I;++K)
                {
                    const auto& B=Slopes[K];
                    Loss+=FMath::Max(0.,-(N|(T^Q[B.Zone]))*(A.U*B.W-A.W*B.U));
                }
            }
            if (Loss<=.60*Area2) continue;
            const double Ratio=Loss/Area2;
            const double Safe=(.60+.25*FMath::Tanh((Ratio-.60)/.25))/Ratio;
            for (int32 I=F.Start;I<F.End;++I)
            {
                double& S=Scale[Slopes[I].Zone];
                S=FMath::Min(S,Safe);
            }
        }
        for (int32 J=0;J<Count;++J) Q[J]*=Scale[J];
    }

    // Pressure is applied along the new normals after oscillation. Shorten only
    // problematic displacements and revisit neighbours sharing the same vertices.
    void LimitContact(const TArray<P>& Base,P* Skin,TArray<float>& Depth,TArray<float>& State) const
    {
        for (int32 Pass=0;Pass<6;++Pass)
        {
            bool Changed=false;
            for (const auto& F:Faces)
            {
                const V N=F.Projection;
                if (N.IsZero()) continue;
                const V U=V(Skin[F.B])-V(Skin[F.A]), W=V(Skin[F.C])-V(Skin[F.A]);
                const double End=N|(U^W);
                if (End>=.08) continue;
                const V A=V(Base[F.B])-V(Base[F.A]), B=V(Base[F.C])-V(Base[F.A]);
                const double Start=N|(A^B);
                // The signed area along the interpolation is a quadratic.
                const double Loss=FMath::Max(0.,-(N|(((U-A)^B)+(A^(W-B)))))+
                    FMath::Max(0.,-(N|((U-A)^(W-B))));
                const float Scale=float(FMath::Clamp((Start-.09)/FMath::Max(Loss,1.e-12),0.,1.));
                for (int32 I:{F.A,F.B,F.C})
                {
                    Skin[I]=Base[I]+(Skin[I]-Base[I])*Scale;
                    State[I]=Depth[I]*=Scale;
                }
                Changed=true;
            }
            if (!Changed) break;
        }
    }

    void Step(const FRig& D,int32 Frame,TissueKinematics::EMode Mode,const float* PressureSignal,
              const TArray<P>& Base,V* Q,TArray<P>& Delta,FSimulation& Sim)
    {
        using E=TissueKinematics::EMode;
        const auto* Value=Parameters.V;
        constexpr int32 ZoneScale[Count]={Chest,Chest,Abdomen,UpperArm,UpperArm,Thigh,Thigh};
        Sim.Moving=false;
        for (int32 J=0;J<Count;++J)
        {
            const auto& Z=D.Zones[J];
            const double Load=PressureSignal?FMath::Clamp(double(PressureSignal[J]),0.,1.):0.;
            const double W0=2.*UE_DOUBLE_PI*Z.Hz, W=W0*Value[Frequency];
            const double Stiffness=1.+2.*Load;
            auto At=[&](int32 K){return D.At(K,Z.Bone).Apply(Z.Centre);};
            V Force=V::ZeroVector;
            if (Mode!=E::Inertia) Force=V(0,0,-981)-D.At(Frame,Z.Bone).Down();
            if (Mode!=E::Gravity && Frame>=2)
                Force-=(3600.*Value[InertiaScale])*(At(Frame)-2.*At(Frame-1)+At(Frame-2));
            const V Target=Force*(Z.Gain/(W0*W0*Stiffness));
            Velocity[J]+=Pulse*(Z.Limit*W);
            Advance(Position[J],Velocity[J],Target,W*FMath::Sqrt(Stiffness),W*Z.Damping*Value[Drag]*(1.+3.*Load));
            const double Amp=Sim.Options.Kinematics==3?0.:Value[Gain]*Value[ZoneScale[J]];
            const double Max=Z.Limit*Value[Travel];
            const double U=Position[J].Size()*Amp/Max;
            Q[J]=Position[J]*(Amp*(U<1.e-8?1.:FMath::Tanh(U)/U));
            Sim.Moving|=Amp*(Position[J].Size()+Velocity[J].Size()/W)>.001;
        }
        Pulse=V::ZeroVector;
        Limit(Base,Q);
        for (int32 K=0;K<D.A;++K)
        {
            V Offset=V::ZeroVector;
            for (int32 J=0;J<Count;++J) Offset+=Q[J]*D.Mask[K*Count+J];
            Delta[K]=P(Offset);
        }
    }
};
}
