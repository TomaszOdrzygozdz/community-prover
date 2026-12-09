**Kind:** counterexample
**Claim or finding:** Two vertex-disjoint triangles form a graph with at least one edge and no vertex of odd degree that has no Euler trail, so EULER-NC@v1 is false.
**Assumptions:** G is finite, simple and undirected; G has at least one edge; at most two vertices of G have odd degree
**Evidence:** the argument below (self-contained)
**Remaining gaps:** none known

Let G have vertices a, b, c, d, e, f and the six edges ab, bc, ca, de, ef, fd: two triangles with no vertex in common.

1. **The hypotheses of EULER-NC@v1 hold.** G is finite, simple and undirected, it has six edges, and every vertex has degree 2, so no vertex has odd degree.
2. **No trail uses every edge.** Consecutive edges of a trail share a vertex, so by induction along the trail all of its edges lie in one connected component of G. The edges ab and de lie in different components ({a, b, c} and {d, e, f}), so no trail contains both.

Hence G has no Euler trail, and the variant without connectedness is false. The original EULER@v1 is not affected: G is not connected.
