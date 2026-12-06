"""Minimal AEDT IronPython 2.7 primitives for the crossed-Y builder."""


def attributes(name, material, color, solve_inside, transparency=0):
    return ["NAME:Attributes", "Name:=", name, "Color:=", color,
            "Transparency:=", transparency,
            "PartCoordinateSystem:=", "Global", "MaterialValue:=", '"' + material + '"',
            "SolveInside:=", solve_inside]


def sheet(editor, name, xy, z, color):
    points = [["NAME:PLPoint", "X:=", x, "Y:=", y, "Z:=", z]
              for x, y in xy + xy[:1]]
    segments = [["NAME:PLSegment", "SegmentType:=", "Line",
                 "StartIndex:=", i, "NoOfPoints:=", 2] for i in range(len(xy))]
    editor.CreatePolyline(
        ["NAME:PolylineParameters", "IsPolylineCovered:=", True, "IsPolylineClosed:=", True,
         ["NAME:PolylinePoints"] + points, ["NAME:PolylineSegments"] + segments],
        attributes(name, "copper", color, False))


def set_variables(design, values, create):
    properties = [["NAME:" + key, "Value:=", value] for key, value in values]
    if create:
        for prop in properties:
            prop.extend(["PropType:=", "VariableProp", "UserDef:=", True])
    design.ChangeProperty(["NAME:AllTabs", ["NAME:LocalVariableTab",
                          ["NAME:PropServers", "LocalVariables"],
                          ["NAME:NewProps" if create else "NAME:ChangedProps"] + properties]])


def mm(value):
    return "%.12gmm" % value


def ensure_dielectric(project, name, er, loss):
    definitions = project.GetDefinitionManager()
    if name.lower() in {str(n).lower() for n in definitions.GetProjectMaterialNames()}:
        data = list(definitions.GetManager("Material").GetData(name))
        try:
            saved = (float(data[data.index("permittivity:=")+1]),
                     float(data[data.index("dielectric_loss_tangent:=")+1]))
        except (ValueError, IndexError, TypeError):
            raise RuntimeError("Unable to verify existing material " + name)
        if any(abs(a-b) > 1e-9 for a,b in zip(saved, (er, loss))):
            raise RuntimeError("Existing material does not match: " + name)
        return
    definitions.AddMaterial([
        "NAME:"+name, "CoordinateSystemType:=", "Cartesian", "BulkOrSurfaceType:=", 1,
        ["NAME:PhysicsTypes", "set:=", ["Electromagnetic"]],
        "permittivity:=", str(er), "dielectric_loss_tangent:=", str(loss)])


def sheet_vertices(editor, name):
    return [tuple(map(float, editor.GetVertexPosition(int(i))))
            for i in editor.GetVertexIDsFromObject(name)]


def subtract(editor, target, tool, keep=False):
    editor.Subtract(["NAME:Selections", "Blank Parts:=", target, "Tool Parts:=", tool],
                    ["NAME:SubtractParameters", "KeepOriginals:=", keep])


def unite(editor, names):
    editor.Unite(["NAME:Selections", "Selections:=", ",".join(names)],
                 ["NAME:UniteParameters", "KeepOriginals:=", False])
    return names[0]


def circle(editor, name, xy, z, radius, color):
    editor.CreateCircle(["NAME:CircleParameters", "IsCovered:=", True,
                         "XCenter:=", xy[0], "YCenter:=", xy[1], "ZCenter:=", z,
                         "Radius:=", radius, "WhichAxis:=", "Z", "NumSegments:=", "0"],
                        attributes(name, "vacuum", color, True))


def cylinder(editor, name, xy, z, radius, height, material, color, solve, transparency=0):
    editor.CreateCylinder(["NAME:CylinderParameters", "XCenter:=", xy[0],
                           "YCenter:=", xy[1], "ZCenter:=", z, "Radius:=", radius,
                           "Height:=", height, "WhichAxis:=", "Z", "NumSides:=", "0"],
                          attributes(name, material, color, solve, transparency))
