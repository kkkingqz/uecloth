// Reuse the unchanged offline 8.3 BVH and triangle predicate.
#include "contacts.cpp"

static V normalOf(const Tri& t) {
    return (t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
}
static double volume(const Surface& s,int count) {
    double result=0;
    for(int i=0;i<count;++i) {
        const auto& t=s.p[i/32].faces[i%32];
        result+=t.p[0].dot(t.p[1].cross(t.p[2]));
    }
    return result/6;
}

extern "C" void geometry(int n,int f,int a,int count,int modes,const int* tri,const int* active,
    const float* posed,const float* const* offsets,double* out) {
    Surface base(f,tri),current(f,tri);
    vector<V> x(n),v(n);
    vector<float> mask(n);
    for(int j=0;j<a;++j) mask[active[j]]=1;
    set<Pair> initial,reference;
    double initialVolume=0,poseVolume=0;
    vector<int> relevant;
    for(int i=0;i<f;++i) if(mask[tri[3*i]] || mask[tri[3*i+1]] || mask[tri[3*i+2]]) relevant.push_back(i);
    constexpr int width=8;
    for(int frame=0;frame<count;++frame) {
        const float* p=posed+frame*n*3;
        double* row=out+frame*modes*width;
        bool same=frame && !memcmp(p,p-3*n,3*n*sizeof(float));
        if(same) memcpy(row,row-modes*width,width*sizeof(double));
        else {
            for(int i=0;i<n;++i)x[i]={p[i*3],p[i*3+1],p[i*3+2]};
            base.update(x.data());
            Hits before;
            base.pairs(0,base,0,before);
            reference=set<Pair>(before.begin(),before.end());
            poseVolume=volume(base,f);
            if(!frame) { initial=reference; initialVolume=poseVolume; }
            row[0]=reference.size();
            for(auto h:reference)row[1]+=!initial.count(h);
            row[2]=initial.size()+row[1]-row[0];
            row[3]=poseVolume-initialVolume;
        }
        for(int m=1;m<modes;++m) {
            double* r=row+m*width;
            const float* u=offsets[m-1]+3*a*frame;
            if(same && !memcmp(u,u-3*a,3*a*sizeof(float))) {
                memcpy(r,r-modes*width,width*sizeof(double));
                continue;
            }
            v=x;
            bool changed=false;
            for(int i=0;i<a;++i) {
                int j=active[i];
                v[j]={p[3*j]+u[3*i],p[3*j+1]+u[3*i+1],p[3*j+2]+u[3*i+2]};
                changed|=v[j].x!=x[j].x || v[j].y!=x[j].y || v[j].z!=x[j].z;
            }
            r[0]=reference.size();
            if(!changed)continue;
            current.update(v.data(),mask.data());
            Hits after;
            current.pairs(0,current,0,after);
            set<Pair> actual(after.begin(),after.end());
            auto affected=[&](int k) {return mask[tri[3*k]] || mask[tri[3*k+1]] || mask[tri[3*k+2]];};
            for(auto h:actual)if(!reference.count(h)) {
                if(!r[1]) {r[6]=h[0];r[7]=h[1];}
                ++r[1];
            }
            for(auto h:reference) if((affected(h[0])||affected(h[1])) && !actual.count(h))++r[2];
            r[0]+=r[1]-r[2];
            r[3]=volume(current,f)-poseVolume;
            for(int k:relevant) {
                Tri& t=current.tri(k);
                Tri& b=base.tri(k);
                r[4]+=normalOf(t).dot(normalOf(b))<0;
                for(int j=0;j<3;++j){
                    V e=t.p[j]-t.p[(j+1)%3],e0=b.p[j]-b.p[(j+1)%3];
                    if(e0.dot(e0)>1.e-14) r[5]=max(r[5],abs(sqrt(e.dot(e)/e0.dot(e0))-1));
                }
            }
        }
    }
}
