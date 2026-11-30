"""Set known headers and serialize unknown variables with ezdxf tag writers."""
import io
import ezdxf
from ezdxf.sections.headervars import HEADER_VAR_MAP
from ezdxf.lldxf.tagger import ascii_tags_loader, binary_tags_loader
from ezdxf.lldxf.tagwriter import TagWriter, BinaryTagWriter
from ezdxf.lldxf.types import DXFTag

VALUES = [('$STYLESHEET', [1], 'ZEV_STYLE.ctb', 'AC1015 and later'),
 ('$DIMFRAC', [70], 1, 'AC1015 and later'),
 ('$SOLIDHIST', [280], 1, 'AC1021 and later'),
 ('$DIMFXL', [40], 2.75, 'AC1021 and later'),
 ('$DIMARCSYM', [70], 1, 'AC1021 and later'),
 ('$DIMLTYPE', [6], 'ZEV_DIMLINE', 'AC1021 and later'),
 ('$DIMLTEX1', [6], 'ZEV_EXTONE', 'AC1021 and later'),
 ('$DIMLTEX2', [6], 'ZEV_EXTTWO', 'AC1021 and later'),
 ('$DWFFRAME', [280], 0, 'AC1021 and later'),
 ('$CAMERAHEIGHT', [40], 4.5, 'AC1021 and later'),
 ('$DIMFXLON', [70], 1, 'AC1021 and later'),
 ('$LATITUDE', [40], 12.25, 'AC1021 and later'),
 ('$LONGITUDE', [40], 23.75, 'AC1021 and later'),
 ('$TIMEZONE', [70], 0, 'AC1021 and later'),
 ('$DIMTFILL', [70], 1, 'AC1021 and later'),
 ('$DIMTFILLCLR', [70], 3, 'AC1021 and later'),
 ('$NORTHDIRECTION', [40], 0.375, 'AC1021 and later'),
 ('$SPLFRAME', [70], 1, 'all 7'),
 ('$ATTDIA', [70], 1, 'AC1009 only'),
 ('$COORDS', [70], 2, 'AC1009 only'),
 ('$TITLE', [1], 'ZEV title', 'all 7'),
 ('$SUBJECT', [1], 'ZEV subject', 'all 7'),
 ('$AUTHOR', [1], 'ZEV author', 'all 7'),
 ('$KEYWORDS', [1], 'ZEV keywords', 'all 7'),
 ('$COMMENTS', [1], 'ZEV comments', 'all 7'),
 ('$REVISIONNUMBER', [1], 'ZEV_REV_7', 'all 7'),
 ('$DELOBJ', [70], 0, 'all 7'),
 ('$DIMFIT', [70], 2, 'all 7'),
 ('$DIMUNIT', [70], 4, 'all 7'),
 ('$PICKSTYLE', [70], 3, 'all 7'),
 ('$SAVEIMAGES', [70], 1, 'all 7'),
 ('$VIEWCTR', [10, 20], [2.0, 3.0, 0.0], 'all 7'),
 ('$VIEWSIZE', [40], 12.5, 'all 7'),
 ('$GRIDMODE', [70], 1, 'all 7'),
 ('$SNAPSTYLE', [70], 1, 'all 7'),
 ('$LINMAX', [10, 20], [12.0, 8.0, 0.0], 'all 7'),
 ('$LINMIN', [10, 20], [1.5, 2.5, 0.0], 'all 7')]

def applies(policy, version):
    return policy == 'all 7' or (policy == 'AC1009 only' and version == 'R12') or (policy == 'AC1015 and later' and version != 'R12') or (policy == 'AC1021 and later' and version in {'2007','2010','2013','2018'})

def build(version):
    doc = ezdxf.new('R12' if version == 'R12' else 'R'+version)
    doc.appids.new('ZEV_IDENTITY')
    doc.modelspace().block_record.block.set_xdata('ZEV_IDENTITY', [(1000,'feature_w_header_settings'),(1000,'reference_1')])
    for name in ['ZEV_DIMLINE','ZEV_EXTONE','ZEV_EXTTWO']:
        doc.linetypes.new(name,dxfattribs={'description':'ZEV invented pattern','pattern':[.75,.5,-.25]})
    for name, codes, value, policy in VALUES:
        if name in HEADER_VAR_MAP and applies(policy,version):
            doc.header[name] = value
    return doc

def finish(path, version, encoding):
    dxfversion = {'R12':'AC1009','2000':'AC1015','2004':'AC1018','2007':'AC1021','2010':'AC1024','2013':'AC1027','2018':'AC1032'}[version]
    codec = 'utf8' if dxfversion >= 'AC1021' else 'cp1252'
    if encoding == 'binary':
        tags = list(binary_tags_loader(path.read_bytes()))
        stream = io.BytesIO()
        writer = BinaryTagWriter(stream,dxfversion=dxfversion,encoding=codec)
        writer.write_signature()
    else:
        tags = list(ascii_tags_loader(io.StringIO(path.read_bytes().decode(codec))))
        stream = io.StringIO()
        writer = TagWriter(stream,dxfversion=dxfversion)
    in_header = False
    for tag in tags:
        if tag.code == 2 and tag.value == 'HEADER':
            in_header = True
        if in_header and tag.code == 0 and tag.value == 'ENDSEC':
            for name, codes, value, policy in VALUES:
                if name in HEADER_VAR_MAP or not applies(policy,version):
                    continue
                writer.write_tag(DXFTag(9,name))
                values = value if isinstance(value,list) else [value]
                for code, component in zip(codes,values):
                    writer.write_tag(DXFTag(code,component))
            in_header = False
        writer.write_tag(tag)
    data = stream.getvalue()
    path.write_bytes(data if isinstance(data,bytes) else data.encode(codec))
