// Locate only the pairs introduced by the solve. Use SF7's identical triangle tests.
#include "../TissueMotion/contact.cpp"

extern "C" int locations(int nf, const int* faces, const V* pose, const V* skin,
                         int capacity, int* result) {
    Surface s(nf, faces);
    Hits ref, current;
    s.update(pose);
    s.pairs(0, s, 0, ref);
    s.update(skin);
    s.pairs(0, s, 0, current);
    std::set<Pair> known(ref.begin(), ref.end());
    int count = 0;
    for (auto pair : current) {
        if (known.count(pair)) continue;
        if (count >= capacity) return -1;
        result[2*count] = pair[0];
        result[2*count + 1] = pair[1];
        ++count;
    }
    return count;
}
