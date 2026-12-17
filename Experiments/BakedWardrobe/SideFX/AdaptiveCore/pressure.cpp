#include "../StandingGravity/intersections.cpp"
#include <omp.h>
extern "C" void moving_tool(int n,int nf,int nc,int steps,const int* f,const int* c,
        const V* rest,int m,const V* tool,int count,const int* ids,const V* y,int* out) {
    #pragma omp parallel num_threads(6)
    {
        Surface skin(nf,f),press(nc,c);
        vector<V> v(rest,rest+n);
        #pragma omp for schedule(static)
        for(int t=0;t<steps;t++){
            for(int i=0;i<count;i++)v[ids[i]]=y[t*count+i];
            skin.update(v.data());
            press.update(tool+t*m);
            Hits hits;
            skin.pairs(0,press,0,hits);
            out[t]=hits.size();
        }
    }
}
