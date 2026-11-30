"""Author literal MTEXT variants with explicit version applicability."""
import ezdxf
from ezdxf.entities.mtext import MTextColumns

TEXTS = [('F220_mtext_attach_3', 'ZEV anchor three'),
 ('F221_mtext_attach_6', 'ZEV anchor six'),
 ('F222_mtext_attach_7', 'ZEV anchor seven'),
 ('F223_mtext_attach_8', 'ZEV anchor eight'),
 ('F224_mtext_attach_9', 'ZEV anchor nine'),
 ('F225_mtext_font_name', '\\fZEV Sans|b1|i0|c0|p34;ZEV note'),
 ('F226_mtext_font_file', '\\Fzevfont.shx;ZEV note'),
 ('F227_mtext_tracking', '\\T1.25;ZEV note'),
 ('F228_mtext_backslash', 'ZEV\\\\note'),
 ('F229_mtext_underline', '\\LZEV under\\l ZEV plain'),
 ('F230_mtext_oblique', '\\Q12;ZEV note'),
 ('F231_mtext_multibyte', 'ZEV \\M+18140 note'),
 ('F232_mtext_column_break', 'ZEV first\\NZEV second'),
 ('F233_mtext_true_color', '\\c16711680;ZEV note'),
 ('F234_mtext_overline', '\\OZEV over\\o ZEV plain'),
 ('F235_mtext_nonbreaking_space', 'ZEV\\~note'),
 ('F236_mtext_closing_brace', 'ZEV\\}note'),
 ('F237_mtext_strikethrough', '\\KZEV struck\\k ZEV plain'),
 ('F238_mtext_code_d_lower', '\\dZEV note'),
 ('F239_mtext_code_d_upper', '\\DZEV note')]

def build(version):
    doc = ezdxf.new('R12' if version == 'R12' else 'R'+version)
    for name, _ in TEXTS:
        doc.layers.new(name)
    doc.layers.new('F240_mtext_static_columns')
    doc.appids.new('ZEV_IDENTITY')
    doc.modelspace().block_record.block.set_xdata('ZEV_IDENTITY', [(1000,'feature_r_mtext_variants'),(1000,'reference_1')])
    if version == 'R12':
        return doc
    for index, (name, text) in enumerate(TEXTS):
        if name.startswith('F231') and version not in {'2000','2004'}:
            continue
        attrs = dict(layer=name, char_height=3.5, width=40, style='Standard', insert=(index*60,0))
        if index < 5:
            attrs['attachment_point'] = [3,6,7,8,9][index]
        doc.modelspace().add_mtext(text,dxfattribs=attrs)
    if doc.dxfversion >= 'AC1021':
        mtext = doc.modelspace().add_mtext_static_columns(['ZEV first column','ZEV second column'],width=20,gutter_width=2,height=18,
            dxfattribs={'layer':'F240_mtext_static_columns','char_height':3.5,'style':'Standard','insert':(0,60)})
    if doc.dxfversion >= 'AC1021':
        for index, column in enumerate(mtext.columns.linked_columns, 1):
            layer = f'F240_mtext_static_columns_linked_{index}'
            doc.layers.new(layer)
            column.dxf.layer = layer
    return doc

def finish(path, version, encoding):
    """Keep linked-column layers distinct after ezdxf synchronizes common attributes."""
    if version not in {'2007', '2010', '2013'}:
        return
    import io
    from ezdxf.lldxf.tagger import ascii_tags_loader, binary_tags_loader
    from ezdxf.lldxf.tagwriter import TagWriter, BinaryTagWriter
    from ezdxf.lldxf.types import DXFTag
    dxfversion = {'2007': 'AC1021', '2010': 'AC1024', '2013': 'AC1027'}[version]
    if encoding == 'binary':
        tags = list(binary_tags_loader(path.read_bytes()))
        stream = io.BytesIO()
        writer = BinaryTagWriter(stream, dxfversion=dxfversion, encoding='utf8')
        writer.write_signature()
    else:
        tags = list(ascii_tags_loader(io.StringIO(path.read_text(encoding='utf8'))))
        stream = io.StringIO()
        writer = TagWriter(stream, dxfversion=dxfversion)
    starts = [i for i, tag in enumerate(tags) if tag.code == 0] + [len(tags)]
    index = 0
    for start, end in zip(starts, starts[1:]):
        record = tags[start:end]
        if record[0].value == 'MTEXT' and DXFTag(8, 'F240_mtext_static_columns') in record:
            if DXFTag(1000, 'ACAD_MTEXT_COLUMN_INFO_BEGIN') not in record:
                index += 1
                record = [DXFTag(8, f'F240_mtext_static_columns_linked_{index}')
                          if tag.code == 8 else tag for tag in record]
        for tag in record:
            writer.write_tag(tag)
    data = stream.getvalue()
    path.write_bytes(data if isinstance(data, bytes) else data.encode('utf8'))
