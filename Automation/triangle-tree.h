#pragma once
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
