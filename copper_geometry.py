"""Read horizontal CAD boundary loops and measure usable planar copper in mm."""
import math

from crossed_y import edges, inside, point_segment, cross, clearance


def read_loops(editor, name, z, tolerance=0.002):
    """Join AEDT edges at their endpoints and tessellate curved edges to tolerance."""
    def point(edge, t):
        return tuple(map(float, editor.GetEdgePositionAtNormalizedParameter(edge, t)))

    def refine(edge, lo, a, hi, b, depth):
        checks = [(lo+(hi-lo)*f, point(edge, lo+(hi-lo)*f)) for f in (.25,.5,.75)]
        if any(abs(p[2]-z)>1e-7 for _,p in checks):
            raise ValueError("Curved edge leaves the resolved layer: "+name)
        if a != b and max(point_segment(p,a,b) for _,p in checks) <= tolerance:
            return [a[:2], b[:2]]
        if depth >= 12:
            raise ValueError("Cannot resolve curved edge to requested tolerance: "+name)
        mid, m = checks[1]
        return refine(edge,lo,a,mid,m,depth+1)[:-1]+refine(edge,mid,m,hi,b,depth+1)

    def coincident(a,b):
        return math.hypot(a[0]-b[0],a[1]-b[1]) <= 1e-7

    chains = []
    for edge in map(int,editor.GetEdgeIDsFromObject(name)):
        a,b = point(edge,0.),point(edge,1.)
        if max(abs(a[2]-z),abs(b[2]-z)) > 1e-7:
            continue
        chains.append(refine(edge,0.,a,1.,b,0))
    loops = []
    while chains:
        boundary = chains.pop()
        while not coincident(boundary[0],boundary[-1]):
            matches = [(j,coincident(chain[-1],boundary[-1])) for j,chain in enumerate(chains)
                       if coincident(chain[0],boundary[-1]) or coincident(chain[-1],boundary[-1])]
            if len(matches) != 1:
                raise ValueError("Open or branching copper boundary at %s, z=%g" % (name,z))
            j, reverse = matches[0]
            chain = chains.pop(j)
            boundary.extend((chain[::-1] if reverse else chain)[1:])
        if len(boundary)<4 or abs(area(boundary[:-1]))<1e-12:
            raise ValueError("Degenerate boundary: "+name)
        loops.append(boundary[:-1])
    if not loops:
        raise ValueError("No horizontal boundary for %s at z=%g" % (name,z))
    return loops


def area(points):
    return sum(a[0]*b[1]-b[0]*a[1] for a,b in edges(points))/2.0


def clipped_area(subject, convex):
    """Signed loop area clipped to a convex copper piece, including concave subjects."""
    for a,b in edges(convex):
        if not subject:
            return 0.0
        clipped = []
        for p,q in edges(subject):
            first, second = cross(a,b,p),cross(a,b,q)
            if (first>=0) != (second>=0):
                t = first/(first-second)
                clipped.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
            if second>=0:
                clipped.append(q)
        subject = clipped
    return area(subject)


class Region(object):
    """Nested boundary loops. Odd-depth loops remove copper (slots and holes)."""
    def __init__(self, loops):
        self.loops = []
        for index,loop in enumerate(loops):
            depth = sum(inside(loop[0],other) for i,other in enumerate(loops) if i!=index)
            positive = depth%2 == 0
            self.loops.append(loop if (area(loop)>0)==positive else loop[::-1])
        self.segments = [segment for loop in self.loops for segment in edges(loop)]
        self.rim = [loop for loop in self.loops if area(loop)>0]

    def intervals(self, fixed, fixed_index):
        """Intersect with u=fixed (1 gives v=fixed); return occupied intervals."""
        i,j = fixed_index,1-fixed_index
        hits = sorted(a[j]+(fixed-a[i])*(b[j]-a[j])/(b[i]-a[i])
                      for a,b in self.segments if (a[i]>fixed)!=(b[i]>fixed))
        return list(zip(hits[::2],hits[1::2]))

    def diagonal_intervals(self, u, v, side):
        """Occupied distances along an outward 45-degree arm from its elbow."""
        hits = []
        for a,b in self.segments:
            da,db = a[0]-u+side*(a[1]-v), b[0]-u+side*(b[1]-v)
            if (da>0)!=(db>0):
                q = a[0]-da*(b[0]-a[0])/(db-da)
                hits.append((u-q)*math.sqrt(2.))
        hits.sort()
        return list(zip(hits[::2],hits[1::2]))

    def contains(self, point):
        return sum(inside(point,loop) for loop in self.loops)%2==1

    def signed_distance(self, point):
        distance = min(point_segment(point,a,b) for a,b in self.segments)
        return distance if self.contains(point) else -distance

    def coverage(self, convex):
        signed_area = area(convex)
        convex = convex if signed_area>0 else convex[::-1]
        return min(1.,max(0.,sum(clipped_area(loop,convex) for loop in self.loops)
                           /abs(signed_area)))

    def encloses(self, polygon, margin):
        if any(self.signed_distance(p)<margin for p in polygon):
            return False
        # A polygon can enclose a hole, or cross a concave rim between vertices.
        return not any(inside(loop[0],polygon) or
                       any(cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0
                           for a,b in edges(loop) for c,d in edges(polygon)) or
                       min(point_segment(p,a,b) for p in loop for a,b in edges(polygon))<margin
                       for loop in self.loops)

    def gap(self, polygon):
        """Distance to occupied region, preserving the negative space in its loops."""
        if self.contains(polygon[0]) or any(inside(loop[0],polygon) for loop in self.loops):
            return 0.
        polygon_edges = edges(polygon)
        if any(cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0
               for a,b in self.segments for c,d in polygon_edges):
            return 0.
        return min(min(point_segment(p,a,b) for p in polygon for a,b in self.segments),
                   min(point_segment(p,a,b) for p,_ in self.segments for a,b in polygon_edges))
