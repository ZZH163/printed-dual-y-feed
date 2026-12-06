"""HFSS connector test: adapt a reopened bare model, save and reopen, no solves."""
import imp
import json
import math
import os


def load(name):
    return imp.load_source(name, os.path.join(SKILL_DIR,name+".py"))


cad, feed, prep, adapter = map(load, ("aedt_cad","crossed_y","prepare_feed","assemble_feed"))
p = oDesktop.NewProject()
p.InsertDesign("HFSS","OffsetBoard","DrivenModal","")
d = p.SetActiveDesign("OffsetBoard")
e = d.SetActiveEditor("3D Modeler")
e.SetModelUnits(["NAME:Units Parameter","Units:=","mm","Rescale:=",False])
angle = math.radians(33)
c, s = math.cos(angle), math.sin(angle)
axes = ((c,s),(-s,c))
origin = (12., -17.)
z = dict(bottom=11.,top=12.35,ground=2.,port=-0.4)


def box(editor, name, coords, size):
    editor.CreateBox(["NAME:BoxParameters","XPosition:=",cad.mm(coords[0]),
        "YPosition:=",cad.mm(coords[1]),"ZPosition:=",cad.mm(coords[2]),
        "XSize:=",cad.mm(size[0]),"YSize:=",cad.mm(size[1]),"ZSize:=",cad.mm(size[2])],
        cad.attributes(name,"vacuum","(200 180 170)",True))


def point(i, u, v):
    return tuple(o+a*u+b*v for o,a,b in zip(origin,axes[i],axes[1-i]))


box(e,"Laminate",(-12.,-42.,z["bottom"]),(48.,50.,z["top"]-z["bottom"]))

patches = ("PetalA","PetalB")
for i, name in enumerate(patches):
    outline = [(6,-1.7),(11,-2.5),(13,-0.8),(12.3,2.4),(7.1,2.8),(5.8,0.7)]
    cad.sheet(e,name,[tuple(map(cad.mm,point(i,u,v))) for u,v in outline],
              cad.mm(z["bottom"]),"(196 139 95)")
cad.sheet(e,"Reflector",[("-14mm","-43mm"),("39mm","-43mm"),("39mm","10mm"),("-14mm","10mm")],
          cad.mm(z["ground"]),"(160 162 165)")
p.SaveAs(os.path.join(OUT,"BareOffset.aedt"),True)
oDesktop.CloseProject(p.GetName())
p = oDesktop.OpenProject(os.path.join(OUT,"BareOffset.aedt"))
d = p.SetActiveDesign("OffsetBoard")
e = d.SetActiveEditor("3D Modeler")
inventory = prep.inspect(e,d)
seed = prep.feed_seed(1.35,3.66,5.0,8.1,17.0,13.0,0.23)
seed.update(FL3=11.6,PadSide=2.5,RedBridgeLen=4.7,RedViaInset=0.55,
            RedViaR=0.22,RedBridgeW=1.1)
job = dict(board="Laminate",air=None,ground="Reflector",patches=patches,
    z=z,origin=origin,axes=axes,dimensions=seed,impedance=50,return_to="radiator",
    ground_clearance=0.16,coax=dict(pin=0.24,wall=0.19,drill_clearance=0.064),coax_er=2.12,coax_loss=0.0004,
    coax_material="FixtureCable",board_material=("FixtureLaminate",3.66,0.0035),
    bare_conductors=["Reflector"]+list(patches),assign_radiation=True,
    sweep=dict(setup="AntennaSetup",sweep="OperatingBand",start=4.5,stop=5.5,step=0.024))
dims, configured = adapter.assemble(p,d,e,cad,feed,prep,job)


def close(value, target):
    if abs(value-target) > 1e-6:
        raise RuntimeError("Expected %s, read %s" % (target,value))


def names_at(xy, height):
    return set(e.GetBodyNamesByPosition(["NAME:Parameters","XPosition:=",cad.mm(xy[0]),
        "YPosition:=",cad.mm(xy[1]),"ZPosition:=",cad.mm(height)]))


def verify(label, values):
    port_info = list(d.GetModule("BoundarySetup").GetExcitations())
    if set(port_info[::2]) != {"Y1:1","Y2:1"}:
        raise RuntimeError("Unexpected excitations: "+repr(port_info))
    gaps = []
    all_axes = []
    aperture_edges = []
    bridge = cad.sheet_vertices(e,"Red_Bridge")
    uv = [[feed.project(p,origin,axis) for p in bridge] for axis in (axes[1],axes[0])]
    close(max(uv[0])-min(uv[0]),values["RedBridgeLen"])
    close(max(uv[1])-min(uv[1]),values["RedBridgeW"])
    for suffix, sign, head in (("N",-1,"Red_Y"),("P",1,"Red_Pad")):
        xy = point(1,sign*(values["RedBridgeLen"]/2-values["RedViaInset"]),0)
        if not {"Red_Via"+suffix, head}.issubset(names_at(xy,z["top"])):
            raise RuntimeError("Missing probe to top copper contact")
        if not {"Red_Via"+suffix, "Red_Bridge"}.issubset(names_at(xy,z["bottom"])):
            raise RuntimeError("Missing probe to bridge contact")
    for i, (head,pad) in enumerate((("Yellow_Y","Yellow_Y"),("Red_Y","Red_Pad"))):
        def u(p):
            return feed.project(p,origin,axes[i])
        vs = cad.sheet_vertices(e,head)
        pad_vs = [u(p) for p in cad.sheet_vertices(e,pad)]
        pad_far = max(pad_vs)
        close(pad_far,values["FeedPinU"]+values["PadSide"]/2)
        expected_bar = pad_far-values["PadSide"]-values["FL3"]
        edge = [u(p) for p in vs if abs(u(p)-expected_bar)<1e-6]
        if len(edge)<2:
            raise RuntimeError("Cannot read the actual FL3 crossbar edge")
        gaps.append(pad_far-values["PadSide"]-edge[0])
        crossbar = sorted(feed.project(p,origin,axes[1-i]) for p in vs
                          if abs(u(p)-expected_bar)<1e-6)
        if len(crossbar)!=4:
            raise RuntimeError("Expected two crossbar elbows and two stem corners")
        close(crossbar[-1]-crossbar[0],values["FL2"])
        close(crossbar[2]-crossbar[1],values["FW2"])
        flanks, tips = [], []
        for edge_id in e.GetEdgeIDsFromObject(head):
            a,b = [tuple(map(float,e.GetVertexPosition(int(v))))
                   for v in e.GetVertexIDsFromEdge(int(edge_id))]
            distance = math.hypot(a[0]-b[0],a[1]-b[1])
            lo,hi = sorted((u(a),u(b)))
            if lo < expected_bar-1e-6 and abs(hi-expected_bar)<1e-6:
                flanks.append(distance)
            elif hi < expected_bar-1e-6 and abs(distance-values["FW1"])<1e-6:
                tips.append(distance)
        if len(flanks)!=2 or len(tips)!=2:
            raise RuntimeError("Cannot identify the two fork flanks and tips")
        for length in flanks:
            close(length,values["FL1"])
        aperture_edges.append([int(edge) for edge in e.GetEdgeIDsFromObject("Y%d_Aperture"%(i+1))])
        all_axes.append(point(i,values["FeedPinU"],0))
        center = point(i,values["FeedPinU"],0)
        pin, shield = "Y%d_Pin"%(i+1), "Y%d_Shield"%(i+1)
        for height,xy,required in (
                (z["top"], center, {pin,pad}),
                (z["bottom"], point(i,values["FeedPinU"],(dims["ShieldR"]+dims["CoaxDielectricR"])/2),
                 {shield,patches[i]}),
                (z["ground"], point(i,values["FeedPinU"],dims["ShieldR"]+job["ground_clearance"]/2),
                 set())):
            present=names_at(xy,height)
            if not required.issubset(present) or (height==z["ground"] and "Reflector" in present):
                raise RuntimeError("Contact/clearance mismatch: "+repr((height,present,required)))
    status = d.ValidateDesign()
    if status != 1:
        raise RuntimeError(repr(list(oDesktop.GetMessages(p.GetName(),d.GetName(),0))))
    return dict(case=label, gaps=gaps, validation=status, ports=port_info[::2], axes=all_axes, aperture_edges=aperture_edges)


results = [verify("nominal",dims)]
cases = (dict(PadSide=1.15),dict(PadSide=seed["FW2"]),dict(FeedPinU=8.25),dict(FL3=11.87),
         dict(FL1=seed["FL1"]+0.15),dict(FL2=seed["FL2"]+0.14),
         dict(FW1=seed["FW1"]+0.07),dict(FW2=seed["FW2"]+0.08),
         dict(RedBridgeLen=4.5),dict(RedBridgeW=1.23),dict(RedViaInset=0.58),dict(RedViaR=0.25),
         dict(PadSide=1.55,FeedPinU=8.24,FL3=11.92,RedBridgeLen=4.5,RedViaR=0.23))
for i, case in enumerate(cases):
    cad.set_variables(d,[(k,cad.mm(v)) for k,v in case.items()],False)
    current = dict(dims)
    current.update(case)
    results.append(verify("perturbation %d"%(i+1),current))
    if len(case)>1:
        p.SaveAs(os.path.join(OUT,"CombinedCheck.aedt"),True)
    cad.set_variables(d,[(k,cad.mm(dims[k])) for k in case],False)
if globals().get("RENDER",False):
    e.ShowWindow()
    hide = getattr(e,"HideObjectsInActiveView",None) or getattr(e,"HideObjects",None)
    if hide:
        hide(["NAME:Selections","Selections:=","Y_Air"])
    prep.set_display(e,"Reflector",(165,174,179),0.82)
    e.FitAll()
output = os.path.join(OUT,"FedOffset.aedt")
p.SaveAs(output,True)
oDesktop.CloseProject(p.GetName())
p=oDesktop.OpenProject(output)
d=p.SetActiveDesign("OffsetBoard")
e=d.SetActiveEditor("3D Modeler")
results.append(verify("reopened",dims))
final=prep.inspect(e,d)
if final["setups"]!={"AntennaSetup":["OperatingBand"]}:
    raise RuntimeError("Incorrect saved setup/sweep")
if "fixturelaminate" not in final["objects"]["Laminate"]["material"].lower():
    raise RuntimeError("Missing assigned laminate material")
prep.configure_sweep(d, **job["sweep"])
if prep.inspect(e,d)["setups"]!=final["setups"]:
    raise RuntimeError("Setup configuration is not idempotent")
if globals().get("RENDER",False):
    e.ShowWindow()
    visible = sorted(set(final["objects"])-{"Y_Air","Reflector"})
    for label,orientation,selection in (("reopened-overall","isometric",[]),
             ("reopened-top","top",visible),
             ("reopened-coax","isometric",[n for n in visible if n!="Laminate"])):
        image = os.path.join(OUT,label+".png")
        e.ExportModelImageToFile(image,1600,1200,["NAME:SaveImageParams",
            "ShowAxis:=","False","ShowGrid:=","False","ShowRuler:=","False",
            "ShowRegion:=","False","Selections:=",",".join(selection),
            "FieldPlotSelections:=","none","Orientation:=",orientation])
        if not os.path.isfile(image) or os.path.getsize(image)<1000:
            raise RuntimeError("Missing image from reopened AEDT project: "+label)
with open(os.path.join(OUT,"setup-only-validation.json"),"w") as log:
    json.dump(dict(initial=sorted(inventory["objects"]), coax=dims, setup=configured,
                   final_setup=final["setups"], tests=results, material=final["objects"]["Laminate"]["material"]),
              log,indent=2)
oDesktop.CloseProject(p.GetName())

