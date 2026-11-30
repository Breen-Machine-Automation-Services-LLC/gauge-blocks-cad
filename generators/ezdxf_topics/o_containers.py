"""Author synthetic entities directly in their declared containers."""
import ezdxf
from ezdxf.acis import api
from ezdxf.render import MeshBuilder

LAYERS = ['F190_block_hatch', 'F191_block_spline', 'F192_block_attrib',
          'F193_block_ellipse', 'F194_block_dimension', 'F195_block_region',
          'F196_block_leader', 'F197_paper_insert', 'F198_paper_seqend',
          'F199_paper_attrib', 'F200_paper_mtext', 'F201_paper_lwpolyline',
          'F202_paper_line', 'F203_paper_attdef', 'F204_paper_arc', 'F205_paper_point',
          'F206_paper_hatch', 'F207_paper_circle', 'F208_paper_ellipse',
          'F209_paper_spline', 'F210_paper_dimension', 'F211_paper_polyline',
          'F212_paper_vertex', 'F213_paper_solid', 'F214_paper_region', 'F215_paper_leader']

def region(layout, layer, origin, width, height):
    x, y = origin
    mesh = MeshBuilder()
    mesh.add_face([(x,y,0),(x+width,y,0),(x+width,y+height,0),(x,y+height,0)])
    entity = layout.add_region(dxfattribs={'layer':layer})
    api.export_dxf(entity, [api.body_from_mesh(mesh)])

def dimension(layout, layer, base, p1, p2):
    override = layout.add_linear_dim(base=base,p1=p1,p2=p2,dxfattribs={'layer':layer})
    override.render()
    # Rendered annotation inherits the feature layer but serves only as support.
    for entity in layout.doc.blocks[override.dimension.dxf.geometry]:
        if entity.dxf.layer in LAYERS:
            entity.dxf.layer = '0'


def build(version):
    doc = ezdxf.new('R12' if version == 'R12' else 'R'+version)
    for name in LAYERS:
        doc.layers.new(name)
    doc.appids.new('ZEV_IDENTITY')
    doc.modelspace().block_record.block.set_xdata('ZEV_IDENTITY', [(1000,'feature_o_containers'),(1000,'reference_1')])
    block = doc.blocks.new('ZEV_CONTAINER')
    tag = doc.blocks.new('ZEV_TAG')
    tag.add_attdef('ZEV_TAG', (0,0), dxfattribs={'height':1})
    doc.modelspace().add_blockref('ZEV_CONTAINER',(0,0))
    insert = block.add_blockref('ZEV_TAG',(20,0),dxfattribs={'layer':LAYERS[2]})
    insert.add_attrib('ZEV_TAG','ZEV block value',(20,0),dxfattribs={'layer':LAYERS[2],'height':1})
    if version == 'R12':
        return doc
    paper = doc.layouts.new('ZEV_SHEET')
    for layout, index, angle, start in [(block,0,15,0),(paper,16,75,100)]:
        hatch = layout.add_hatch(dxfattribs={'layer':LAYERS[index]})
        hatch.set_pattern_fill('ANSI31',scale=.5,angle=angle)
        hatch.paths.add_polyline_path([(start,20),(start+4,20),(start+4,23),(start,23)],is_closed=True)
    block.add_spline([(1,1,0),(4,6,0),(8,2,0),(11,5,0)],dxfattribs={'layer':LAYERS[1]})
    block.add_ellipse((30,0),major_axis=(5,0,0),ratio=.6,dxfattribs={'layer':LAYERS[3]})
    dimension(block,LAYERS[4],(40,8),(40,0),(45,0))
    region(block,LAYERS[5],(50,20),4,3)
    block.add_leader([(0,0,0),(5,5,0),(9,5,0)],dxfattribs={'layer':LAYERS[6]})
    paper.add_blockref('ZEV_TAG',(60,10),dxfattribs={'layer':LAYERS[7],'rotation':20})
    for index,text,pos in [(8,'ZEV sequence',(70,10)),(9,'ZEV paper value',(80,10))]:
        insert=paper.add_blockref('ZEV_TAG',pos,dxfattribs={'layer':LAYERS[index]})
        insert.add_attrib('ZEV_TAG',text,pos,dxfattribs={'layer':LAYERS[index],'height':1})
    paper.add_mtext('ZEV paper note',dxfattribs={'layer':LAYERS[10],'char_height':3.25,'insert':(90,30)})
    paper.add_lwpolyline([(0,0,0,0,0),(6,0,0,0,.5),(6,4,0,0,0)],format='xyseb',dxfattribs={'layer':LAYERS[11]})
    paper.add_line((10,3),(12,5),dxfattribs={'layer':LAYERS[12]})
    paper.add_attdef('ZEV_PAPER_TAG',(20,15),dxfattribs={'layer':LAYERS[13],'height':1})
    paper.add_arc((30,30),6.5,0,90,dxfattribs={'layer':LAYERS[14]})
    paper.add_point((3,4,0),dxfattribs={'layer':LAYERS[15]})
    paper.add_circle((120,30),7,dxfattribs={'layer':LAYERS[17]})
    paper.add_ellipse((140,30),major_axis=(5,0,0),ratio=.4,dxfattribs={'layer':LAYERS[18]})
    paper.add_spline([(20,1,0),(23,7,0),(27,2,0),(30,6,0)],dxfattribs={'layer':LAYERS[19]})
    dimension(paper,LAYERS[20],(150,8),(150,0),(156,0))
    paper.add_polyline2d([(0,10),(5,10),(5,14)],dxfattribs={'layer':LAYERS[21]})
    paper.add_polyline2d([(170,10),(175,10),(175,14)],dxfattribs={'layer':LAYERS[22]})
    paper.add_solid([(36,0),(40,0),(40,4),(36,4)],dxfattribs={'layer':LAYERS[23]})
    region(paper,LAYERS[24],(180,20),5,2)
    paper.add_leader([(50,0,0),(54,4,0),(58,4,0)],dxfattribs={'layer':LAYERS[25]})
    return doc
