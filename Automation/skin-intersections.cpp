#include "triangle-pairs.h"

// For the optional self-intersection pass, split the moving body's triangles
// by their longest bounding-box axis. Each pair is visited at most once.
struct Node {
    Box box;
    int begin,end,left=-1,right=-1;
};
struct BodyTree {
    const vector<Patch>& patches;
    vector<int> order;
    vector<Node> nodes;
    const Tri& triangle(int i) const { return patches[i/32].faces[i%32]; }
    int build(int begin,int end) {
        int id=nodes.size();
        nodes.push_back({{},begin,end});
        auto& here=nodes[id];
        for(int k=begin;k<end;k++){
            const auto& b=triangle(order[k]).box;
            here.box.add(b.lo); here.box.add(b.hi);
        }
        if(end-begin<=8) return id;
        V d=here.box.hi-here.box.lo;
        auto coord=[d](const V& p){return d.z>max(d.x,d.y)?p.z:d.x>d.y?p.x:p.y;};
        auto key=[&](int k){
            const auto& b=triangle(k).box;
            return coord(b.lo)+coord(b.hi);
        };
        int mid=(begin+end)/2;
        nth_element(order.begin()+begin,order.begin()+mid,order.begin()+end,
                    [&](int i,int j){return key(i)<key(j);});
        int left=build(begin,mid),right=build(mid,end);
        nodes[id].left=left; nodes[id].right=right;
        return id;
    }
    void visit(int i,int j,vector<array<int,2>>& hits) const {
        const auto &a=nodes[i],&b=nodes[j];
        if(!a.box.overlaps(b.box)) return;
        if(i==j && a.left>=0){
            visit(a.left,a.left,hits);
            visit(a.left,a.right,hits);
            visit(a.right,a.right,hits);
        } else if(a.left>=0 && a.end-a.begin>=b.end-b.begin) {
            visit(a.left,j,hits); visit(a.right,j,hits);
        } else if(b.left>=0) {
            visit(i,b.left,hits); visit(i,b.right,hits);
        } else {
            for(int u=a.begin;u<a.end;u++) for(int v=i==j?u+1:b.begin;v<b.end;v++){
                int x=order[u],y=order[v];
                if(triangle(x).intersects(triangle(y),true))
                    hits.push_back({min(x,y),max(x,y)});
            }
        }
    }
};

// Input: the original body connectivity, then one 60 Hz whole-skin trace.
int main(int argc,char** argv) {
    const bool self=argc==3 && strcmp(argv[2],"--skin")==0;
    if(argc!=2 && !self) return 1;
    FILE* file=fopen("whole.bin","rb");
    int n,m;
    if(!file || fread(&n,4,1,file)!=1 || fread(&m,4,1,file)!=1 || n!=13348 || m!=26692 || fseek(file,16*n,SEEK_CUR)) return 1;
    vector<int> ids(m*3);
    if(fread(ids.data(),4,ids.size(),file)!=ids.size()) return 1;
    for(int i:ids) if(i<0 || i>=n) return 1;
    fclose(file);
    file=fopen(argv[1],"rb");
    constexpr int frames=721;
    if(!file || fseek(file,0,SEEK_END)) return 1;
    int rows=ftell(file)==12LL*frames*(n+480+41*32)?41:5;
    rewind(file);
    int stride=3*(n+480+rows*32);
    vector<float> trace(frames*stride);
    if(!file || fread(trace.data(),4,trace.size(),file)!=trace.size() || fgetc(file)!=EOF) return 1;
    fclose(file);
    vector<array<int,7>> result(frames);
    vector<vector<array<int,2>>> hits(frames);
    #pragma omp parallel for
    for(int frame=0;frame<frames;frame++) {
        const auto data=trace.data()+frame*stride;
        vector<Patch> skin((m+31)/32);
        for(int i=0;i<m;i++) {
            auto& patch=skin[i/32];
            auto& tri=patch.faces[patch.size++];
            for(int k=0;k<3;k++){
                int id=ids[3*i+k];
                auto p=data+3*id;
                V v{p[0],p[1],p[2]};
                tri.p[k]=v; tri.index[k]=id;
                tri.box.add(v); patch.box.add(v);
            }
        }
        if(self) {
            BodyTree tree{skin,{},{}};
            for(int i=0;i<m;i++) tree.order.push_back(i);
            tree.build(0,m);
            tree.visit(0,0,hits[frame]);
            sort(hits[frame].begin(),hits[frame].end());
            continue;
        }
        auto waist=surface(data+3*n,0,5,64);
        auto arm=surface(data+3*(n+320),0,rows,32);
        auto leg=surface(data+3*(n+320+rows*32),0,5,32);
        result[frame]={pairs(skin,waist),pairs(skin,arm),pairs(skin,leg),
            pairs(waist,waist),pairs(arm,arm),pairs(leg,leg),
            pairs(waist,arm)+pairs(waist,leg)+pairs(arm,leg)};
    }
    if(self) {
        for(int f=0;f<frames;f++)
            for(auto& h:hits[f]) printf("%d,%d,%d\n",f,h[0],h[1]);
        return 0;
    }
    for(auto& row:result) {
        for(int i=0;i<7;i++) printf("%d%c",row[i],i==6?'\n':',');
    }
}
