// Unsigned distances from each dynamic garment vertex to its closest skin triangle.
#include "shirt-placement.cpp"
extern "C" void gaps(int frames,const float* raw,float* dst) {
    #pragma omp parallel for
    for(int t=0;t<frames;t++) {
        auto p=raw+t*3600;
        auto body=surface(p,0,29,24);
        // The surface helper uses 12 triangles per patch for 24 columns,
        // whereas BodyTree addresses contiguous groups of 32.
        vector<Patch> compact(42);
        BodyTree tree{compact,{},{}};
        int k=0;
        for(auto& part:body)for(int j=0;j<part.size;j++) {
            compact[k/32].faces[k%32]=part.faces[j];
            tree.order.push_back(k++);
        }
        tree.build(0,k);
        for(int i=0;i<480;i++){
            auto v=p+3*(720+i);
            Plane plane;
            plane.distance2=1e6;
            plane.find(tree,0,{v[0],v[1],v[2]});
            dst[480*t+i]=10*sqrt(plane.distance2);
        }
    }
}
