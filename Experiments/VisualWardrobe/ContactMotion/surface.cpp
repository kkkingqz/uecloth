// Match exact pairs against the gravity pose and three matching unpressed references.
#include "../StaticCompression/inspect.cpp"
static int Added(const Hits& now,const Hits& before)
{
    const set<Pair> known(before.begin(),before.end());
    int added=0;
    for(auto p:now) added+=!known.count(p);
    return added;
}
extern "C" void classify(int nv,int nf,const int* faces,int nr,const int* inner,const V* shell,
                         int n,const V* samples,int* counts)
{
    Surface reserve(nr,inner);
    reserve.update(shell);
    vector<Hits> self(n),core(n);
    #pragma omp parallel num_threads(4)
    {
        Surface skin(nf,faces);
        #pragma omp for schedule(static)
        for(int i=0;i<n;i++) {
            skin.update(samples+i*nv);
            skin.pairs(0,skin,0,self[i]);
            skin.pairs(0,reserve,0,core[i]);
        }
    }
    for(int i=0;i<n;i++) {
        auto* row=counts+10*i;
        row[0]=self[i].size();
        row[1]=core[i].size();
        for(int k=0;k<4;k++){
            row[2+2*k]=Added(self[i],self[k]);
            row[3+2*k]=Added(core[i],core[k]);
        }
    }
}
