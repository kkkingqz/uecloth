#include "TechnicalCover.h"

namespace TRPRoom::Studio
{
void FTechnicalCover::Build(const FMiraSurface& Head,const TRPTissue::FBody& Body,bool Upper,bool Lower)
{
    Skin=FSection();
    Cloth=FSection();
    if (!Upper && !Lower) return;

    // Shared Anny topology, in rest centimetres. The origin relative to the
    // torso differs between profiles, so measure each band on its own body.
    const float Chest=Body.Rest[39938].Z, UnderBust=Body.Rest[66153].Z;
    const float Hip=Body.Rest[63455].Z, Crotch=Body.Rest[60166].Z;
    auto Distance=[&](int32 Id)
    {
        const FVector3f P=Body.Rest[Id];
        // MakeHuman 2403, shoulder to fingertips on each side.
        float Arm=0;
        for (int32 J=Id*Body.Slots;J<(Id+1)*Body.Slots;++J)
        {
            int32 Bone=Body.Index[J];
            if ((Bone>=49 && Bone<74) || (Bone>=75 && Bone<100)) Arm+=Body.Skin[J];
        }
        const float Side=FMath::SmoothStep(8.f,16.f,FMath::Abs(P.X));
        const float Top=FMath::Min(Chest+5.f-2.8f*Side-P.Z,P.Z-UnderBust+1.8f);
        const float Bottom=FMath::Min(Hip+1.f+1.3f*Side-P.Z,P.Z-Crotch+5.f-1.3f*Side);
        return FMath::Min(12.f*(.34f-Arm),FMath::Max(Upper?Top:-100.f,Lower?Bottom:-100.f));
    };

    const auto& M=Head.Mesh;
    TArray<float> Field;
    Field.Init(-100.f,Head.Neutral.Num());
    for (int32 I=0;I<Head.Count;++I)
    {
        const auto Pair=Head.Source[I];
        Field[I]=FMath::Lerp(Distance(Pair.X),Distance(Pair.Y),Head.Blend[I]);
    }

    TArray<int32> Original[2];
    TMap<FIntPoint,int32> Boundary[2];
    for (auto& Map:Original) Map.Init(INDEX_NONE,M.Weld.Num());
    for (int32 I=0;I<M.Indices.Num();I+=3)
    {
        const int32* Face=M.Indices.GetData()+I;
        const float D[]={Field[M.Weld[Face[0]]],Field[M.Weld[Face[1]]],Field[M.Weld[Face[2]]]};
        const int32 NumInside=int32(D[0]>0)+int32(D[1]>0)+int32(D[2]>0);
        for (int32 Mask=NumInside==3?1:0;Mask<=(NumInside?1:0);++Mask)
        {
            auto& Section=Mask?Cloth:Skin;
            int32 Polygon[4],Count=0;
            for (int32 J=0;J<3;++J)
            {
                const int K=(J+1)%3;
                if ((D[J]>0)==bool(Mask))
                {
                    int32& Index=Original[Mask][Face[J]];
                    if (Index<0) Index=Section.Samples.Add({Face[J],Face[J],0});
                    Polygon[Count++]=Index;
                }
                if ((D[J]>0)==(D[K]>0)) continue;
                // Canonical edge order makes both sides meet even on UV seams.
                const bool SwapOrder=M.Weld[Face[J]]>M.Weld[Face[K]];
                const int A=SwapOrder?K:J,B=SwapOrder?J:K;
                const FIntPoint Edge(Face[A],Face[B]);
                auto& Cut=Boundary[Mask].FindOrAdd(Edge,INDEX_NONE);
                if (Cut<0) Cut=Section.Samples.Add({Edge.X,Edge.Y,D[A]/(D[A]-D[B])});
                Polygon[Count++]=Cut;
            }
            for (int32 J=2;J<Count;++J)
                Section.Faces.Append({Polygon[0],Polygon[J-1],Polygon[J]});
        }
    }
    Skin.Prepare(M);
    Cloth.Prepare(M);
}

void FTechnicalCover::FSection::Prepare(const FRecordedPart& Part)
{
    V.SetNumUninitialized(Samples.Num());
    N.SetNumUninitialized(Samples.Num());
    Tangents.SetNum(Samples.Num());
    for (const auto& P:Samples)
    {
        UV.Add(FMath::Lerp(Part.UV[P.A],Part.UV[P.B],P.T));
        Marks.Add(FMath::Lerp(Part.Marks[P.A],Part.Marks[P.B],P.T));
        Kind.Add(FMath::Lerp(Part.Kind[P.A],Part.Kind[P.B],P.T));
    }
}

void FTechnicalCover::FSection::Draw(UProceduralMeshComponent& Component,int32 Id,const FRecordedPart& Part)
{
    for (int32 I=0;I<Samples.Num();++I)
    {
        const auto& P=Samples[I];
        if (P.A==P.B)
        {
            V[I]=Part.V[P.A];
            N[I]=Part.N[P.A];
            Tangents[I]=Part.Tangent[P.A];
        }
        else
        {
            V[I]=FMath::Lerp(Part.V[P.A],Part.V[P.B],P.T);
            N[I]=FMath::Lerp(Part.N[P.A],Part.N[P.B],P.T).GetSafeNormal();
            const auto Axis=FMath::Abs(N[I].Z)>.98?FVector::RightVector:FVector::UpVector;
            Tangents[I].TangentX=(Axis^N[I]).GetSafeNormal();
        }
    }
    if (!Component.GetProcMeshSection(Id))
        Component.CreateMeshSection(Id,V,Faces,N,UV,Marks,Kind,{},{},Tangents,false);
    else Component.UpdateMeshSection(Id,V,N,UV,Marks,Kind,{},{},Tangents);
}
}
