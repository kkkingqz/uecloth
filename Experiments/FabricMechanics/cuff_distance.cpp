// Discrete unsigned triangle distance for the finite open support, in mm.
// The same cut predicate as the B03 audit, with independent feature distances.
#include "triangle-pairs.h"
#include <numeric>

static double squared(V a) { return a.dot(a); }

static double pointFace(V p,const Tri& t) {
    V n=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
    double best=1.e99;
    bool inside=true;
    for(int j=0;j<3;j++) {
        V a=p-t.p[j],e=t.p[(j+1)%3]-t.p[j];
        inside &= n.dot(e.cross(a))>=0.;
        double u=clamp(e.dot(a)/max(1.e-30,squared(e)),0.,1.);
        best=min(best,squared(a-V{e.x*u,e.y*u,e.z*u}));
    }
    if(inside && squared(n)>1.e-24) {
        double h=n.dot(p-t.p[0]);
        best=min(best,h*h/squared(n));
    }
    return best;
}

static double distance2(const Tri& a,const Tri& b,double best) {
    if(a.intersects(b,false)) return 0.;
    for(int i=0;i<3;i++) {
        best=min({best,pointFace(a.p[i],b),pointFace(b.p[i],a)});
        V u=a.p[(i+1)%3]-a.p[i];
        for(int j=0;j<3;j++) {
            V v=b.p[(j+1)%3]-b.p[j],d=b.p[j]-a.p[i],w=u.cross(v);
            double den=squared(w);
            if(den<=1.e-24) continue;
            double s=d.cross(v).dot(w),t=d.cross(u).dot(w);
            if(s>0 && s<den && t>0 && t<den) best=min(best,d.dot(w)*d.dot(w)/den);
        }
    }
    return best;
}

static double boxDist(const Box& a,const Box& b) {
    return squared({max({0.,a.lo.x-b.hi.x,b.lo.x-a.hi.x}),
                    max({0.,a.lo.y-b.hi.y,b.lo.y-a.hi.y}),
                    max({0.,a.lo.z-b.hi.z,b.lo.z-a.hi.z})});
}

static Tri face(const double* x,const int* ids) {
    Tri r{};
    for(int i=0;i<3;i++) {
        r.index[i]=ids[i];
        auto v=x+3*ids[i];
        r.p[i]={v[0],v[1],v[2]};
        r.box.add(r.p[i]);
    }
    return r;
}

struct Tree {
    struct Node { Box box; int begin,end,left=-1,right=-1; };
    vector<Tri> tris;
    vector<Node> nodes;

    int build(int lo,int hi) {
        Node n{{},lo,hi};
        for(int i=lo;i<hi;i++) {
            n.box.add(tris[i].box.lo);
            n.box.add(tris[i].box.hi);
        }
        if(hi-lo>6) {
            int mid=(lo+hi)/2;
            V d=n.box.hi-n.box.lo;
            auto key=[d](const Tri& a) {
                auto& b=a.box;
                if(d.z>max(d.x,d.y)) return b.lo.z+b.hi.z;
                return d.x>d.y ? b.lo.x+b.hi.x : b.lo.y+b.hi.y;
            };
            nth_element(tris.begin()+lo,tris.begin()+mid,tris.begin()+hi,
                        [&](const Tri& a,const Tri& b){return key(a)<key(b);});
            n.left=build(lo,mid);
            n.right=build(mid,hi);
        }
        nodes.push_back(n);
        return int(nodes.size())-1;
    }

    void visit(int i,const Tri& a,double& best) const {
        const auto& n=nodes[i];
        if(boxDist(n.box,a.box)>=best) return;
        if(n.left<0) {
            for(int j=n.begin;j<n.end;j++) if(boxDist(tris[j].box,a.box)<best)
                best=distance2(a,tris[j],best);
        } else {
            int l=n.left,r=n.right;
            if(boxDist(nodes[r].box,a.box)<boxDist(nodes[l].box,a.box)) swap(l,r);
            visit(l,a,best);
            visit(r,a,best);
        }
    }
};

extern "C" void check(int frames,int nodes,int count,int bcount,const double* x,const int* tri,
                      const double* body,const int* faces,double* result) {
    Tree b;
    for(int i=0;i<bcount;i++) b.tris.push_back(face(body,faces+3*i));
    int root=b.build(0,bcount);
    #pragma omp parallel for schedule(dynamic,8)
    for(int step=0;step<frames;step++) {
        vector<Tri> cloth;
        cloth.reserve(count);
        double best=1.e99;
        for(int i=0;i<count;i++) {
            cloth.push_back(face(x+3*nodes*step,tri+3*i));
            b.visit(root,cloth.back(),best);
        }
        sort(cloth.begin(),cloth.end(),[](const Tri& a,const Tri& b){return a.box.lo.x<b.box.lo.x;});
        int hits=0;
        for(int i=0;i<count;i++) for(int j=i+1;j<count && cloth[j].box.lo.x<=cloth[i].box.hi.x;j++)
            hits+=cloth[i].intersects(cloth[j],true);
        result[2*step]=sqrt(best);
        result[2*step+1]=hits;
    }
}
