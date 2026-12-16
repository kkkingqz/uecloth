// For a different animation, bind the same waistband vertices to the six nearest
// body points with the weights used by Experiments/SkirtMotion/fixtures.py.
struct FWaistLink
{
    int32 Index[6]{};
    float Weight[6]{};
};
TArray<FWaistLink> Waist;
bool BindWaist()
{
    for (int32 Vertex:Ids)
    {
        if (!In.Cloth.IsValidIndex(Vertex) || In.Body.Num()<6) return false;
        auto& W=Waist.AddDefaulted_GetRef();
        float D[6];
        for (float& V:D) V=MAX_flt;
        for (int32 I=0;I<In.Body.Num();++I)
        {
            float Dist=(In.Cloth[Vertex]-In.Body[I]).SizeSquared();
            if (Dist>=D[5]) continue;
            int32 Id=I;
            for (int32 J=0;J<6;++J) if (Dist<D[J])
            {
                Swap(Dist,D[J]);
                Swap(Id,W.Index[J]);
            }
        }
        float Sum=0;
        for (int32 J=0;J<6;++J) Sum+=(W.Weight[J]=1.f/(.01f+D[J]));
        for (float& V:W.Weight) V/=Sum;
    }
    return true;
}

FVector3f WaistTarget(int32 Pin) const
{
    const auto& W=Waist[Pin];
    FVector3f X=In.Cloth[Ids[Pin]];
    for (int32 J=0;J<6;++J)
    {
        const int32 I=W.Index[J];
        X+=(Tissue.Base[I]-In.Body[I])*W.Weight[J];
    }
    return X;
}
