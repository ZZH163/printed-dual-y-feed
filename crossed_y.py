"""Parametric, mitered crossed-Y routing for a planar PCB in AEDT IronPython."""
import math

# Values are AEDT expressions in the routing frame. Positive u points to the pad.
DIMENSIONS = (
    ("PadNear", "FeedPinU-PadSide/2"),
    ("YSetback", "FL3+FW1/2-PadNear"),
    ("ArmCenterLen", "FL1-(sqrt(2)-1)*FW1/2"),
    ("BarCenterLen", "FL2-(sqrt(2)-1)*FW1"),
    ("RedViaU", "RedBridgeLen/2-RedViaInset"),
    ("RedTopEnd", "RedViaU-RedViaInset"),
)

def frame(origin, axial, transverse):
    """Map local expressions to board XY using independent signed basis vectors."""
    if (abs(sum(x*x for x in axial)-1)>1e-9 or
        abs(sum(x*x for x in transverse)-1)>1e-9 or
        abs(sum(a*b for a,b in zip(axial,transverse)))>1e-9):
        raise ValueError("Expected an orthonormal in-plane frame")
    def xy(u, v):
        return tuple("(%s)+(%.16g)*(%s)+(%.16g)*(%s)" % (o,a,u,b,v)
                     for o,a,b in zip(origin,axial,transverse))
    return xy

def project(point, origin, axis):
    return sum((p-o)*a for p,o,a in zip(point,origin,axis))

def head():
    # Offset the three centerline segments. Miter intersections set the finished
    # transverse back edge FL2 and long outer flank FL1.
    arm = "ArmCenterLen/sqrt(2)"
    tip = "FW1/(2*sqrt(2))"
    inset = "(sqrt(2)-1)*FW1/2"
    in_u, out_u = "-YSetback-FW1/2", "-YSetback+FW1/2"
    tip_in, tip_out = "-YSetback-"+arm+"-"+tip, "-YSetback-"+arm+"+"+tip
    inner, outer = "BarCenterLen/2-"+inset, "BarCenterLen/2+"+inset
    tip_v_in, tip_v_out = "BarCenterLen/2+"+arm+"-"+tip, "BarCenterLen/2+"+arm+"+"+tip
    return [(tip_in,"-("+tip_v_in+")"), (in_u,"-("+inner+")"), (in_u,inner),
            (tip_in,tip_v_in), (tip_out,tip_v_out), (out_u,outer),
            (out_u,"-("+outer+")"), (tip_out,"-("+tip_v_out+")")]

def route(editor, cad, direct, crossed, top, bottom, board, colors):
    """Draw routing only. The caller supplies the board, frames and stack expressions."""
    yellow, red = colors
    def shape(name, outline, xy, z, color):
        cad.sheet(editor,name,[xy(u,v) for u,v in outline],z,color)
    def strip(name, start, end, width, xy, z, color):
        lo, hi = "-("+width+")/2", "("+width+")/2"
        shape(name,[(start,lo),(end,lo),(end,hi),(start,hi)],xy,z,color)
    shape("Yellow_Y",head(),direct,top,yellow)
    shape("Red_Y",head(),crossed,top,red)
    strip("Yellow_Stem","-YSetback","PadNear","FW2",direct,top,yellow)
    strip("Yellow_Pad","PadNear","FeedPinU+PadSide/2","PadSide",direct,top,yellow)
    cad.unite(editor,["Yellow_Y","Yellow_Stem","Yellow_Pad"])
    strip("Red_Stem","-YSetback","-RedTopEnd","FW2",crossed,top,red)
    cad.unite(editor,["Red_Y","Red_Stem"])
    strip("Red_Pad","PadNear","FeedPinU+PadSide/2","PadSide",crossed,top,red)
    strip("Red_Launch","RedTopEnd","PadNear","FW2",crossed,top,red)
    cad.unite(editor,["Red_Pad","Red_Launch"])
    strip("Red_Bridge","-RedBridgeLen/2","RedBridgeLen/2","RedBridgeW",crossed,bottom,red)
    for name,u in (("Red_ViaN","-RedViaU"),("Red_ViaP","RedViaU")):
        cad.cylinder(editor,name,crossed(u,"0mm"),bottom,"RedViaR",
                     "(%s)-(%s)" % (top,bottom),"copper",red,False)
        cad.subtract(editor,board,name,True)
    return ["Yellow_Y","Red_Y","Red_Pad","Red_Bridge"]

def edges(points):
    return list(zip(points,points[1:]+points[:1]))

def point_segment(point, a, b):
    dx,dy = b[0]-a[0],b[1]-a[1]
    t = max(0,min(1,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy)))
    return math.hypot(point[0]-a[0]-t*dx,point[1]-a[1]-t*dy)

def inside(point, polygon):
    x,y = point[:2]
    return sum(1 for a,b in edges(polygon) if (a[1]>y)!=(b[1]>y)
               and x<a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1]))%2==1

def cross(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])

def clearance(first, second):
    """True planar clearance between two simple, ordered straight-edged polygons."""
    if inside(first[0],second) or inside(second[0],first) or any(
        cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0
        for a,b in edges(first) for c,d in edges(second)):
        return 0.0
    return min(min(point_segment(p,a,b) for p in first for a,b in edges(second)),
               min(point_segment(p,a,b) for p in second for a,b in edges(first)))

def coax(editor, cad, name, center, top, bottom, ground_z, port_z, board,
         ground, radiator, dielectric_material, color, shield_z=None):
    """Build a parametric coax and layer openings. Return the annular port sheet.

    center is the same expression pair used for the corresponding pad.
    bottom is the board underside. shield_z defaults to the radiator plane.
    For feed designs whose shields end at ground, pass shield_z=ground_z.
    radiator may be None if the selected axis crosses no radiator copper.
    """
    if shield_z is None:
        shield_z=bottom
    pin,shield,dielectric=(name+x for x in ("_Pin","_Shield","_PTFE"))
    height=lambda end,start: "(%s)-(%s)" % (end,start)
    cad.cylinder(editor,pin,center,port_z,"CoaxPinR",height(top,port_z),"copper",color,False)
    bore=name+"_BoardBore"
    cad.cylinder(editor,bore,center,bottom,"PinDrillR",height(top,bottom),"vacuum",color,True)
    cad.subtract(editor,board,bore)
    cad.cylinder(editor,shield,center,port_z,"ShieldR",height(shield_z,port_z),"copper",color,False)
    cad.cylinder(editor,dielectric,center,port_z,"CoaxDielectricR",height(shield_z,port_z),
                 dielectric_material,"(237 231 213)",True,0.5)
    cad.subtract(editor,shield,dielectric,True)
    cad.subtract(editor,dielectric,pin,True)
    def hole(tool,target,z,radius):
        cad.circle(editor,tool,center,z,radius,color)
        cad.subtract(editor,target,tool)
    if radiator:
        hole(name+"_RingHole",radiator,bottom,"CoaxDielectricR")
    ground_radius="CoaxDielectricR" if shield_z==ground_z else "ShieldR"
    hole(name+"_GroundHole",ground,ground_z,ground_radius)
    port=name+"_Aperture"
    cad.circle(editor,port,center,port_z,"CoaxDielectricR","(180 198 211)")
    hole(name+"_PortHole",port,port_z,"CoaxPinR")
    return port

def lumped_port(editor, boundary, name, aperture, center, port_z, outer_r, pin_r):
    """Assign a modal lumped port with endpoints snapped to the annular edges."""
    faces=list(map(int,editor.GetFaceIDs(aperture)))
    if len(faces)!=1:
        raise RuntimeError("Expected one annular aperture face: "+aperture)
    def endpoint(radius):
        return ["%.12gmm" % (center[0]+radius),"%.12gmm" % center[1],"%.12gmm" % port_z]
    boundary.AssignLumpedPort(["NAME:"+name,"Faces:=",faces,"DoDeembed:=",False,
        "RenormalizeAllTerminals:=",True,["NAME:Modes",["NAME:Mode1","ModeNum:=",1,
        "UseIntLine:=",True,["NAME:IntLine","Coordinate System:=","Global",
        "Start:=",endpoint(outer_r),"End:=",endpoint(pin_r)],"AlignmentGroup:=",0,
        "CharImp:=","Zpi","RenormImp:=","50ohm"]],"ShowReporterFilter:=",False,
        "ReporterFilter:=",[True],"Impedance:=","50ohm"])
