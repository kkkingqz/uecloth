#include <contacts.cpp>
// Coordinates are in metres. Count triangle pairs on the original visible topology.
extern "C" void compareSurfaces(int nc,const int* tc,int nb,const int* tb,const unsigned char* movable,
    const V* body,const V* cloth,int* result,double* distances)
{
    Surface a(nc,tc),b(nb,tb);
    a.update(cloth);
    b.update(body);
    Hits hits,folds;
    a.pairs(0,b,0,hits);
    a.pairs(0,a,0,folds);
    auto freeFace=[&](int i){return movable[tc[3*i]] || movable[tc[3*i+1]] || movable[tc[3*i+2]];};
    result[0]=hits.size(); result[1]=folds.size();
    result[2]=result[3]=0;
    for(auto h:hits) result[2]+=freeFace(h[0]);
    for(auto h:folds) result[3]+=freeFace(h[0]) || freeFace(h[1]);
    int n=1+*std::max_element(tc,tc+3*nc);
    for(int i=0;i<n;++i) if(movable[i]){
        Plane q;
        q.distance2=100.;
        q.find(b.b,0,cloth[i]);
        distances[i]=1000.*sqrt(q.distance2);
    }
}
