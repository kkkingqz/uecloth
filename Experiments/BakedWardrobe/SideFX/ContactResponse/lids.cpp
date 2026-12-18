// Test each shared partition just once, keeping the original vertex indices at the rim.
#include "contacts.cpp"
extern "C" void check_lids(int frames,int nv,int nf,int outer,const int* tri,const V* v,int* counts) {
    #pragma omp parallel num_threads(6)
    {
        Surface mesh(nf,tri);
        #pragma omp for
        for(int t=0;t<frames;++t) {
            mesh.update(v+t*nv);
            Hits hits;
            mesh.pairs(0,mesh,0,hits);
            counts[t]=0;
            for(auto pair:hits) if(std::max(pair[0],pair[1])>=outer) counts[t]++;
        }
    }
}
