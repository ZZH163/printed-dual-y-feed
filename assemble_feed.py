"""Connect a resolved, planar HFSS design to the accepted crossed-Y builder."""
import math


def assemble(project, design, editor, cad, feed, prep, job):
    if editor.GetModelUnits() != "mm" or "Modal" not in design.GetSolutionType():
        raise ValueError("Use a millimeter Driven Modal working design for this adapter")
    editor.SetWCS(["NAME:SetWCS Parameter", "Working Coordinate System:=", "Global",
                   "RegionDepCSOk:=", False])
    inventory = prep.inspect(editor, design)
    objects = inventory["objects"]
    board, ground, air = (job[k] for k in ("board", "ground", "air"))
    names = ("Y1", "Y2")
    patches = tuple(job["patches"])
    if len(patches) != 2 or any(x not in objects for x in (board, ground) + tuple(p for p in patches+(air,) if p)):
        raise ValueError("Missing resolved layer objects")
    if objects[board]["group"] != "Solids" or objects[ground]["group"] != "Sheets":
        raise ValueError("Expected laminate solid and ground sheet")
    if inventory["excitations"] or any(n in objects for n in ("Yellow_Y", "Red_Y", "Red_Bridge",
                                                              "Y1_Pin", "Y2_Pin")):
        raise ValueError("Resolve existing feed/port ownership on the working design before building")
    if job["return_to"] not in ("radiator", "ground"):
        raise ValueError("Select the shield termination from the target antenna topology")
    if job["return_to"] == "radiator" and not all(patches):
        raise ValueError("Radiator return requires a resolved copper landing for each coax")
    if job["return_to"] == "ground" and any(patches):
        raise ValueError("Ground-return adapter requires an unobstructed pin path at the radiator plane")
    g, bot, top, port = (job["z"][k] for k in ("ground", "bottom", "top", "port"))
    if not port < g < bot < top:
        raise ValueError("Expected coax below reflector and laminate")
    if job["ground_clearance"] < 0:
        raise ValueError("Ground clearance cannot be negative")
    if job["impedance"] != 50:
        raise ValueError("The accepted lumped-port builder uses 50-ohm renormalization")
    dims = dict(job["dimensions"])
    dims.update(prep.coax_section(job["coax_er"], job["impedance"], **job["coax"]))
    dims.update(dict(zip(("YOriginX", "YOriginY"), job["origin"])))
    dims.update(dict(YGround=g, YBottom=bot, YTop=top, YPort=port,
                     YGroundClearance=job["ground_clearance"]))
    axes = job["axes"]
    if len(axes) != 2 or any(len(x) != 2 for x in axes):
        raise ValueError("Provide two signed, orthonormal XY axes")
    frames = [feed.frame(("YOriginX","YOriginY"), axes[i], axes[1-i]) for i in range(2)]
    links = job.get("variable_links", {})
    if job.get("copper_seed") is not None:
        if "FeedPinU" in links and "FeedPinU" not in dims:
            raise ValueError("Supply the evaluated nominal FeedPinU when linking an existing variable")
        from copper_seed import resolve
        dims, evidence = resolve(editor, job, dims, inventory)
        if job.get("seed_evidence") is not None:
            job["seed_evidence"].update(evidence)
    via_u = dims["RedBridgeLen"]/2 - dims["RedViaInset"]
    red_end = via_u - dims["RedViaInset"]
    pad_near = dims["FeedPinU"] - dims["PadSide"]/2
    bar = pad_near - dims["FL3"] - dims["FW1"]/2
    if not (bar < -red_end < 0 < red_end < pad_near and
            via_u - dims["RedViaR"] > dims["FW2"]/2 and
            min(dims["RedBridgeW"], dims["FW2"], dims["RedViaInset"]*2) > 2*dims["RedViaR"] and
            dims["PadSide"] > 2*dims["CoaxPinR"]):
        raise ValueError("Initial bridge/launch/pad geometry has insufficient overlap or clearance")
    variables = set(dims).union(k for k, v in feed.DIMENSIONS)
    if variables.intersection(design.GetVariables()):
        raise ValueError("Resolve existing feed variable names before building")
    for key, levels in ((board, (bot, top)), (ground, (g,))):
        observed = sorted(set(round(v[2], 7) for v in objects[key]["vertices"]))
        if observed != [round(z, 7) for z in levels]:
            raise ValueError("Resolved levels disagree with model vertices: "+key)
    if set(links).difference(("YOriginX", "YOriginY", "YGround", "YBottom", "YTop", "YPort", "FeedPinU")):
        raise ValueError("Unexpected geometry expression linked to existing variables")
    cad.set_variables(design, [(k,links.get(k,cad.mm(v))) for k,v in sorted(dims.items())], True)
    cad.set_variables(design, feed.DIMENSIONS, True)
    cad.ensure_dielectric(project, job["coax_material"], job["coax_er"], job["coax_loss"])
    if job.get("board_material"):
        label, er, loss = job["board_material"]
        cad.ensure_dielectric(project, label, er, loss)
        editor.AssignMaterial(["NAME:Selections","Selections:=",board],
            ["NAME:Attributes","MaterialValue:=", '"'+label+'"',"SolveInside:=",True])
    colors = ("(242 198 48)", "(207 69 85)")
    sheets = feed.route(editor,cad,frames[0],frames[1],"YTop","YBottom",board,colors)
    b = design.GetModule("BoundarySetup")
    for i,name in enumerate(names):
        center = frames[i]("FeedPinU", "0mm")
        radiator = patches[i]
        shield_layer = "YBottom" if job["return_to"] == "radiator" else "YGround"
        aperture = feed.coax(editor,cad,name,center,"YTop","YBottom","YGround","YPort",
                             board,ground,radiator,job["coax_material"],colors[i],shield_layer)
        if job["return_to"] == "radiator" and job["ground_clearance"] > 0:
            tool = name+"_IsolatedGroundHole"
            cad.circle(editor,tool,center,"YGround","ShieldR+YGroundClearance",colors[i])
            cad.subtract(editor,ground,tool)
        xy = tuple(o + a*dims["FeedPinU"] for o,a in zip(job["origin"],axes[i]))
        feed.lumped_port(editor,b,name,aperture,xy,port,dims["CoaxDielectricR"],dims["CoaxPinR"])
    sheets.extend(job["bare_conductors"])
    b.AssignPerfectE(["NAME:Y_Conductors","Objects:=",sheets,"InfGroundPlane:=",False])
    if not air:
        if not job["assign_radiation"]:
            raise ValueError("Missing open boundary carrier")
        air = "Y_Air"
        prep.create_radiation_box(editor,cad,air,port,job["sweep"]["start"])
    if job["assign_radiation"]:
        b.AssignRadiation(["NAME:Y_Open","Objects:=",[air]])
    prep.set_display(editor,board,(154,185,181),0.78)
    prep.set_display(editor,air,(190,211,229),0.94)
    return dims, prep.configure_sweep(design, **job["sweep"])

