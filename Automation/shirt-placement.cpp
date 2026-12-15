// Geometric fitting only. Move the guide onto the outside of the undeformed
// body subject to the cut's edge and material-direction limits. No time integration or skin forces.
#include "triangle-tree.h"

static V operator+(V a,V b) { return {a.x+b.x,a.y+b.y,a.z+b.z}; }
static V operator*(V a,double s) { return {a.x*s,a.y*s,a.z*s}; }
static double norm2(V a) { return a.dot(a); }

static V closest(V p,const Tri& t) {
    V a=t.p[0],b=t.p[1],c=t.p[2],u=b-a,v=c-a;
    double x=u.dot(p-a),y=v.dot(p-a);
    if(x<=0 && y<=0) return a;
    double m=u.dot(p-b),n=v.dot(p-b);
    if(m>=0 && n<=m) return b;
    double z=x*n-m*y;
    if(z<=0 && x>=0 && m<=0) return a+u*(x/(x-m));
    double r=u.dot(p-c),s=v.dot(p-c);
    if(s>=0 && r<=s) return c;
    double h=r*y-x*s;
    if(h<=0 && y>=0 && s<=0) return a+v*(y/(y-s));
    double k=m*s-r*n;
    if(k<=0 && n>=m && r>=s) return b+(c-b)*((n-m)/((n-m)+(r-s)));
    return a+(u*h+v*z)*(1/(h+z+k));
}

struct Plane {
    V normal{},point{};
    double distance2=1.44;
    void find(const BodyTree& tree,int id,V p) {
        const Node& b=tree.nodes[id];
        V q{clamp(p.x,b.box.lo.x,b.box.hi.x),clamp(p.y,b.box.lo.y,b.box.hi.y),
            clamp(p.z,b.box.lo.z,b.box.hi.z)};
        if(norm2(p-q)>=distance2) return;
        if(b.left>=0) {
            find(tree,b.left,p);
            find(tree,b.right,p);
            return;
        }
        for(int i=b.begin;i<b.end;i++) {
            const Tri& t=tree.triangle(tree.order[i]);
            V a=closest(p,t),d=p-a;
            double len=norm2(d);
            if(len>=distance2) continue;
            V n=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
            if(norm2(n)<1e-18) continue;
            normal=len>1e-16 ? d*((n.dot(d)<0?-1.:1.)/sqrt(len)) : n*(1/sqrt(norm2(n)));
            point=a;
            distance2=len;
        }
    }
};

extern "C" double place_directional(int m,const V* triangles,int n,V* x,int count,
                         const int* edges,const double* limit,double gap,int passes,
                         int supports,const int* ids,const V* targets,
                         int faces,const int* tri,const double* gradients) {
    vector<Patch> patches((m+31)/32);
    BodyTree tree{patches,{},{}};
    for(int i=0;i<m;i++) {
        auto& t=patches[i/32].faces[i%32];
        for(int j=0;j<3;j++) t.box.add(t.p[j]=triangles[3*i+j]);
        tree.order.push_back(i);
    }
    tree.build(0,m);
    vector<Plane> planes(n);
    vector<V> previous(n),sum(n);
    vector<int> degree(n);
    for(int k=0;k<count*2;k++) degree[edges[k]]++;
    for(int pass=0;pass<passes;pass++) {
        if(pass%6==0 || pass==passes-1) {
            for(int i=0;i<n;i++) {
                planes[i]={};
                planes[i].find(tree,0,x[i]);
            }
        }
        copy(x,x+n,previous.begin());
        // Smooth the interior of the guide during initial placement only.
        if(pass<300 && pass%2==0) {
            fill(sum.begin(),sum.end(),V{});
            for(int k=0;k<count;k++) {
                int a=edges[2*k],b=edges[2*k+1];
                sum[a]=sum[a]+x[b];
                sum[b]=sum[b]+x[a];
            }
            for(int k=0;k<n;k++) if(degree[k]>=4)
                x[k]=x[k]+(sum[k]*(1./degree[k])-x[k])*.08;
        }
        // Temporary seam supports. Release even before the final feasibility
        // pass. No support, stiffness or anchor indices enter the solver.
        if(pass<passes*2/3) for(int j=0;j<supports;j++) {
            int k=ids[j];
            x[k]=x[k]+(targets[j]-x[k])*.22;
        }
        // Alternate directions to avoid a systematic drift along the sewing order.
        for(int j=0;j<count;j++) {
            int k=pass%2 ? count-1-j : j;
            V& a=x[edges[2*k]];
            V& b=x[edges[2*k+1]];
            V d=b-a;
            double l=norm2(d),cap=limit[k]*(pass<passes*2/3?.976:.998);
            if(l<=cap*cap) continue;
            V change=d*(.54*(1-cap/sqrt(l)));
            a=a+change;
            b=b-change;
        }
        // Each row maps three positions to a unit material vector divided
        // by its admissible stretch. Project all three nodes together.
        for(int j=0;j<2*faces;j++) {
            const int k=pass%2 ? 2*faces-1-j : j;
            const int* t=tri+3*(k/2);
            const double* w=gradients+3*k;
            V d=(x[t[1]]-x[t[0]])*w[1]+(x[t[2]]-x[t[0]])*w[2];
            const double size=norm2(d),cap=pass<passes*2/3?.976:.998;
            if(size<=cap*cap) continue;
            V correction=d*((cap/sqrt(size)-1)/(w[0]*w[0]+w[1]*w[1]+w[2]*w[2]));
            for(int h=0;h<3;h++) x[t[h]]=x[t[h]]+correction*w[h];
        }
        for(int i=0;i<n;i++) {
            V dx=x[i]-previous[i];
            if(norm2(dx)>.01) x[i]=previous[i]+dx*(.1/sqrt(norm2(dx)));
            auto& plane=planes[i];
            double push=gap-plane.normal.dot(x[i]-plane.point);
            if(push>0) x[i]=x[i]+plane.normal*push;
        }
    }
    double peak=0;
    for(int k=0;k<count;k++)
        peak=max(peak,sqrt(norm2(x[edges[2*k]]-x[edges[2*k+1]]))/limit[k]);
    return peak;
}
