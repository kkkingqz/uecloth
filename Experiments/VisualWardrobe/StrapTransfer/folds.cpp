// Locate the two ends of every W21 self-intersection in pattern space.
#include <audit.cpp>
extern "C" void locate_folds(int nf,const int* faces,const V* x,int* counts) {
    Surface cloth(nf,faces);
    cloth.update(x);
    Hits h;
    cloth.pairs(0,cloth,0,h);
    for(auto pair:h) {
        ++counts[pair[0]];
        ++counts[pair[1]];
    }
}
