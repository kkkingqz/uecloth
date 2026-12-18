// Extend the original area counters with a breakdown by pairs of dominant bones.
#include "../RepeatedMotion/contacts_by_area.cpp"

extern "C" void bone_pairs(int n, int nv, int nf, const int* f, const V* p, const V* y,
                           int bones, const int* bone, int* hist) {
    #pragma omp parallel num_threads(8)
    {
        Surface skin(nf, f);
        #pragma omp for schedule(static)
        for (int t = 0; t < n; ++t) {
            Hits reference, simulated;
            skin.update(p + t * nv);
            skin.pairs(0, skin, 0, reference);
            skin.update(y + t * nv);
            skin.pairs(0, skin, 0, simulated);
            std::set<Pair> known(reference.begin(), reference.end());
            for (auto pair : simulated) {
                if (known.count(pair)) continue;
                int a = bone[pair[0]], b = bone[pair[1]];
                hist[(t * bones + std::min(a, b)) * bones + std::max(a, b)]++;
            }
        }
    }
}
