// Compare exact triangle IDs using the SF7 predicates. Both inputs use mm.
#include "contacts.cpp"

static void difference(const Hits& original, const Hits& current, int* out)
{
    set<Pair> shared(original.begin(), original.end());
    int added=0;
    for (const auto& pair:current) added+=!shared.count(pair);
    out[0]=int(original.size());
    out[1]=int(current.size());
    out[2]=added;
}

extern "C" void compare(int frames,int nv,int nf,const int* f,const V* p,
                        int ng,int nt,const int* t,const V* ref,const V* sim,int* output)
{
    #pragma omp parallel num_threads(6)
    {
        Surface body(nf,f), cloth(nt,t);
        #pragma omp for schedule(static)
        for (int i=0;i<frames;++i)
        {
            body.update(p+nv*i);
            Hits skin,fold,after,afterFold;
            cloth.update(ref+ng*i);
            body.pairs(0,cloth,0,skin);
            cloth.pairs(0,cloth,0,fold);
            cloth.update(sim+ng*i);
            body.pairs(0,cloth,0,after);
            cloth.pairs(0,cloth,0,afterFold);
            difference(skin,after,output+i*6);
            difference(fold,afterFold,output+i*6+3);
        }
    }
}
