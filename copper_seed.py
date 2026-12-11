"""Seed the existing shared-dimension orthogonal Y from actual copper loops."""
import math
from collections import Counter

import crossed_y as feed
from copper_geometry import Region, read_loops

SEED_KEYS = ("FL1","FL2","FL3","FW1","FW2","FeedPinU")
HEAD = [(compile(u,"crossed_y.head","eval"),compile(v,"crossed_y.head","eval"))
        for u,v in feed.head()]
MITER = math.sqrt(2.)-1.


def span(lo, hi, count):
    return [lo+(hi-lo)*i/(count-1.) for i in range(count)] if lo<hi else [lo]


def common(first, second):
    return [(max(a,c),min(b,d)) for a,b in first for c,d in second if max(a,c)<min(b,d)]


def transverse_reach(target, center):
    return max([max(abs(a),abs(b)) for a,b in target.intervals(center,0)] or [0.])


def rectangle(lo, hi, width):
    return [(lo,-width/2.),(hi,-width/2.),(hi,width/2.),(lo,width/2.)]


def head(values, center):
    width = values["FW1"]
    scope = dict(sqrt=math.sqrt, FW1=width, YSetback=-center,
                 ArmCenterLen=values["FL1"]-MITER*width/2.,
                 BarCenterLen=values["FL2"]-MITER*width)
    return [(eval(u,{"__builtins__":{}},scope),eval(v,{"__builtins__":{}},scope)) for u,v in HEAD]


def frame(points, axis):
    return points if axis==0 else [(v,u) for u,v in points]


def arm_candidates(targets, center, bar, width, arm_limit, wavelength):
    """Use the four actual diagonal copper runs to bound candidates at this elbow."""
    half_bar = (bar-MITER*width)/2.
    runs = [[(max(0.,a),b) for a,b in r.diagonal_intervals(center,side*half_bar,side) if b>0.]
            for r in targets for side in (-1,1)]
    # Edges may straddle copper even when a centerline misses it. In that
    # case the full polygons below decide, over the available opposite depth.
    offset = MITER*width/2.
    limits = [run[0][1]+offset for run in runs if run]
    short = min(limits) if limits else arm_limit
    long = min(arm_limit,max(limits)) if len(limits)==4 else arm_limit
    preferred = min(short,long,wavelength/12.)
    start = max(MITER*width, min(preferred/2.,long/2.))
    return sorted(set(span(start,long,6)+[preferred, min(short,long)]))


def launch_conflict(pin, values, geometry, lower, clearance, edge_guard):
    """Pin-only checks run before ranking fork candidates."""
    shield = values["ShieldR"]
    ground_bore = (values["CoaxDielectricR"] if geometry["ground_return"]
                   else shield+values["YGroundClearance"])
    if math.sqrt(2.)*pin < 2.*max(shield,ground_bore)+clearance:
        return "coax-to-coax shield clearance"
    if pin-values["PadSide"]/2. <= values["RedBridgeLen"]/2.-2.*values["RedViaInset"]:
        return "pad overlaps red bridge launch transition"
    board_top, board_bottom = geometry["board"]
    ground = geometry["ground"]
    launch_radius = values["PinDrillR"] if geometry["ground_return"] else shield
    for i in range(2):
        xy=frame([(pin,0.)],i)[0]
        if min(board_top.signed_distance(xy),board_bottom.signed_distance(xy))<values["PinDrillR"]+edge_guard:
            return "route %d board bore edge or existing hole" % (i+1)
        if ground.signed_distance(xy)<ground_bore+edge_guard:
            return "route %d reflector hole edge or existing hole" % (i+1)
        if any(r.signed_distance(xy)>-launch_radius-clearance for r in geometry["launch_obstacles"][i]):
            return "route %d coax launch to adjacent bottom copper" % (i+1)
        if lower.signed_distance(xy)>-launch_radius-clearance:
            return "route %d coax launch to bottom bridge" % (i+1)
    return None


def safety(values, center, outline, geometry, clearance, edge_guard):
    pin, pad, width = (values[k] for k in ("FeedPinU","PadSide","FW2"))
    bridge, inset, via = (values[k] for k in ("RedBridgeLen","RedViaInset","RedViaR"))
    end = bridge/2.-2.*inset
    near, far = pin-pad/2.,pin+pad/2.
    if not (center < -end and bridge/2.-inset-via-width/2. >= clearance and
            2.*via < width < values["FL2"]):
        return "bridge probe coverage, straight stem or crossbar"
    pads = rectangle(near,far,pad)
    direct = (outline,rectangle(center,near,width),pads)
    red = tuple(frame(poly,1) for poly in (outline,rectangle(center,-end,width),
                                         rectangle(end,near,width),pads))
    if min(feed.clearance(a,b) for a in direct for b in red)<clearance:
        return "top copper between the two polarizations"
    for poly in direct+red:
        if not geometry["board"][0].encloses(poly,edge_guard):
            return "top copper at board edge or existing hole"
        if any(r.gap(poly)<clearance for r in geometry["top"]):
            return "existing top copper"
    return None


def choose(dims, geometry, minimum_width, clearance, edge_guard, wavelength, thickness):
    """Return numeric initial values and auditable coverage of each fork section."""
    if not all(0 < n < float("inf") for n in (minimum_width,clearance,edge_guard,wavelength,thickness)):
        raise ValueError("Copper seed requires positive trace width, clearance, edge margin and RF scale")
    fixed = {k:dims[k] for k in SEED_KEYS if k in dims}
    if any(not 0 < value < float("inf") for value in fixed.values()):
        raise ValueError("Copper seed explicit dimensions must be positive millimeters: "+repr(fixed))
    if any(fixed.get(k,minimum_width)<minimum_width for k in ("FW1","FW2")):
        raise ValueError("Explicit FW1/FW2 is smaller than the requested fabrication minimum")
    if not dims["PadSide"]>2.*dims["CoaxPinR"]:
        raise ValueError("PadSide must cover the entire coax pin")
    if not geometry["ground_return"] and dims["YGroundClearance"]<=0:
        raise ValueError("Radiator return requires positive reflector-to-shield YGroundClearance")
    bridge, bridge_width, inset, via = (dims[k] for k in ("RedBridgeLen","RedBridgeW","RedViaInset","RedViaR"))
    if not bridge/2.>2.*inset or not min(bridge_width,2.*inset)>2.*via>0:
        raise ValueError("RedBridgeLen/RedBridgeW/RedViaInset cannot cover both RedViaR probes")
    lower_outline = frame(rectangle(-bridge/2.,bridge/2.,bridge_width),1)
    lower = Region([lower_outline])
    if not geometry["board"][1].encloses(lower_outline,edge_guard):
        raise ValueError("Fixed bottom bridge exceeds board edge/hole margin %.4g mm" % edge_guard)
    bridge_gap = min(r.gap(lower_outline) for r in geometry["bottom"])
    if bridge_gap < clearance:
        raise ValueError("Fixed bottom bridge clearance to bottom copper %.4g mm < %.4g mm; check RedBridgeLen/RedBridgeW"
                         % (bridge_gap,clearance))
    targets = geometry["targets"]
    lands = geometry["landings"]
    intervals = [[(a,min(0.,b)) for a,b in r.intervals(0.,1) if a<0.] for r in targets]
    bands = common(*intervals)
    # Start with the innermost copper band. Other bands are considered if it has no fit.
    bands.sort(key=lambda ab:ab[1],reverse=True)
    target_bands = sorted(set(intervals[0]+intervals[1]),key=lambda ab:ab[1],reverse=True)
    if target_bands:
        envelope = (min(a for a,b in target_bands),max(b for a,b in target_bands))
    else:
        # Copper may be offset from the centerline; use actual opposite copper extent.
        stations = [u for r in targets for loop in r.rim for u,v in loop if u<0.]
        if not stations or min(stations)==max(stations):
            raise ValueError("No opposite copper extent along the declared negative feed axes")
        envelope = (min(stations),max(stations))
    fallback_bands = [band for band in target_bands+[envelope] if band not in bands]
    # A fixed FL3 can place the bar outside the projected copper intervals.
    if "FL3" in fixed and not fallback_bands:
        fallback_bands = [envelope]
    pad_ranges = [(0.,geometry["reach_limit"])]
    if all(lands):
        pad_ranges = common(*(r.intervals(0.,1) for r in lands))
    if "FeedPinU" in fixed:
        pins = [fixed["FeedPinU"]]
    elif not all(lands):
        raise ValueError("Ground return needs an explicit FeedPinU to select the open launch corridor")
    else:
        pins = [u for a,b in pad_ranges if b>0. for u in span(max(a,0.),b,25)]
    pins = [u for u in pins if u>0 and all(r.signed_distance((u,0.)) >= dims["ShieldR"]+edge_guard
                                         for r in lands if r)]
    if not pins:
        raise ValueError("No shared coax landing: shield plus copper-edge margin exceeds near-side copper or meets an existing hole; FeedPinU=%s" % fixed.get("FeedPinU","auto"))
    failures = Counter()
    safe_pins = []
    for pin in pins:
        reason = launch_conflict(pin,dims,geometry,lower,clearance,edge_guard)
        if reason:
            failures[reason]+=1
        else:
            safe_pins.append(pin)
    if not safe_pins:
        raise ValueError("No usable shared coax location; FeedPinU=%s; limiting parts: %s"
                         % (fixed.get("FeedPinU","auto"),dict(failures)))
    middle = lambda u: min(abs(u-(a+b)/2.) for a,b in pad_ranges) if pad_ranges else 0.
    pins = sorted(safe_pins,key=middle)
    best = None
    free_bar = "FL3" not in fixed
    for (lo,hi), fallback in [(band,False) for band in bands]+[(band,True) for band in fallback_bands]:
        depth = hi-lo
        bar_locations = span(lo+.08*depth,hi-.08*depth,11)
        width_hint = max(minimum_width,min(depth,2*thickness))
        width_range = span(minimum_width,max(minimum_width,depth),7)
        widths = [fixed["FW1"]] if "FW1" in fixed else sorted(set(width_range+[max(minimum_width,width_hint)]))
        length_hint = min(wavelength/12.,geometry["arm_reach"])
        grouped_pins = [pins] if free_bar else [[pin] for pin in pins]
        for choices in grouped_pins:
            candidates = []
            for width in widths:
                centers = bar_locations if free_bar else [choices[0]-dims["PadSide"]/2.-fixed["FL3"]-width/2.]
                for center in centers:
                    if not fallback and (center+width/2.<=lo or center-width/2.>=hi):
                        continue
                    half_widths = [min(-a,b) for target in targets for a,b in target.intervals(center,0) if a<0<b]
                    if not fallback and len(half_widths)!=2 and "FL2" not in fixed:
                        continue
                    if "FL2" in fixed:
                        bars = [fixed["FL2"]]
                    else:
                        reach = [transverse_reach(target,center) for target in targets]
                        half_span = min(half_widths) if len(half_widths)==2 else min(
                            [v for v in reach if v>0.] or [max(depth,2.*width)])
                        bars = span(half_span,2.4*half_span,8)
                    for bar in bars:
                        lengths = ([fixed["FL1"]] if "FL1" in fixed else
                                   arm_candidates(targets,center,bar,width,geometry["arm_reach"],wavelength))
                        for length in lengths:
                            if bar<=2*MITER*width or length<=MITER*width:
                                continue
                            proposed = dict(dims,FL1=length,FL2=bar,FW1=width)
                            outline = head(proposed,center)
                            pieces = [[outline[j] for j in idx] for idx in
                                      ((1,2,5,6),(0,1,6,7),(2,3,4,5))]
                            coverage = [[target.coverage(piece) for piece in pieces] for target in targets]
                            ratios = coverage[0]+coverage[1]
                            # Balance the weakest section with mean coverage and RF size scale.
                            score = (.55*min(ratios)+.45*sum(ratios)/6.
                                     -.10*abs(length/length_hint-1.)
                                     -.10*abs(width/width_hint-1.))
                            # Prefer reaching both crossbars, then as many sections as possible.
                            # The epsilon only removes roundoff from polygon intersections.
                            rank = (sum(row[0]>1e-9 for row in coverage),
                                    sum(ratio>1e-9 for ratio in ratios),score)
                            candidates.append((rank,center,proposed,outline,coverage))
            for rank,center,proposed,outline,coverage in sorted(candidates,key=lambda row:row[0],reverse=True):
                if best and rank<=best[0]:
                    break
                accepted = False
                for pin in choices:
                    third = pin-dims["PadSide"]/2.-center-proposed["FW1"]/2.
                    if third<=0:
                        continue
                    via_u=dims["RedBridgeLen"]/2.-dims["RedViaInset"]
                    max_stem=min(dims["PadSide"],proposed["FL2"],
                                 2.*(via_u-dims["RedViaR"]-clearance))
                    low=max(minimum_width,2.*dims["RedViaR"]+clearance)
                    if "FW2" in fixed:
                        stems=[fixed["FW2"]]
                    elif low<=max_stem:
                        preferred=max(low,min(proposed["FW1"],max_stem))
                        stems=sorted(set(span(low,max_stem,4)+[preferred]),key=lambda w:abs(w-preferred))
                    else:
                        failures["straight stem width versus bridge probe"]=1
                        continue
                    for stem in stems:
                        values=dict(proposed,FW2=stem,FeedPinU=pin,FL3=fixed.get("FL3",third))
                        reason=safety(values,center,outline,geometry,clearance,edge_guard)
                        if reason:
                            failures[reason]+=1
                            continue
                        best=(rank,values,dict(crossbar_u=center,coverage=coverage,
                                                uncovered_sections=[[name for name,ratio in zip(
                                                    ("crossbar","negative_arm","positive_arm"),row)
                                                    if ratio<=1e-9] for row in coverage],
                                                pad_coverage=[r.coverage(rectangle(pin-dims["PadSide"]/2.,
                                                    pin+dims["PadSide"]/2.,dims["PadSide"])) if r else None
                                                    for r in lands],
                                                near_axis_ranges=pad_ranges,bar_axis_band=[lo,hi],
                                                relaxed_bar_placement=fallback,
                                                bottom_bridge_gap_mm=bridge_gap,
                                                locked=sorted(fixed),
                                                effective_clearance_mm=clearance,
                                                effective_edge_margin_mm=edge_guard))
                        accepted=True
                        break
                    if accepted:
                        break
                if accepted:
                    break
        if best and best[0][1]==6:
            return best[1:]
    if best:
        return best[1:]
    raise ValueError("Copper seed cannot place both Ys. Explicit dimensions: %s; limiting parts: %s. Check the opposite copper, shared axes, bridge/vias or the locked dimensions."
                     % (fixed,dict(failures) or "no usable shared stem or crossbar candidate"))


def resolve(editor, job, dims, inventory):
    """Resolve declared layer roles against real AEDT edges; no CAD mutations."""
    config=job["copper_seed"]
    targets=tuple(config["opposites"])
    if len(targets)!=2 or len(set(targets))!=2:
        raise ValueError("Declare one opposite ring copper sheet per route")
    minimum=config["minimum_width"]
    margin=config["edge_margin"]
    gap=config["clearance"]
    tol=config.get("curve_tolerance",.002)
    er=config.get("board_er",(job.get("board_material") or (None,None))[1])
    if not er or er<1 or not 0<tol<min(margin,gap)/2.:
        raise ValueError("Supply board_er and margins larger than twice the CAD curve tolerance")
    band=job["sweep"]
    frequency=band.get("adaptive") or (band["start"]+band["stop"])/2.
    if not frequency>0:
        raise ValueError("Copper seed requires a positive working frequency")
    origin,axes=job["origin"],job["axes"]
    local={}
    objects=inventory["objects"]
    bottom,top,ground=(job["z"][key] for key in ("bottom","top","ground"))

    def region(name,z,index=0):
        key=name,z
        if key not in local:
            loops=read_loops(editor,name,z,tol)
            local[key]=[[tuple(feed.project(p,origin,a) for a in axes) for p in loop] for loop in loops]
        return Region([frame(loop,index) for loop in local[key]])

    def layer(which,z,required):
        if which in config:
            names=set(config[which]).union(required)
        else:
            names=set(required)
            for name,obj in objects.items():
                if obj["group"]!="Sheets":
                    continue
                points=obj["vertices"] or [tuple(map(float,editor.GetEdgePositionAtNormalizedParameter(int(edge),.5)))
                                           for edge in editor.GetEdgeIDsFromObject(name)]
                if points and all(abs(p[2]-z)<1e-7 for p in points):
                    names.add(name)
        if any(name not in objects or objects[name]["group"]!="Sheets" for name in names):
            raise ValueError("Copper seed expects named horizontal sheet objects at "+which)
        return {name:region(name,z) for name in sorted(names)}

    lower=set(targets).union(name for name in job["patches"] if name)
    bottom_copper=layer("bottom_copper",bottom,lower)
    ends=[region(name,bottom,i) for i,name in enumerate(targets)]
    lands=[region(name,bottom,i) if name else None for i,name in enumerate(job["patches"])]
    board_top=region(job["board"],top)
    geometry=dict(targets=ends,landings=lands,bottom=list(bottom_copper.values()),
        launch_obstacles=[[copper for name,copper in bottom_copper.items() if name!=landing]
                          for landing in job["patches"]],
        top=list(layer("top_copper",top,()).values()),board=(board_top,region(job["board"],bottom)),
        ground=region(job["ground"],ground),ground_return=job["return_to"]=="ground",
        reach_limit=max(p[0] for loop in board_top.rim for p in loop),
        arm_reach=min(-min(p[0] for loop in r.rim for p in loop)*math.sqrt(2.) for r in ends))
    values,evidence=choose(dims,geometry,minimum,gap+2.*tol,margin+tol,
                          299.792458/(frequency*math.sqrt((1.+er)/2.)),top-bottom)
    evidence["opposites"]=targets
    evidence["landings"]=tuple(job["patches"])
    return values,evidence
