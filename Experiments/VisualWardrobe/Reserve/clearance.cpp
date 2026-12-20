// Offline audit. Same triangle predicate and nearest-point kernel as SF7.
#include "audit.cpp"
struct Meshes {
    Surface skin, shell, core;
    Meshes(int ns,const int* s,int nr,const int* r,int nc,const int* c):
        skin(ns,s),shell(nr,r),core(nc,c){}
};
extern "C" Meshes* setup(int ns,const int* s,int nr,const int* r,int nc,const int* c) {
    return new Meshes(ns,s,nr,r,nc,c);
}
extern "C" void destroy(Meshes* m) { delete m; }

// Signed winding by oriented ray crossings. Retry near-edge hits in another direction.
static int trace(const BodyTree& tree,int id,V p,V d,bool& edge) {
    const Node& n=tree.nodes[id];
    double lo=0,hi=1e8;
    auto slab=[&](double a,double b,double k) {
        a/=k; b/=k;
        lo=max(lo,min(a,b)); hi=min(hi,max(a,b));
    };
    V a=n.box.lo-p,b=n.box.hi-p;
    slab(a.x,b.x,d.x); slab(a.y,b.y,d.y); slab(a.z,b.z,d.z);
    if(lo>hi) return 0;
    if(n.left>=0) return trace(tree,n.left,p,d,edge)+trace(tree,n.right,p,d,edge);
    int count=0;
    for(int j=n.begin;j<n.end;j++) {
        const Tri& t=tree.triangle(tree.order[j]);
        V e=t.p[1]-t.p[0],f=t.p[2]-t.p[0],h=d.cross(f);
        double det=e.dot(h);
        if(abs(det)<1e-12) continue;
        V s=p-t.p[0],q=s.cross(e);
        double u=s.dot(h)/det,v=d.dot(q)/det,w=1-u-v;
        if(min({u,v,w}) < -1e-10 || f.dot(q)/det<=0) continue;
        if(min({u,v,w})<1e-10) edge=true;
        count+=det<0?1:-1;
    }
    return count;
}
static int inside(const BodyTree& tree,V p) {
    for(V dir: {V{.314159,.21827,1},V{1,-.87231,.30981},V{-.408,1,.71541}}) {
        bool edge=false;
        int k=trace(tree,0,p,dir,edge);
        if(!edge) return k;
    }
    return -999;
}
static int crosses(Surface& a,Surface& b) {
    Hits h;
    a.pairs(0,b,0,h);
    return int(h.size());
}
extern "C" void measure(Meshes* m,const V* skin,int nr,const V* reserve,int nc,const V* core,
    const int* zones,double* gap,int* count,double* quality) {
    auto& s=m->skin; auto& r=m->shell; auto& c=m->core;
    s.update(skin); r.update(reserve); c.update(core);
    count[0]=crosses(r,r);
    count[1]=crosses(r,s);
    count[2]=crosses(c,r);
    count[3]=crosses(c,c);
    Hits h;
    s.pairs(0,s,0,h);
    count[4]=int(h.size());
    for(auto pair:h) {
        int bits=0;
        for(int face:pair) for(int i:s.tri(face).index) bits|=zones[i];
        if(bits&1) ++count[5];
        if(bits&2) ++count[6];
    }
    // On a connected non-intersecting shell the winding is constant. If the
    // surfaces cross, or a normal disagrees, classify the affected points too.
    auto margin=[&](Surface& target,int n,const V* points,int cross,int offset,double* out){
        int seed=inside(target.b,points[0]);
        for(int i=0;i<n;i++) {
            Closest near;
            near.find(target.b,0,points[i]);
            auto& t=target.tri(near.index);
            V normal=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
            int k=(cross || normal.dot(points[i]-near.point)>0) ? inside(target.b,points[i]):seed;
            if(k!=1) ++count[offset];
            if(k==-999) ++count[9];
            out[i]=sqrt(near.d)*(k>=1?1:-1);
        }
    };
    margin(s,nr,reserve,count[1],7,gap);
    margin(r,nc,core,count[2],8,gap+nr);
    double area=1e15,volume=0;
    for(int i=0;i<r.count;i++){
        auto p=r.tri(i).p;
        V normal=(p[1]-p[0]).cross(p[2]-p[0]);
        area=min(area,sqrt(norm2(normal))*.5);
        volume+=p[0].dot(normal)/6e6;
    }
    quality[0]=area; quality[1]=volume;
}
