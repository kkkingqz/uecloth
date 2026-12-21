// Per-frame diagnostics only. Refit both trees over the complete sequence.
#include <audit.cpp>
extern "C" void inspect(int nv,int nf,const int* faces,int nc,int nt,const int* tris,
    int skirt,int strap,int n,int count,const int* support,const double* skin,const double* cloth,
    int* results,double* gaps,int* ids,double* weights) {
    Surface body(nf,faces),fabric(nt,tris);
    auto part=[&](int face){return int(face>=skirt)+int(face>=skirt+strap);};
    for(int k=0;k<n;++k){
        auto x=reinterpret_cast<const V*>(skin)+nv*k;
        auto y=reinterpret_cast<const V*>(cloth)+nc*k;
        body.update(x);
        fabric.update(y);
        Hits pierced,fold;
        fabric.pairs(0,body,0,pierced);
        fabric.pairs(0,fabric,0,fold);
        int* r=results+k*9;
        for(auto h:pierced)r[part(h[0])]++;
        for(auto h:fold){
            int a=part(h[0]),b=part(h[1]);
            r[3+(a==0?b:(a==1?2+b:5))]++;
        }
        for(int i=0;i<count;++i){
            int index=k*count+i;
            V p=y[support[i]];
            Closest query;
            query.find(body.b,0,p);
            auto& t=body.tri(query.index);
            V normal=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
            gaps[index]=sqrt(query.d)*(normal.dot(p-query.point)<0?-1:1);
            ids[index]=query.index;
            reinterpret_cast<V*>(weights)[index]=bary(t,query.point);
        }
    }
}
