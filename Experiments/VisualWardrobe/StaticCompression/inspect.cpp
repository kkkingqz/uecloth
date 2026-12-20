// Reuse SF7 nearest distances and triangle predicates. No dynamics here.
#include <audit.cpp>
extern "C" void compare_skin(int nv,int nf,const int* faces,const V* x,int nr,const int* inner,
                            const V* shell,int steps,const V* samples,int* counts) {
    Surface original(nf,faces),reserve(nr,inner);
    original.update(x);
    reserve.update(shell);
    Hits ref;
    original.pairs(0,original,0,ref);
    const set<Pair> known(ref.begin(),ref.end());
    #pragma omp parallel num_threads(6)
    {
        Surface skin(nf,faces);
        #pragma omp for schedule(static)
        for(int i=0;i<steps;i++) {
            skin.update(samples+i*nv);
            Hits self,hits;
            skin.pairs(0,skin,0,self);
            skin.pairs(0,reserve,0,hits);
            int added=0;
            for(auto pair:self) added+=!known.count(pair);
            int* row=counts+4*i;
            row[0]=ref.size(); row[1]=self.size(); row[2]=added; row[3]=hits.size();
        }
    }
}
