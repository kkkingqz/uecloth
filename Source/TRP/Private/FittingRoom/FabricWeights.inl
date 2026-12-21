// Shared by the V09 editor and V12 runtime. Mesh owns all arrays until after removal from the solver.
struct FFabricMesh : TRPGarment::TMesh<FLayout>
{
    TArray<FName> Names;
    TArray<TArray<float>> Maps;
    TArray<FName> GetWeightMapNames(int32 Index) const override
    {
        auto Out=TMesh::GetWeightMapNames(Index);
        Out.Append(Names);
        return Out;
    }
    TMap<FString,int32> GetWeightMapIndices(int32 Index) const override
    {
        auto Out=TMesh::GetWeightMapIndices(Index);
        for (int32 I=0;I<Names.Num();++I) Out.Add(Names[I].ToString(),I+1);
        return Out;
    }
    TArray<TConstArrayView<float>> GetWeightMaps(int32 Index) const override
    {
        auto Out=TMesh::GetWeightMaps(Index);
        for (const auto& Map:Maps) Out.Add(Map);
        return Out;
    }
    bool ApplyFabric(const FString& Path,Chaos::Softs::FCollectionPropertyMutableFacade& Props,float Scale)
    {
        TUniquePtr<FArchive> In(IFileManager::Get().CreateFileReader(*Path));
        return In && ReadFabric(In.Get(),Props,Scale);
    }
    bool ReadFabric(FArchive* In,Chaos::Softs::FCollectionPropertyMutableFacade& Props,float Scale)
    {
        int32 Count=0;
        *In<<Count;
        if (Count<1 || Count>L.Positions.Num() || In->TotalSize()!=4+32*(Count+1)) return false;
        float Mean[8];
        In->Serialize(Mean,sizeof(Mean));
        const TCHAR* Keys[]={TEXT("XPBDAnisoSpringStiffnessWarp"),TEXT("XPBDAnisoSpringStiffnessWeft"),
            TEXT("XPBDAnisoSpringStiffnessBias"),TEXT("BendingElementStiffness"),TEXT("MassValue"),
            TEXT("DampingCoefficient"),TEXT("SelfCollisionThickness"),TEXT("SelfCollisionKinematicColliderFriction")};
        for (int32 K=0;K<8;++K)
        {
            TArray<float> Field;
            Field.SetNumZeroed(L.Positions.Num());
            In->Serialize(Field.GetData(),Count*sizeof(float));
            const float Factor=K==4?.001f*Scale:(K==6?.1f:1.f);
            float Lo=MAX_flt,Hi=-MAX_flt;
            for (int32 I=0;I<Count;++I)
            {
                float& X=Field[I];
                if (!FMath::IsFinite(X) || X<0 || !FMath::IsFinite(Mean[K])) return false;
                X*=Factor;
                Lo=FMath::Min(Lo,X);
                Hi=FMath::Max(Hi,X);
            }
            const bool Weighted=K<=4 && Hi>Lo;
            const FName Name(*FString::Printf(TEXT("Panel%d"),K));
            if (Weighted)
            {
                for (int32 I=0;I<Count;++I) Field[I]=(Field[I]-Lo)/(Hi-Lo);
                Names.Add(Name);
                Maps.Add(MoveTemp(Field));
            }
            auto SetField=[&](const TCHAR* Key)
            {
                const int32 Id=Props.GetKeyNameIndex(FName(Key));
                if (Id<0) return false;
                if (Weighted)
                {
                    Props.SetWeightedValue(Id,Lo,Hi);
                    Props.SetStringValue(Id,Name.ToString());
                }
                else Props.SetValue(Id,Mean[K]*Factor);
                return true;
            };
            if (!SetField(Keys[K]) || (K==3 && !SetField(TEXT("BucklingStiffness"))) ||
                (K==6 && !SetField(TEXT("SelfCollisionKinematicColliderThickness")))) return false;
            UE_LOG(LogTemp,Display,TEXT("V94_PARAM %s mean=%g lo=%g hi=%g map=%d"),Keys[K],Mean[K]*Factor,Lo,Hi,int(Weighted));
        }
        return In->AtEnd() && !In->IsError();
    }
};
