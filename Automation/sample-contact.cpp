// Diagnostic only. Use the same nearest-triangle query as fitting.
#include "shirt-placement.cpp"

static bool crosses(const BodyTree& tree,int node,const Tri& face) {
    const auto& b=tree.nodes[node];
    if(!face.box.overlaps(b.box))return false;
    if(b.left>=0)return crosses(tree,b.left,face)||crosses(tree,b.right,face);
    for(int i=b.begin;i<b.end;i++)if(face.intersects(tree.triangle(tree.order[i]),false))return true;
    return false;
}

extern "C" void samples(int frames,int n,const float* x,int m,const int* body,int count,const int* cloth,unsigned char* flags){
    #pragma omp parallel for
    for(int t=0;t<frames;t++){
        auto point=[&](int i){const float* q=x+3*(t*n+i);return V{q[0],q[1],q[2]};};
        vector<Patch> patches((m+31)/32);
        BodyTree tree{patches,{},{}};
        for(int i=0;i<m;i++){
            Tri& f=patches[i/32].faces[i%32];
            for(int j=0;j<3;j++)f.box.add(f.p[j]=point(body[3*i+j]));
            tree.order.push_back(i);
        }
        tree.build(0,m);
        auto near=[&](V v){
            Plane p;
            p.distance2=.15*.15;
            p.find(tree,0,v);
            return p.distance2<.15*.15;
        };
        for(int i=0;i<count;i++){
            Tri f;
            for(int j=0;j<3;j++)f.box.add(f.p[j]=point(cloth[3*i+j]));
            auto& a=flags[t*count+i];
            a=crosses(tree,0,f);
            for(int j=0;j<3;j++){
                if(!(a&2)&&near(f.p[j]))a|=2;
                if(!(a&4)&&near((f.p[j]+f.p[(j+1)%3])*.5))a|=4;
            }
            if(near((f.p[0]+f.p[1]+f.p[2])*(1./3)))a|=8;
        }
    }
}
