"""Use generated scene assets to exercise both directions through the public API."""
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from converter import convert_file
from convert_models import IDENTITY, P, Writer
from convert_preserved import shape
from inspect_nif import Nif
from shader_animation import validate_sequence_binding


def light_scene(path, version, typ, parameters=None, target=1, selector=0):
    writer = Writer(bs=version)
    writer.add('NiNode', writer.av('Scene', IDENTITY) + P('Ii', 1, 1))
    count = 16 if typ == 'NiSpotLight' else 13
    parameters = [1.] * count if parameters is None else parameters
    writer.add(typ, writer.av('Lamp', IDENTITY, ctrl=2) + P(f'{len(parameters)}f', *parameters))
    writer.add('NiLightDimmerController', P('iH4fii', 3, 108, 1., 0., 0., 1., target, 4))
    writer.add('NiLightColorController', P('iH4fiiH', 6, 108, 1., 0., 0., 1., 1, 5, selector))
    writer.add('NiFloatInterpolator', P('fi', 1., -1))
    writer.add('NiPoint3Interpolator', P('3fi', 1., 0., 0., -1))
    writer.add('NiLightRadiusController', P('iH4fii', -1, 108, 1., 0., 0., 1., 1, 4))
    writer.save(path)


class LightControllerTests(unittest.TestCase):
    def test_static_spotlight_preserves_extra_reference_after_reindexing(self):
        with tempfile.TemporaryDirectory() as td:
            src, dst = Path(td)/'input/src.nif', Path(td)/'output/converted.nif'
            writer = Writer(bs=155)
            writer.add('NiNode', writer.av('Root', IDENTITY) + P('Ii', 1, 2))
            writer.add('NiIntegerExtraData', P('iI', writer.sid('Tag'), 117))
            writer.add('NiSpotLight', writer.av('Lamp', IDENTITY, extra=(1,)) + P('16f', *range(16)))
            writer.save(src)
            convert_file(src, dst, collision=False)
            target = Nif(dst)
            node, light = target.inspect()
            self.assertEqual(node['children'], [light['id']])
            self.assertEqual(target.blocks[light['extra'][0]], writer.blocks[1][1])
            self.assertEqual(light['light_parameters'], tuple(range(16)))

    def test_complete_lights_preserved_in_both_directions(self):
        for version, direction in ((155, '76-to-4'), (130, '4-to-76')):
            for typ in ('NiSpotLight', 'NiPointLight'):
                with self.subTest(version=version, typ=typ), tempfile.TemporaryDirectory() as td:
                    src, dst = Path(td)/'input/src.nif', Path(td)/'output/converted.nif'
                    light_scene(src, version, typ)
                    convert_file(src, dst, direction=direction, collision=False)
                    original, target = Nif(src), Nif(dst)
                    self.assertEqual(target.bs, 130 if version == 155 else 155)
                    self.assertEqual(original.inspect()[1]['light_parameters'], target.inspect()[1]['light_parameters'])
                    self.assertEqual(original.blocks, target.blocks)
                    with self.assertRaises(ValueError):
                        validate_sequence_binding(target, 5, 3, ['Lamp', '', 'NiLightColorController', 'Ambient', ''])

    def test_invalid_lights_cannot_publish(self):
        for options in ({'target':0}, {'selector':2}, {'parameters':[math.nan]*16}, {'parameters':[1.]*17}):
            with self.subTest(options=options), tempfile.TemporaryDirectory() as td:
                src, dst = Path(td)/'input/src.nif', Path(td)/'output/converted.nif'
                light_scene(src, 155, 'NiSpotLight', **options)
                with self.assertRaises(ValueError):
                    convert_file(src, dst, collision=False)
                self.assertFalse(dst.exists())


class PackedVertexValidationTests(unittest.TestCase):
    def test_nonfinite_fields_and_unused_position_padding(self):
        for scalar in ('e', 'f'):
            for tangents in (False, True):
                # UV follows packed normals, leaving non-floating bytes between fields.
                unit = struct.calcsize('<'+scalar)
                pos_size = 4*unit
                uv_offset = pos_size+4+(4 if tangents else 0)
                stride = uv_offset+4
                attrs = 1|2|8|(16 if tangents else 0)|(0x400 if scalar=='f' else 0)
                desc = stride//4 | (uv_offset//4)<<8 | (pos_size//4)<<16 | attrs<<44
                if tangents:
                    desc |= (pos_size//4+1)<<20
                for offset in (0, 3*unit, uv_offset, uv_offset+2):
                    with self.subTest(scalar=scalar, tangents=tangents, offset=offset), tempfile.TemporaryDirectory() as td:
                        vertex = bytearray(stride)
                        struct.pack_into('<'+(scalar if offset<uv_offset else 'e'),vertex,offset,math.inf)
                        writer = Writer(bs=155)
                        block = writer.av('Triangle', IDENTITY) + P('10f', *([0.]*10))
                        data = bytes(vertex)*3 + P('3H', 0,1,2)
                        writer.add('BSTriShape', block + P('iiiQIHI',-1,-1,-1,desc,1,3,len(data)) + data)
                        src = Path(td)/'shape.nif'
                        writer.save(src)
                        if not tangents and offset == 3*unit:
                            self.assertEqual(shape(Nif(src), 0)['vertices'], 3)
                        else:
                            with self.assertRaisesRegex(ValueError, '非有限'):
                                shape(Nif(src), 0)
