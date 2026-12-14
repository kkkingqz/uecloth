// Minimum surface distance on a recorded patch. Units in the file are cm.
#include "triangle-pairs.h"
static double sq(V x){return x.dot(x);}
static V mul(V a,double k){return {k*a.x,k*a.y,k*a.z};}
static double pointEdge(V p,V a,V b){
    V u=b-a;
    return sq((p-a)-mul(u,clamp((p-a).dot(u)/max(1.e-20,sq(u)),0.,1.)));
}
static double pointFace(V p,const Tri& t){
    V a=t.p[0],b=t.p[1],c=t.p[2],n=(b-a).cross(c-a);
    if(sq(n)>1.e-20 && (b-a).cross(p-a).dot(n)>=0 &&
       (c-b).cross(p-b).dot(n)>=0 && (a-c).cross(p-c).dot(n)>=0){
        double h=n.dot(p-a);
        return h*h/sq(n);
    }
    return min({pointEdge(p,a,b),pointEdge(p,b,c),pointEdge(p,c,a)});
}
static double distance2(const Tri& a,const Tri& b){
    double best=1.e20;
    for(int i=0;i<3;i++){
        best=min({best,pointFace(a.p[i],b),pointFace(b.p[i],a)});
        V u=a.p[(i+1)%3]-a.p[i];
        for(int j=0;j<3;j++){
            V v=b.p[(j+1)%3]-b.p[j],w=b.p[j]-a.p[i],n=u.cross(v);
            double den=sq(n),s=w.cross(v).dot(n),t=w.cross(u).dot(n);
            if(den>1.e-20 && s>=0 && s<=den && t>=0 && t<=den)
                best=min(best,w.dot(n)*w.dot(n)/den);
        }
    }
    return best;
}
static double boxDistance(const Box& a,const Box& b){
    return sq({max({a.lo.x-b.hi.x,b.lo.x-a.hi.x,0.}),
               max({a.lo.y-b.hi.y,b.lo.y-a.hi.y,0.}),
               max({a.lo.z-b.hi.z,b.lo.z-a.hi.z,0.})});
}
int main(int argc,char** argv){
    if(argc!=2) return 1;
    FILE* f=fopen(argv[1],"rb");
    int n,m,k,count;
    if(!f||!fread(&n,4,1,f)||!fread(&m,4,1,f)||!fread(&k,4,1,f)||!fread(&count,4,1,f)
       ||n<1||n>20000||m<1||k<1||m>30000||k>3000||count<1||count>721) return 1;
    vector<int> ids(3*(m+k));
    vector<float> data(3*n*count);
    if(fread(ids.data(),4,ids.size(),f)!=ids.size()||fread(data.data(),4,data.size(),f)!=data.size()||fgetc(f)!=EOF) return 1;
    fclose(f);
    for(int i:ids) if(i<0||i>=n) return 1;
    vector<array<double,3>> result(count);
    #pragma omp parallel for
    for(int frame=0;frame<count;frame++){
        vector<Tri> tris(m+k);
        for(int i=0;i<m+k;i++) for(int j=0;j<3;j++){
            int id=ids[3*i+j];
            auto p=data.data()+3*(frame*n+id);
            auto& t=tris[i];
            t.index[j]=id;
            t.p[j]={p[0],p[1],p[2]};
            t.box.add(t.p[j]);
        }
        double best=1.e20;
        int hits=0;
        for(int j=m;j<m+k;j++) for(int i=0;i<m;i++){
            const auto& a=tris[i];const auto& b=tris[j];
            if(boxDistance(a.box,b.box)>best) continue;
            if(a.intersects(b,false)){hits++;best=0;}
            else if(best>0) best=min(best,distance2(a,b));
        }
        result[frame]={double(frame),10*sqrt(best),double(hits)};
    }
    for(auto r:result) printf("%.0f,%.7f,%.0f\n",r[0],r[1],r[2]);
}
