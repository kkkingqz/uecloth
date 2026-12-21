// Reuse the V09 intersection test. Return counts indexed by the touched body face.
#include <audit.cpp>
extern "C" void touched(int nf,const int* skin,const V* x,int nt,const int* cloth,const V* y,int* counts) {
    Surface body(nf,skin),layer(nt,cloth);
    body.update(x);
    layer.update(y);
    Hits h;
    layer.pairs(0,body,0,h);
    for (const auto& pair:h) ++counts[pair[1]];
}
