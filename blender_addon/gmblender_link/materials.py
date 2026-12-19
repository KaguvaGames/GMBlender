# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""Reads the usual node set-ups of a material as basic PBR values: a Principled BSDF (or Emission, Diffuse) with image
textures, colour attributes, a normal map, and multiplications by a constant. Anything else is reported in "warn"."""


class _Reader:
    def __init__(self):
        self.images = {}      # use -> (Image, channel)
        self.vcol = False
        self.warn = []
        self.nearest = False
        self.clamp = False
        self.uv = None        # (scale x, scale y, offset x, offset y, rotation)

    def note(self, text):
        if text not in self.warn and len(self.warn) < 8:
            self.warn.append(text)

    def source(self, socket):
        """The node and output behind a socket, through reroutes."""
        for _ in range(50):
            if not socket.is_linked or not socket.links:
                return None, None
            link = socket.links[0]
            if link.is_muted:
                return None, None
            node = link.from_node
            if node.bl_idname == "NodeReroute":
                socket = node.inputs[0]
                continue
            return node, link.from_socket
        return None, None

    def image(self, node, use, channel):
        if node.image is None:
            return
        self.images[use] = (node.image, channel)
        self.nearest |= node.interpolation == "Closest"
        self.clamp |= node.extension in ("EXTEND", "CLIP")
        mapping, _ = self.source(node.inputs["Vector"])
        if mapping is not None and mapping.bl_idname == "ShaderNodeMapping":
            loc, rot, scale = (mapping.inputs[n].default_value for n in ("Location", "Rotation", "Scale"))
            found = (scale[0], scale[1], loc[0], loc[1], rot[2])
            if self.uv not in (None, found):
                self.note("several Mapping nodes: the first one is used for every texture")
            self.uv = self.uv or found
            mapping, _ = self.source(mapping.inputs["Vector"])
        if mapping is not None and mapping.bl_idname not in ("ShaderNodeTexCoord", "ShaderNodeUVMap"):
            self.note("%s on a texture's Vector is ignored" % mapping.bl_label)

    def colour(self, socket, use):
        """The constant that multiplies what the textures give."""
        node, _ = self.source(socket)
        if node is None:
            return list(socket.default_value)[:3]
        kind = node.bl_idname
        if kind == "ShaderNodeTexImage":
            self.image(node, use, "rgb")
            return [1.0, 1.0, 1.0]
        if kind in ("ShaderNodeVertexColor", "ShaderNodeAttribute"):
            self.vcol = True
            return [1.0, 1.0, 1.0]
        if kind == "ShaderNodeRGB":
            return list(node.outputs[0].default_value)[:3]
        if kind in ("ShaderNodeMix", "ShaderNodeMixRGB"):
            mix = kind == "ShaderNodeMix"
            if (not mix or node.data_type == "RGBA") and node.blend_type == "MULTIPLY":
                a, b = (node.inputs[6], node.inputs[7]) if mix else (node.inputs[1], node.inputs[2])
                x, y = self.colour(a, use), self.colour(b, use)
                return [i * j for i, j in zip(x, y)]
        self.note("%s (%s) can't be sent live" % (node.bl_label, use))
        for i in node.inputs:     # the first image behind it is better than nothing
            n, _ = self.source(i)
            if n is not None and n.bl_idname == "ShaderNodeTexImage":
                self.image(n, use, "rgb")
                return [1.0, 1.0, 1.0]
        return list(socket.default_value)[:3]

    def number(self, socket, use):
        node, out = self.source(socket)
        if node is None:
            return float(socket.default_value)
        kind = node.bl_idname
        if kind == "ShaderNodeTexImage":
            self.image(node, use, "a" if out.name == "Alpha" else "r")
            return 1.0
        if kind == "ShaderNodeSeparateColor":
            channel = {"Red": "r", "Green": "g", "Blue": "b"}.get(out.name, "r")
            node, _ = self.source(node.inputs[0])
            if node is not None and node.bl_idname == "ShaderNodeTexImage":
                self.image(node, use, channel)
                return 1.0
        elif kind == "ShaderNodeValue":
            return float(node.outputs[0].default_value)
        elif kind == "ShaderNodeMath" and node.operation == "MULTIPLY":
            return self.number(node.inputs[0], use) * self.number(node.inputs[1], use)
        elif kind in ("ShaderNodeVertexColor", "ShaderNodeAttribute") and out.name == "Alpha":
            self.vcol = True
            return 1.0
        self.note("%s (%s) can't be sent live" % (node.bl_label if node else "A node", use))
        return float(socket.default_value)

    def alpha(self, socket):
        """(value, mode, cutoff): the same rules as Blender's glTF exporter."""
        node, _ = self.source(socket)
        if node is None:
            value = float(socket.default_value)
            return value, "OPAQUE" if value >= 1.0 else "BLEND", 0.5
        if node.bl_idname == "ShaderNodeMath":
            if node.operation == "ROUND":
                return self.number(node.inputs[0], "alpha"), "MASK", 0.5
            if node.operation == "GREATER_THAN":
                return self.number(node.inputs[0], "alpha"), "MASK", float(node.inputs[1].default_value)
            if node.operation == "SUBTRACT" and not node.inputs[0].is_linked:
                less, _ = self.source(node.inputs[1])
                if less is not None and less.bl_idname == "ShaderNodeMath" and less.operation == "LESS_THAN":
                    return self.number(less.inputs[0], "alpha"), "MASK", float(less.inputs[1].default_value)
        return self.number(socket, "alpha"), "BLEND", 0.5


def read(mat):
    """(description, {use: (Image, channel)})"""
    r = _Reader()
    d = {"name": mat.name, "base": [0.8, 0.8, 0.8, 1.0], "metal": 0.0, "rough": 0.5, "spec": 0.5, "glow": [0.0, 0.0, 0.0],
         "alpha": "OPAQUE", "cutoff": 0.5, "two": not mat.use_backface_culling, "unlit": False, "bump": 1.0}
    tree = mat.node_tree
    shader = None
    if tree is not None:
        out = tree.get_output_node("ALL") or tree.get_output_node("EEVEE") or tree.get_output_node("CYCLES")
        if out is not None:
            shader, _ = r.source(out.inputs["Surface"])
    kind = shader.bl_idname if shader is not None else ""
    if kind == "ShaderNodeBsdfPrincipled":
        i = shader.inputs
        d["base"][:3] = r.colour(i["Base Color"], "base")
        d["metal"] = r.number(i["Metallic"], "metal")
        d["rough"] = r.number(i["Roughness"], "rough")
        d["spec"] = r.number(i["Specular IOR Level"], "spec")
        d["base"][3], d["alpha"], d["cutoff"] = r.alpha(i["Alpha"])
        strength = r.number(i["Emission Strength"], "glow strength")
        d["glow"] = [c * strength for c in r.colour(i["Emission Color"], "glow")] if strength > 0 else [0.0, 0.0, 0.0]
        normal, _ = r.source(i["Normal"])
        if normal is not None:
            if normal.bl_idname == "ShaderNodeNormalMap" and normal.space == "TANGENT":
                d["bump"] = r.number(normal.inputs["Strength"], "bump strength")
                r.colour(normal.inputs["Color"], "normal")
            else:
                r.note("%s (normal) can't be sent live" % normal.bl_label)
        for name in ("Transmission Weight", "Coat Weight", "Sheen Weight", "Subsurface Weight"):
            s = i.get(name)
            if s is not None and (s.is_linked or s.default_value > 0):
                r.note("%s is not shown in the game" % name.replace(" Weight", ""))
    elif kind == "ShaderNodeEmission":
        strength = r.number(shader.inputs["Strength"], "glow strength")
        d["base"][:3] = [c * strength for c in r.colour(shader.inputs["Color"], "base")]
        d["unlit"] = True
    elif kind == "ShaderNodeBsdfDiffuse":
        d["base"][:3] = r.colour(shader.inputs["Color"], "base")
        d["rough"], d["spec"] = 1.0, 0.0
    else:
        d["base"] = list(mat.diffuse_color)
        d["metal"], d["rough"] = mat.metallic, mat.roughness
        if tree is not None:
            r.note("%s is not a Principled BSDF: the viewport colour is used" % (shader.bl_label if shader else "The material"))
    for use in ("spec", "glow strength", "bump strength"):
        if r.images.pop(use, None):
            r.note("an image on %s is ignored" % use)
    alpha = r.images.pop("alpha", None)
    if alpha is not None:
        base = r.images.get("base")
        if base is None and alpha[1] == "a":
            r.images["alpha"] = alpha
        elif base is not None and base[0] == alpha[0] and alpha[1] == "a":
            d["texalpha"] = True
        else:
            r.note("alpha from another image than the base colour is ignored")
            d["alpha"] = "OPAQUE"
        if "alpha" in r.images:
            # only the alpha of a picture: it becomes the base picture, its colours unused
            r.images["base"] = r.images.pop("alpha")
            d["texalpha"] = d["onlyalpha"] = True
    d["vcol"], d["nearest"], d["edge"] = r.vcol, r.nearest, r.clamp
    if r.uv:
        d["uv"] = [float(x) for x in r.uv]
    if r.warn:
        d["warn"] = r.warn
    return d, r.images
