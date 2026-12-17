// Same predicates as P1. Keep the trees between samples of one animation.
#include "contacts.cpp"
struct TeeCheck
{
    Surface cloth, skin, reference;
    TeeCheck(int cf,const int* c,int sf,const int* s):cloth(cf,c),skin(sf,s),reference(sf,s){}
    void check(const V* x,const V* actual,const V* target,int* counts)
    {
        cloth.update(x);
        skin.update(actual);
        reference.update(target);
        Hits body,fold,desired;
        cloth.pairs(0,skin,0,body);
        cloth.pairs(0,cloth,0,fold);
        cloth.pairs(0,reference,0,desired);
        counts[0]=body.size();
        counts[1]=fold.size();
        counts[2]=desired.size();
    }
};
extern "C" void* init_check(int cf,const int* c,int sf,const int* s)
{
    return new TeeCheck(cf,c,sf,s);
}
extern "C" void check_frame(TeeCheck* p,const V* x,const V* actual,const V* target,int* counts)
{
    p->check(x,actual,target,counts);
}
extern "C" void end_check(TeeCheck* p){delete p;}
