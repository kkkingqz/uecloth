// Keep the original triangle predicate. Count raw and additional pairs separately.
#include "contacts.cpp"
#include <omp.h>
extern "C" void count_by_area(int n,int nv,int nf,const int* f,const V* p,
    int cv,int cf,const int* c,const V* q,const V* y,const int* group,int* totals){
    #pragma omp parallel num_threads(8)
    {
        Surface skin(nf,f),core(cf,c);
        #pragma omp for schedule(static)
        for(int t=0;t<n;t++){
            int* row=totals+t*16;
            Hits ref,baseCore,self,inner,hits;
            skin.update(p+t*nv);
            core.update(q+t*cv);
            skin.pairs(0,skin,0,ref);
            skin.pairs(0,core,0,baseCore);
            core.pairs(0,core,0,inner);
            skin.update(y+t*nv);
            skin.pairs(0,skin,0,self);
            skin.pairs(0,core,0,hits);
            auto zone=[&](Pair a){return std::max(group[a[0]],group[a[1]]);};
            std::set<Pair> known(ref.begin(),ref.end());
            for(auto a:ref) row[zone(a)]++;
            for(auto a:self){
                row[3+zone(a)]++;
                if(!known.count(a)) row[6+zone(a)]++;
            }
            for(auto a:hits) row[9+group[a[0]]]++;
            for(auto a:baseCore) row[12+group[a[0]]]++;
            row[15]=inner.size();
        }
    }
}
