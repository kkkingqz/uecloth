// Existing SF7 triangle predicate. Classify by dominant aggregate bone per face.
#include <contacts.cpp>
#include <omp.h>

extern "C" void inspect(int frames, int nv, int nf, const int* f, const V* pose,
                        int nc, int nt, const int* cf, const V* inner, const V* deformed,
                        const int* group, int* totals) {
    #pragma omp parallel num_threads(6)
    {
        Surface skin(nf, f), core(nt, cf);
        #pragma omp for schedule(static)
        for (int i=0; i<frames; ++i) {
            int* out = totals + i*9;
            Hits ref, srcCore, current, dstCore;
            skin.update(pose + i*nv);
            core.update(inner + i*nc);
            skin.pairs(0, skin, 0, ref);
            skin.pairs(0, core, 0, srcCore);
            skin.update(deformed + i*nv);
            skin.pairs(0, skin, 0, current);
            skin.pairs(0, core, 0, dstCore);
            std::set<Pair> known(ref.begin(), ref.end());
            auto hip = [&](Pair p) {
                return (group[p[0]] == 1 && group[p[1]] == 2) ||
                       (group[p[1]] == 1 && group[p[0]] == 2);
            };
            out[0] = ref.size();
            out[1] = current.size();
            out[2] = srcCore.size();
            out[3] = dstCore.size();
            for (auto p: ref) out[4] += hip(p);
            for (auto p: current) {
                out[5] += hip(p);
                if (!known.count(p)) {
                    ++out[6];
                    out[7] += hip(p);
                    out[8] += (group[p[0]] == 3 || group[p[1]] == 3);
                }
            }
        }
    }
}
