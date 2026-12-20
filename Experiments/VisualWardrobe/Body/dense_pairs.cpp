// Return the exact dense triangle IDs under the project's existing predicate.
#include "contacts.cpp"

extern "C" void* create_surface(int nf, const int* indices) {
    return new Surface(nf, indices);
}
extern "C" void release_surface(Surface* mesh) {
    delete mesh;
}
extern "C" int find_pairs(Surface* mesh, const V* vertices, int capacity, int* out) {
    mesh->update(vertices);
    Hits hits;
    mesh->pairs(0, *mesh, 0, hits);
    if (int(hits.size()) <= capacity) {
        for (const auto& pair : hits) {
            *out++ = pair[0];
            *out++ = pair[1];
        }
    }
    return int(hits.size());
}
