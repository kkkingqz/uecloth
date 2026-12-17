#include "../BodyRig/clearance.cpp"
// Diagnostic triangle tests only. Lengths in mm.
#include <omp.h>

static double bound(const Node& n, V p) {
    V q{clamp(p.x,n.box.lo.x,n.box.hi.x),clamp(p.y,n.box.lo.y,n.box.hi.y),clamp(p.z,n.box.lo.z,n.box.hi.z)};
    return norm2(p-q);
}
struct Closest {
    double d=1e15;
    int index=-1;
    V point;
    void find(const BodyTree& tree, int id, V p) {
        auto& n=tree.nodes[id];
        if(n.left<0) {
            for(int i=n.begin;i<n.end;i++) {
                int k=tree.order[i];
                auto& t=tree.triangle(k);
                V q=closest(p,t);
                double dd=norm2(q-p);
                if(dd<d) { d=dd; index=k; point=q; }
            }
            return;
        }
        int a=n.left,b=n.right;
        double u=bound(tree.nodes[a],p),v=bound(tree.nodes[b],p);
        if(v<u) {swap(u,v);swap(a,b);}
        if(u<d)find(tree,a,p);
        if(v<d)find(tree,b,p);
    }
};
static V bary(const Tri& t,V point) {
    V a=t.p[1]-t.p[0], b=t.p[2]-t.p[0], p=point-t.p[0];
    double x=a.dot(a),y=a.dot(b),z=b.dot(b),s=p.dot(a),r=p.dot(b);
    double q=max(1.e-18,x*z-y*y),u=(s*z-r*y)/q,v=(r*x-s*y)/q;
    return {1-u-v,u,v};
}
extern "C" void nearest(int nf,const int* tri,const V* v,int n,const V* query,double* dist,int* index,V* weights){
    Surface surface(nf,tri);
    surface.update(v);
    #pragma omp parallel for num_threads(6)
    for(int i=0;i<n;i++) {
        Closest q;
        q.find(surface.b,0,query[i]);
        auto& t=surface.tri(q.index);
        V normal=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
        dist[i]=sqrt(q.d)*(normal.dot(query[i]-q.point)<0?1:-1);
        weights[i]=bary(t,q.point);
        index[i]=q.index;
    }
}

struct Animated {
    int n;
    const double* influence;
    const V* rest;
    vector<V> v;
    Surface surf;
    Animated(int n_,int f,const int* tri,const V* p,const double* w):n(n_),influence(w),rest(p),v(n_),surf(f,tri) {}
    void pose(const double* m) {
        auto w=influence;
        for(int i=0;i<n;i++) {
            V p=rest[i],y{};
            for(int k=0;k<9;k++,w+=2) if(w[1]>0){
                auto mat=m+12*int(w[0]);
                auto coord=[&](int j){return mat[j]*p.x+mat[j+1]*p.y+mat[j+2]*p.z+10*mat[j+3];};
                y=y+V{coord(0),coord(4),coord(8)}*w[1];
            }
            v[i]=y;
        }
        surf.update(v.data());
    }
    int pairs(Animated& other){
        Hits values;
        surf.pairs(0,other.surf,0,values);
        return values.size();
    }
};
extern "C" void series(int count,int bones,const double* poses,
    int nv,int nf,const int* f,const V* p,const double* w,
    int cv,int cf,const int* c,const V* q,const double* u,
    int mv,int mf,const int* h,const V* r,const double* z,int* results) {
    #pragma omp parallel num_threads(8)
    {
        Animated skin(nv,nf,f,p,w),core(cv,cf,c,q,u),minimum(mv,mf,h,r,z);
        #pragma omp for schedule(static)
        for(int i=0;i<count;i++) {
            const double* mat=poses+12*bones*i;
            skin.pose(mat);
            core.pose(mat);
            minimum.pose(mat);
            auto row=results+5*i;
            row[0]=core.pairs(core);
            row[1]=core.pairs(skin);
            row[2]=core.pairs(minimum);
            row[3]=minimum.pairs(skin);
            row[4]=minimum.pairs(minimum);
        }
    }
}
extern "C" void locate(int nf,const int* f,const V* p,int ng,const int* g,const V* q,int* count){
    Surface a(nf,f),b(ng,g);
    a.update(p);
    b.update(q);
    Hits h;
    if(g==f)a.pairs(0,a,0,h);
    else a.pairs(0,b,0,h);
    for(auto pair:h) ++count[pair[0]];
}
// Average P0 bone weights over a compact neighbourhood of the surface.
extern "C" void transfer(int n,const V* p,const double* inf,int m,const V* q,const double* width,double* dest,int bones) {
    #pragma omp parallel for num_threads(6)
    for(int i=0;i<m;i++) {
        double limit=width[i]*width[i];
        auto out=dest+i*bones;
        for(int j=0;j<n;j++){
            double r=norm2(p[j]-q[i]);
            if(r>=limit)continue;
            double a=1-r/limit;
            a*=a;
            auto w=inf+18*j;
            for(int k=0;k<9;++k)out[int(w[k*2])]+=a*w[k*2+1];
        }
    }
}
