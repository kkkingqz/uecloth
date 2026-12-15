// Offline visual experiment only. One more sample pass on the solved surface,
// clamped relative to each original simulated vertex. No changes to solver data.
#include "shirt-placement.cpp"
extern "C" void display(int frames,int n,int m,const int* body,int links,const int* edges,int count,const int* cloth,
                       const float* raw,float* out,double gap,double cap) {
    #pragma omp parallel for
    for(int t=0;t<frames;t++){
        vector<V> x(n);
        const float* p=raw+3*n*t;
        for(int i=0;i<n;i++)x[i]={p[i*3],p[i*3+1],p[i*3+2]};
        vector<Patch> patches((m+31)/32);
        BodyTree tree{patches,{},{}};
        for(int i=0;i<m;i++){
            Tri& f=patches[i/32].faces[i%32];
            for(int j=0;j<3;j++)f.box.add(f.p[j]=x[body[3*i+j]]);
            tree.order.push_back(i);
        }
        tree.build(0,m);
        auto sample=[&](int i,int j,int k){
            V pos=k<0?(x[i]+x[j])*.5:(x[i]+x[j]+x[k])*(1./3);
            Plane q;
            q.distance2=gap*gap;
            q.find(tree,0,pos);
            if(q.distance2>=gap*gap)return;
            V d=q.point+q.normal*gap-pos;
            x[i]=x[i]+d; x[j]=x[j]+d;
            if(k>=0)x[k]=x[k]+d;
        };
        for(int j=0;j<links;j++)sample(edges[j*2],edges[j*2+1],-1);
        for(int j=0;j<count;j++)sample(cloth[3*j],cloth[3*j+1],cloth[3*j+2]);
        for(int i=0;i<n;i++){
            V a{p[i*3],p[i*3+1],p[i*3+2]},d=x[i]-a;
            V v=a+d*(cap/max(cap,sqrt(norm2(d))));
            float* dest=out+3*(n*t+i);
            dest[0]=v.x;dest[1]=v.y;dest[2]=v.z;
        }
    }
}
