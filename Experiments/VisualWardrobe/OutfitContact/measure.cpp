// Geometry audit only. Refit the skin once for all stages of a recorded frame.
#include <audit.cpp>
extern "C" void layers(int nb,int nf,const int* body,int nv,int nt,const int* garment,
        int outer,int belt,int outerV,int beltV,int frames,int views,
        const V* skin,const V* cloth,int* counts) {
    Surface x(nf,body),y(nt,garment);
    Surface first(outer,garment),inner(nt-outer-belt,garment+3*(outer+belt));
    auto part=[&](int i){return int(i>=outer)+int(i>=outer+belt);};
    for(int k=0;k<frames;k++){
        x.update(skin+k*nb);
        for(int j=0;j<views;j++){
            auto p=cloth+(k*views+j)*nv;
            auto r=counts+(k*views+j)*11;
            y.update(p);
            Hits pierce,fold;
            y.pairs(0,x,0,pierce);
            y.pairs(0,y,0,fold);
            for(auto h:pierce) r[part(h[0])]++;
            for(auto h:fold){
                int a=part(h[0]),b=part(h[1]);
                r[3+(a==0?b:(a==1?2+b:5))]++;
            }
            // Extra warning for a locally reversed layer even if edges never
            // intersect. Ignore ambiguous closest points on open boundaries.
            auto inside=[&](Surface& ref,int start,int end){
                ref.update(p);
                int n=0;
                for(int i=start;i<end;i++){
                    Closest q;
                    q.d=144.;
                    q.find(ref.b,0,p[i]);
                    if(q.d<=1 || q.d>=144) continue;
                    auto& t=ref.tri(q.index);
                    V w=bary(t,q.point);
                    if(min({w.x,w.y,w.z})<1.e-6) continue;
                    auto normal=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
                    if(normal.dot(p[i]-q.point)<0) n++;
                }
                return n;
            };
            if(inner.count) r[9]=inside(inner,0,outerV);
            if(beltV) r[10]=inside(first,outerV,outerV+beltV);
        }
    }
}
