"""Setup-only helpers for a resolved crossed-Y job in AEDT 2024 R1."""
import math


def inspect(editor, design):
    """Read candidate objects before selecting the laminate, radiator and ground."""
    result = {}
    for group in ("Sheets", "Solids"):
        for name in list(editor.GetObjectsInGroup(group) or []):
            vertices = [tuple(map(float, editor.GetVertexPosition(int(i))))
                        for i in editor.GetVertexIDsFromObject(name)]
            material = (editor.GetPropertyValue("Geometry3DAttributeTab", name, "Material")
                        if group == "Solids" else None)
            result[name] = dict(group=group, material=str(material), vertices=vertices)
    boundary = design.GetModule("BoundarySetup")
    analysis = design.GetModule("AnalysisSetup")
    return dict(units=str(editor.GetModelUnits()), solution=str(design.GetSolutionType()),
                objects=result, boundaries=list(boundary.GetBoundaries() or []),
                excitations=list(boundary.GetExcitations() or []),
                setups={s:list(analysis.GetSweeps(s) or []) for s in analysis.GetSetups() or []})


def coax_section(er, impedance, wall, drill_clearance, pin=None, dielectric=None):
    """All radii in mm. Supply exactly one manufacture/connector anchor."""
    if (pin is None) == (dielectric is None):
        raise ValueError("Supply one coax radius as the dimensional anchor")
    numbers = [er, impedance, wall, drill_clearance, pin if pin is not None else dielectric]
    if not all(0 < n < float("inf") for n in numbers) or er < 1:
        raise ValueError("Invalid coax design inputs")
    ratio = math.exp(impedance * math.sqrt(er) / 60.0)
    if pin is None:
        pin = dielectric / ratio
    else:
        dielectric = pin * ratio
    if pin + drill_clearance >= dielectric:
        raise ValueError("Board bore would reach the shield inner radius")
    return dict(CoaxPinR=pin, CoaxDielectricR=dielectric,
                PinDrillR=pin+drill_clearance, ShieldR=dielectric+wall)


def feed_seed(thickness, er, center_ghz, reach, depth, half_width, minimum):
    """Initial values only. Reach is pad u; depth/half_width are clear spans from O."""
    if any(not 0 < x < float("inf") for x in
           (thickness, er, center_ghz, reach, depth, half_width, minimum)) or er < 1:
        raise ValueError("Invalid seed inputs")
    wavelength = 299.792458 / (center_ghz * math.sqrt((1 + er) / 2.0))
    width = max(minimum, min(thickness, half_width / 8.0))
    return dict(FL1=min(wavelength/12, depth/4, half_width/2),
                FL2=min(wavelength/10, half_width/2),
                FW1=width, FW2=width, FeedPinU=reach)


def set_display(editor, name, rgb, transparency):
    editor.ChangeProperty(["NAME:AllTabs", ["NAME:Geometry3DAttributeTab",
        ["NAME:PropServers", name], ["NAME:ChangedProps",
        ["NAME:Color", "R:=", rgb[0], "G:=", rgb[1], "B:=", rgb[2]],
        ["NAME:Transparent", "Value:=", transparency]]]])


def _ghz(value):
    return "%.12gGHz" % value


def configure_sweep(design, setup, sweep, start, stop, step, adaptive=None,
                    discrete_fields=False):
    """Create a missing modal setup/sweep. Existing named definitions stay intact.

    Callers must check the contents of existing names before adopting them.
    All frequency arguments are in GHz. This function never starts a solve.
    """
    adaptive = (start + stop) / 2.0 if adaptive is None else adaptive
    if not all(0 < n < float("inf") for n in (start, stop, step, adaptive)):
        raise ValueError("Invalid frequency values")
    if not start < stop or not start <= adaptive <= stop or step > stop-start:
        raise ValueError("Invalid sweep or adaptive frequency")
    # LinearCount includes both endpoints for bands not divisible by the requested step.
    count = int(math.ceil((stop-start)/step-1e-9)) + 1
    analysis = design.GetModule("AnalysisSetup")
    if setup not in list(analysis.GetSetups() or []):
        analysis.InsertSetup("HfssDriven", ["NAME:"+setup, "Frequency:=", _ghz(adaptive),
            "MaxDeltaS:=", 0.02, "MaximumPasses:=", 16, "MinimumPasses:=", 3,
            "MinimumConvergedPasses:=", 2, "PercentRefinement:=", 30, "IsEnabled:=", True])
    if sweep not in list(analysis.GetSweeps(setup) or []):
        analysis.InsertFrequencySweep(setup, ["NAME:"+sweep, "IsEnabled:=", True,
            "RangeType:=", "LinearCount", "RangeStart:=", _ghz(start), "RangeEnd:=", _ghz(stop),
            "RangeCount:=", count, "Type:=", "Discrete" if discrete_fields else "Interpolating",
            "SaveFields:=", discrete_fields, "SaveRadFields:=", discrete_fields])
    if setup not in list(analysis.GetSetups() or []) or sweep not in list(analysis.GetSweeps(setup) or []):
        raise RuntimeError("Missing setup/sweep after insertion")
    return dict(setup=setup, sweep=sweep, requested_points=count)


def create_radiation_box(editor, cad, name, port_z, low_ghz):
    if not 0 < low_ghz < float("inf"):
        raise ValueError("Known minimum frequency required to size radiation box")
    bounds = list(map(float, editor.GetModelBoundingBox()))
    if len(bounds) != 6:
        raise RuntimeError("Model extents unavailable")
    bounds[2] = min(bounds[2], port_z)
    padding = 299.792458 / (4.0 * low_ghz)
    lower = [x-padding for x in bounds[:3]]
    size = [b-a+2*padding for a,b in zip(bounds[:3], bounds[3:])]
    geometry = ["NAME:BoxParameters"]
    keys = ("XPosition","YPosition","ZPosition","XSize","YSize","ZSize")
    for key, value in zip(keys, lower+size):
        geometry.extend([key+":=",cad.mm(value)])
    editor.CreateBox(geometry,cad.attributes(name,"vacuum","(190 211 229)",True,0.94))

