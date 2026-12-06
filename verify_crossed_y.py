"""Run with the HFSS connector. Set SKILL_DIR to this skill directory."""
import imp
import json
import math
import os

cad = imp.load_source("aedt_cad", os.path.join(SKILL_DIR, "aedt_cad.py"))
f = imp.load_source("crossed_y", os.path.join(SKILL_DIR, "crossed_y.py"))

p=oDesktop.NewProject()
p.InsertDesign("HFSS","RotatedFeed","DrivenModal","")
d=p.SetActiveDesign("RotatedFeed")
e=d.SetActiveEditor("3D Modeler")
b=d.GetModule("BoundarySetup")
e.SetModelUnits(["NAME:Units Parameter","Units:=","mm","Rescale:=",False])
a=math.radians(27)
c,s=math.cos(a),math.sin(a)
origin=(7.0,-11.0)
axes=((c,s),(-s,c))
frames=(f.frame(("Ox","Oy"),axes[0],axes[1]),f.frame(("Ox","Oy"),axes[1],axes[0]))
v=(("Ox","7mm"),("Oy","-11mm"),("Bottom","9mm"),("Thickness","1.12mm"),
   ("FL1","4.4mm"),("FL2","4.7mm"),("FL3","8.4mm"),("FW1","0.95mm"),
   ("FW2","1.2mm"),("PadSide","2.6mm"),("FeedPinU","5.5mm"),("RedBridgeLen","4mm"),
   ("RedBridgeW","1.24mm"),("RedViaInset","0.44mm"),("RedViaR","0.21mm"),
   ("CoaxPinR","0.22mm"),("CoaxDielectricR","0.71mm"),("PinDrillR","0.32mm"),("ShieldR","0.98mm"))
cad.set_variables(d,v,True)
cad.set_variables(d,f.DIMENSIONS+(("BoardTop","Bottom+Thickness"),),True)
cad.ensure_dielectric(p,"FixturePCB",3.25,0.002)
cad.ensure_dielectric(p,"FixturePTFE",2.05,0.0003)
def box(name,xyz,extents,material):
    args=["NAME:BoxParameters"]
    for key,value in zip(("XPosition","YPosition","ZPosition","XSize","YSize","ZSize"),xyz+extents):
        args.extend([key+":=",value])
    e.CreateBox(args,cad.attributes(name,material,"(175 190 185)",True,0.75))
box("PCB",("-12mm","-31mm","Bottom"),("38mm","40mm","Thickness"),"FixturePCB")
box("Air",("-28mm","-47mm","-12mm"),("70mm","72mm","45mm"),"vacuum")
cad.sheet(e,"Ground",[("-13mm","-32mm"),("27mm","-32mm"),("27mm","10mm"),("-13mm","10mm")],"0mm","(150 150 150)")
colors=("(242 198 48)","(207 69 85)")
sheets=f.route(e,cad,frames[0],frames[1],"BoardTop","Bottom","PCB",colors)
for i in range(2):
    xyz=frames[i]
    name="Fixture"+str(i+1)
    patch="Patch"+str(i+1)
    # Deliberately different pentagonal radiators with room for the through feed.
    outline=[("4mm","-1.6mm"),("8.1mm","-1.6mm"),("8.8mm","0.35mm"),
             ("7.9mm","1.9mm"),("4mm","1.7mm")]
    cad.sheet(e,patch,[xyz(u,w) for u,w in outline],"Bottom","(200 145 80)")
    port=f.coax(e,cad,name,xyz("FeedPinU","0mm"),"BoardTop","Bottom","0mm","-2.4mm",
                "PCB","Ground",patch,"FixturePTFE",colors[i])
    center=[o+5.5*x for o,x in zip(origin,axes[i])]
    f.lumped_port(e,b,name,port,center,-2.4,0.71,0.22)
    sheets.append(patch)
b.AssignPerfectE(["NAME:Copper","Objects:=",sheets+["Ground"],"InfGroundPlane:=",False])
b.AssignRadiation(["NAME:Outer","Objects:=",["Air"]])
d.GetModule("AnalysisSetup").InsertSetup("HfssDriven",["NAME:GeometryCheck","Frequency:=","4GHz",
     "MaxDeltaS:=",0.02,"MaximumPasses:=",8,"IsEnabled:=",True])
results=[]
for changes,expected in [((),(8.4,5.5,2.6,9,10.12)),
      ((("Ox","10mm"),("Oy","-8mm"),("PadSide","1.2mm"),("FeedPinU","5.75mm"),
        ("FL3","8.72mm"),("Bottom","10.2mm"),("Thickness","0.93mm")),(8.72,5.75,1.2,10.2,11.13))]:
    if changes:
        cad.set_variables(d,changes,False)
    gap,u,side,z1,z2=expected
    actual=[]
    o=(10.,-8.) if changes else origin
    for i,(head,pad) in enumerate((("Yellow_Y","Yellow_Y"),("Red_Y","Red_Pad"))):
        h=cad.sheet_vertices(e,head)
        q=cad.sheet_vertices(e,pad)
        uv=[(f.project(x,o,axes[i]),f.project(x,o,axes[1-i])) for x in h]
        back=[x for x,y in uv if abs(x-(u-side/2-gap))<0.0002]
        near=max(f.project(x,o,axes[i]) for x in q)-side
        measured=near-sum(back)/len(back)
        center=tuple(o[j]+u*axes[i][j] for j in range(2))
        bodies=set(e.GetBodyNamesByPosition(["NAME:Parameters","XPosition:=",cad.mm(center[0]),
                   "YPosition:=",cad.mm(center[1]),"ZPosition:=",cad.mm(z2)]))
        if set((pad,"Fixture"+str(i+1)+"_Pin"))-bodies or abs(measured-gap)>0.0002:
            raise RuntimeError("Changed-frame pad alignment or FL3 mismatch "+repr((bodies,measured)))
        if any(abs(p[2]-z2)>0.0002 for p in h+q):
            raise RuntimeError("Changed-frame top copper z")
        actual.append(measured)
    if any(abs(p[2]-z1)>0.0002 for p in cad.sheet_vertices(e,"Red_Bridge")):
        raise RuntimeError("Changed-frame bridge z")
    results.append(dict(inputs=dict(changes), measured_FL3=actual,validation=d.ValidateDesign()))
    if results[-1]["validation"]!=1:
        raise RuntimeError(repr(list(oDesktop.GetMessages(p.GetName(),d.GetName(),0))))
with open(os.path.join(OUT,"routing-portability.json"),"w") as stream:
    json.dump(results,stream,indent=2)
cad.set_variables(d,v,False)
p.SaveAs(os.path.join(OUT,"RotatedFeed.aedt"),True)
oDesktop.CloseProject(p.GetName())
