**Kind:** failed-approach
**Claim or finding:** Hierholzer's argument proves the variant only when every edge is reachable from the starting vertex; without connectedness the step that splices in a new closed trail can find no vertex to start from.
**Assumptions:** G is finite, simple and undirected; G has at least one edge; at most two vertices of G have odd degree
**Evidence:** Hierholzer 1873, doi:10.1007/BF01442866
**Remaining gaps:** none for this approach; it cannot succeed without an extra hypothesis, consistent with a counterexample

Hierholzer's proof builds a trail from a start vertex and repeatedly splices in a closed trail that starts at a vertex already on the current trail and uses unused edges. The splice step needs such a vertex to exist whenever unused edges remain, which is exactly where connectedness is used. If the unused edges form a separate component, no splice is possible, so this approach stops.
