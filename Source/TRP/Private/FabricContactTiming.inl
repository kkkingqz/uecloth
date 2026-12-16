// Editor-only Teagan diagnostic. All callbacks belong to one isolated solver.
struct FContactTiming
{
    using FParticles=Chaos::Softs::FSolverParticlesRange;
    const Chaos::FClothConstraints* Cloth=nullptr;
    int32 Rings=0,Refresh=0,Frame=0;
    FString Rows;

    bool Configure(const FString& Path,Chaos::FClothingSimulationConfig& Config,int32 Mode)
    {
        const FString File=Path+TEXT(".timing");
        if (!IFileManager::Get().FileExists(*File)) return true;
        TUniquePtr<FArchive> Data(IFileManager::Get().CreateFileReader(*File));
        if (!Data || Mode!=1 || Data->TotalSize()!=8) return false;
        *Data<<Rings<<Refresh;
        if (Data->IsError() || (Rings!=5 && Rings!=2 && Rings!=1) || Refresh<0 || Refresh>2) return false;
        auto Collection=MakeShared<FManagedArrayCollection>(*Config.GetPropertyCollection());
        Chaos::Softs::FCollectionPropertyMutableFacade Props(Collection);
        const FName Key(TEXT("SelfCollisionDisableNeighborDistance"));
        Props.AddValue(Key,Rings);
        Config.Initialize({Collection},true);
        int32 Index=INDEX_NONE;
        if (Config.GetProperties(0).GetValue<int32>(Key,-1,&Index)!=Rings || Index==INDEX_NONE) return false;
        UE_LOG(LogTemp,Display,TEXT("TRP_TIMING rings=%d refresh=%d"),Rings,Refresh);
        Rows=TEXT("k,stage,kinematic,point,a,b,c,delta_mm\n");
        return true;
    }

    void Record(const FParticles& P,int32 K,const TCHAR* Stage)
    {
        const auto& Springs=*Cloth->GetSelfCollisionConstraints();
        const int32 Body=Springs.GetKinematicCollidingParticles().Num();
        const auto& List=Springs.GetConstraints();
        // A sentinel line distinguishes an empty dynamic list from a missed callback.
        Rows+=FString::Printf(TEXT("%d,%s,%d,-1,-1,-1,-1,0\n"),K,Stage,Body);
        for (int32 I=0;I<List.Num();++I)
        {
            const auto& C=List[I];
            const float Move=10*Springs.GetDelta(P,I).Size()*P.InvM(C[0]);
            Rows+=FString::Printf(TEXT("%d,%s,%d,%d,%d,%d,%d,%.9g\n"),K,Stage,Body,C[0],C[1],C[2],C[3],Move);
        }
    }

    void BeforeContact(FParticles& P,int32 K)
    {
        if (!Rings || Frame!=1) return;
        if (!K && Refresh)
        {
            Record(P,K,TEXT("before"));
            auto& Search=*Cloth->GetSelfCollisionInit();
            auto& Springs=*Cloth->GetSelfCollisionConstraints();
            // The native proximity query reads X. Restore it before Apply,
            // especially for friction and the subsequent velocity update.
            TArray<V> Saved;
            if (Refresh==2)
            {
                Saved.Append(P.XArray().GetData(),P.Size());
                for (int32 J=0;J<P.Size();++J) P.SetX(J,P.P(J));
            }
            Search.Init(P,Springs.GetThicknessWeighted());
            Springs.Init(P,0.f,Search.GetCollidableSubMesh(),Search.GetDynamicSpatialHash(),
                Search.GetKinematicColliderSpatialHash(),Search.GetVertexGIAColors(),Search.GetTriangleGIAColors());
            for (int32 J=0;J<Saved.Num();++J) P.SetX(J,Saved[J]);
        }
        Record(P,K,TEXT("apply"));
    }

    bool Save(const FString& Prefix) const
    {
        return !Rings || FFileHelper::SaveStringToFile(Rows,*(Prefix+TEXT(".contacts")),
            FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
};
