"""A bpy stand-in just rich enough to build a shader node group.

Models the parts shader_pack touches: node_groups, nodes, links, and the 4.x
node tree interface (panels + sockets). Records everything so tests can assert
on the resulting graph.
"""
import os
import sys
import types


# Real sockets always have a default_value; None would be unrepresentative and
# would hide bugs that only show up on plausible data.
_SOCKET_DEFAULTS = {
    'Base Color': (0.8, 0.8, 0.8, 1.0),
    'Color':      (0.8, 0.8, 0.8, 1.0),
    'Color1':     (0.5, 0.5, 0.5, 1.0),
    'Color2':     (0.5, 0.5, 0.5, 1.0),
    'Emission Color': (0.0, 0.0, 0.0, 1.0),
    'Emission Strength': 0.0,
    'Normal':     (0.0, 0.0, 0.0),
    'Vector':     (0.0, 0.0, 0.0),
    'Alpha':      1.0,
    'Roughness':  0.5,
    'Metallic':   0.0,
    'IOR':        1.45,
    'Strength':   1.0,
    'Fac':        0.5,
}


class Socket:
    def __init__(self, name, node, is_output, socket_type=None):
        self.name, self.node, self.is_output = name, node, is_output
        self.socket_type = socket_type
        self.default_value = _SOCKET_DEFAULTS.get(name, 0.0)
        self.links = []

    @property
    def is_linked(self):
        return bool(self.links)

    @property
    def type(self):
        # Enough for the shader-combinator walk in detect_shader_type.
        return 'SHADER' if self.name in ('BSDF', 'Shader', 'Surface') else 'VALUE'

    def __repr__(self):
        side = 'out' if self.is_output else 'in'
        return f"<{self.node.bl_idname}.{side}[{self.name}]>"


class Link:
    def __init__(self, from_socket, to_socket):
        self.from_socket, self.to_socket = from_socket, to_socket
        self.from_node, self.to_node = from_socket.node, to_socket.node

    def __iter__(self):
        # so tests can still unpack a link as (from_socket, to_socket)
        return iter((self.from_socket, self.to_socket))

    def __repr__(self):
        return f"<Link {self.from_socket} -> {self.to_socket}>"


class SocketCollection:
    def __init__(self): self._items = []
    def add(self, s): self._items.append(s); return s
    def get(self, name, default=None):
        for s in self._items:
            if s.name == name: return s
        return default
    def __getitem__(self, key):
        if isinstance(key, int): return self._items[key]
        s = self.get(key)
        if s is None:
            raise KeyError(f"{key!r} not in {[x.name for x in self._items]}")
        return s
    def __iter__(self): return iter(self._items)
    def __len__(self): return len(self._items)


# bl_idname -> node.type, the short enum the addon actually branches on.
_NODE_TYPES = {
    'ShaderNodeBsdfPrincipled': 'BSDF_PRINCIPLED',
    'ShaderNodeEmission':       'EMISSION',
    'ShaderNodeTexImage':       'TEX_IMAGE',
    'ShaderNodeNormalMap':      'NORMAL_MAP',
    'ShaderNodeSeparateColor':  'SEPCOLOR',
    'ShaderNodeSeparateRGB':    'SEPRGB',
    'ShaderNodeCombineColor':   'COMBCOLOR',
    'ShaderNodeCombineRGB':     'COMBRGB',
    'ShaderNodeMixRGB':         'MIX_RGB',
    'ShaderNodeMath':           'MATH',
    'ShaderNodeVectorMath':     'VECT_MATH',
    'ShaderNodeGroup':          'GROUP',
    'ShaderNodeMixShader':      'MIX_SHADER',
    'ShaderNodeAddShader':      'ADD_SHADER',
    'ShaderNodeOutputMaterial': 'OUTPUT_MATERIAL',
    'NodeGroupInput':           'GROUP_INPUT',
    'NodeGroupOutput':          'GROUP_OUTPUT',
    'NodeReroute':              'REROUTE',
}

# Socket layout per node type: (inputs, outputs)
_NODE_SOCKETS = {
    'ShaderNodeBsdfPrincipled': (
        ['Base Color', 'Metallic', 'Roughness', 'IOR', 'Alpha', 'Normal',
         'Emission Color', 'Emission Strength'], ['BSDF']),
    'ShaderNodeEmission':       (['Color', 'Strength'], ['Emission']),
    'ShaderNodeOutputMaterial': (['Surface', 'Volume', 'Displacement'], []),
    'ShaderNodeMixShader':      (['Fac', 'Shader', 'Shader_001'], ['Shader']),
    'ShaderNodeSeparateColor': (['Color'], ['Red', 'Green', 'Blue']),
    'ShaderNodeCombineColor':  (['Red', 'Green', 'Blue'], ['Color']),
    'ShaderNodeSeparateRGB':   (['Image'], ['R', 'G', 'B']),
    'ShaderNodeCombineRGB':    (['R', 'G', 'B'], ['Image']),
    'ShaderNodeMath':          (['Value', 'Value_001', 'Value_002'], ['Value']),
    'ShaderNodeVectorMath':    (['Vector', 'Vector_001', 'Vector_002'], ['Vector']),
    'ShaderNodeMixRGB':        (['Fac', 'Color1', 'Color2'], ['Color']),
    'ShaderNodeNormalMap':     (['Strength', 'Color'], ['Normal']),
    'ShaderNodeTexImage':      (['Vector'], ['Color', 'Alpha']),
    'ShaderNodeGroup':         ([], []),
    'NodeReroute':             (['Input'], ['Output']),
}


class Node:
    def __init__(self, bl_idname, tree):
        self.bl_idname = bl_idname
        self.type = _NODE_TYPES.get(bl_idname, 'CUSTOM')
        self.tree = tree
        self.name = bl_idname
        self.label = ''
        self.location = (0.0, 0.0)
        self.width = 140.0
        self.inputs = SocketCollection()
        self.outputs = SocketCollection()
        self._node_tree = None
        self.is_active_output = (bl_idname == 'ShaderNodeOutputMaterial')
        self._props = {}
        ins, outs = _NODE_SOCKETS.get(bl_idname, ([], []))
        for n in ins:  self.inputs.add(Socket(n, self, False))
        for n in outs: self.outputs.add(Socket(n, self, True))
        # Group IO nodes mirror the tree interface
        if bl_idname == 'NodeGroupInput':
            for item in tree.interface._sockets('INPUT'):
                self.outputs.add(Socket(item.name, self, True, item.socket_type))
        elif bl_idname == 'NodeGroupOutput':
            for item in tree.interface._sockets('OUTPUT'):
                self.inputs.add(Socket(item.name, self, False, item.socket_type))

    # Custom properties, e.g. node["mtk_warnings"]
    def __setitem__(self, k, v): self._props[k] = v
    def __getitem__(self, k): return self._props[k]
    def get(self, k, default=None): return self._props.get(k, default)
    def __delitem__(self, k): del self._props[k]

    @property
    def node_tree(self):
        return self._node_tree

    @node_tree.setter
    def node_tree(self, group):
        """Assigning a group populates the instance's sockets, as Blender does.

        Real Blender derives a group node's sockets from the group interface the
        moment node_tree is set. Modelling that here is what lets
        shader_pack.add_group_node work unchanged.
        """
        self._node_tree = group
        if group is None:
            return
        for item in group.interface._sockets('INPUT'):
            s = self.inputs.get(item.name) or self.inputs.add(
                Socket(item.name, self, False, item.socket_type))
            s.default_value = item.default_value
        for item in group.interface._sockets('OUTPUT'):
            if self.outputs.get(item.name) is None:
                self.outputs.add(Socket(item.name, self, True, item.socket_type))

    #: kept for tests that bound a group explicitly before this was a property
    bind_group = node_tree.fset

    def __repr__(self): return f"<Node {self.bl_idname} {self.name!r}>"


class Nodes:
    def __init__(self, tree): self.tree = tree; self._items = []
    def new(self, bl_idname):
        n = Node(bl_idname, self.tree)
        # Blender uniquifies node names on collision; several places rely on it.
        base, i, final = bl_idname, 1, bl_idname
        while any(x.name == final for x in self._items):
            final = f"{base}.{i:03d}"; i += 1
        n.name = final
        self._items.append(n)
        return n
    def get(self, name, default=None):
        for n in self._items:
            if n.name == name: return n
        return default
    def remove(self, node):
        if node in self._items: self._items.remove(node)
    def __getitem__(self, key):
        n = self.get(key) if isinstance(key, str) else self._items[key]
        if n is None: raise KeyError(key)
        return n
    def __iter__(self): return iter(self._items)
    def __len__(self): return len(self._items)


class Links:
    def __init__(self): self._items = []
    def new(self, a, b):
        assert a.is_output, f"link source must be an output, got {a}"
        assert not b.is_output, f"link target must be an input, got {b}"
        link = Link(a, b)
        # An input socket takes one link; a new one replaces the old, as in Blender.
        for old in list(b.links):
            b.links.remove(old)
            if old in self._items: self._items.remove(old)
        b.links.append(link)
        a.links.append(link)
        self._items.append(link)
        return link
    def remove(self, link):
        for coll in (link.from_socket.links, link.to_socket.links, self._items):
            if link in coll:
                coll.remove(link)
    def __iter__(self): return iter(self._items)
    def __len__(self): return len(self._items)


# Exactly what Blender 4.3's NodeTreeInterface.new_socket() accepts. Subtyped
# variants (NodeSocketFloatFactor and friends) are RNA result types, not valid
# arguments, and real Blender raises TypeError on them. Enforced here so the
# offline tests fail the same way instead of passing a group that cannot build.
VALID_SOCKET_TYPES = (
    'NodeSocketBool', 'NodeSocketVector', 'NodeSocketInt',
    'NodeSocketShader', 'NodeSocketFloat', 'NodeSocketColor',
)

# Float subtypes Blender accepts on an interface socket. The API reference
# renders this enum as just ('DEFAULT',), which is incomplete; this list is what
# the UI actually offers.
VALID_FLOAT_SUBTYPES = (
    'NONE', 'FACTOR', 'PERCENTAGE', 'ANGLE', 'TIME', 'TIME_ABSOLUTE',
    'DISTANCE', 'WAVELENGTH', 'COLOR_TEMPERATURE',
)


class InterfaceItem:
    def __init__(self, name, kind, **kw):
        self.name, self.item_type = name, kind
        self.description = kw.get('description', '')
        self.in_out = kw.get('in_out')
        self.socket_type = kw.get('socket_type')
        self.parent = kw.get('parent')
        self.default_closed = kw.get('default_closed')
        self.default_value = None
        self.min_value = self.max_value = None
        self._subtype = 'DEFAULT'

    @property
    def subtype(self):
        return self._subtype

    @subtype.setter
    def subtype(self, value):
        # Blender raises TypeError for an unknown enum value; mirror that so a
        # typo surfaces offline. shader_pack catches it and falls back, so this
        # never breaks a build — it just gets reported.
        if value not in VALID_FLOAT_SUBTYPES:
            raise TypeError(
                f"enum {value!r} not found in {VALID_FLOAT_SUBTYPES}")
        self._subtype = value


class Interface:
    def __init__(self): self.items_tree = []
    def new_socket(self, name, *, description="", in_out='INPUT',
                   socket_type='DEFAULT', parent=None):
        if socket_type not in VALID_SOCKET_TYPES:
            raise TypeError(
                f"NodeTreeInterface.new_socket(): error with keyword argument "
                f'"socket_type" - enum {socket_type!r} not found in '
                f"{VALID_SOCKET_TYPES}")
        it = InterfaceItem(name, 'SOCKET', description=description,
                           in_out=in_out, socket_type=socket_type, parent=parent)
        self.items_tree.append(it); return it
    def new_panel(self, name, *, description="", default_closed=False):
        it = InterfaceItem(name, 'PANEL', description=description,
                           default_closed=default_closed)
        self.items_tree.append(it); return it
    def _sockets(self, in_out):
        return [i for i in self.items_tree
                if i.item_type == 'SOCKET' and i.in_out == in_out]


class NodeTree:
    def __init__(self, name, type_):
        self.name, self.bl_idname = name, type_
        self.interface = Interface()
        self.nodes = Nodes(self)
        self.links = Links()
        self._props = {}
    def get(self, k, default=None): return self._props.get(k, default)
    def __setitem__(self, k, v): self._props[k] = v
    def __getitem__(self, k): return self._props[k]


class Image:
    def __init__(self, name, filepath='', source='FILE'):
        self.name, self.filepath, self.source = name, filepath, source
        self.alpha_mode = 'STRAIGHT'
        self.colorspace_settings = types.SimpleNamespace(name='sRGB')
        self.size = (256, 256)
    def __repr__(self): return f"<Image {self.name!r}>"


class Material:
    """Just enough of bpy.types.Material for the readers."""
    def __init__(self, name):
        self.name = name
        self.use_nodes = True
        self.node_tree = NodeTree(name + "_tree", 'ShaderNodeTree')

    def add_output(self):
        return self.node_tree.nodes.new('ShaderNodeOutputMaterial')


class Collection(dict):
    def new(self, name, *a, **kw):
        obj = self._factory(name, *a, **kw)
        base, i, final = name, 1, name
        while final in self:
            final = f"{base}.{i:03d}"; i += 1
        obj.name = final
        self[final] = obj
        return obj
    def remove(self, obj): self.pop(getattr(obj, 'name', obj), None)


class NodeGroups:
    def __init__(self): self._items = {}
    def new(self, name, type_):
        # emulate Blender's uniquifying
        base, i, final = name, 1, name
        while final in self._items:
            final = f"{base}.{i:03d}"; i += 1
        t = NodeTree(final, type_); self._items[final] = t; return t
    def get(self, name, default=None): return self._items.get(name, default)
    def remove(self, tree): self._items.pop(tree.name, None)
    def __contains__(self, name): return name in self._items
    def __len__(self): return len(self._items)
    def keys(self): return self._items.keys()


class Materials(Collection):
    _factory = staticmethod(lambda name: Material(name))


class Images(Collection):
    _factory = staticmethod(lambda name, **kw: Image(name, **kw))


def install(version=(4, 3, 0)):
    """Register the fake bpy (and a stub for the addon's i18n) in sys.modules."""
    bpy = types.ModuleType("bpy")
    bpy.app = types.SimpleNamespace(version=version,
                                    translations=types.SimpleNamespace(locale='en_US'))
    bpy.data = types.SimpleNamespace(node_groups=NodeGroups(),
                                     materials=Materials(),
                                     images=Images())
    bpy.path = types.SimpleNamespace(abspath=lambda p: p)

    class _PG: pass

    # Real submodules, not attributes: addon code writes
    # `from bpy.props import EnumProperty`, which needs sys.modules entries.
    bpy_types = types.ModuleType("bpy.types")
    for _n in ('PropertyGroup', 'Operator', 'Panel', 'Menu', 'UIList', 'Node',
               'NodeTree', 'Material', 'Image', 'Collection'):
        setattr(bpy_types, _n, type(_n, (_PG,), {}))

    bpy_props = types.ModuleType("bpy.props")
    for _n in ('StringProperty', 'BoolProperty', 'IntProperty', 'FloatProperty',
               'EnumProperty', 'PointerProperty', 'CollectionProperty',
               'FloatVectorProperty'):
        setattr(bpy_props, _n, (lambda **kw: kw))

    bpy_utils = types.ModuleType("bpy.utils")
    bpy_utils.register_class = lambda c: None
    bpy_utils.unregister_class = lambda c: None
    bpy_utils.user_resource = lambda *a, **k: os.path.expanduser("~")

    bpy.types, bpy.props, bpy.utils = bpy_types, bpy_props, bpy_utils
    bpy.ops = types.SimpleNamespace()
    bpy.__path__ = []          # makes `bpy` importable as a package

    sys.modules['bpy'] = bpy
    sys.modules['bpy.types'] = bpy_types
    sys.modules['bpy.props'] = bpy_props
    sys.modules['bpy.utils'] = bpy_utils
    return bpy
