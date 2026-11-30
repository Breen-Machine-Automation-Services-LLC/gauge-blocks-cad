"""Synthetic k_tables recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    for idx, f in enumerate(D['future_k_tables']['features']):
        rows, cols = (4, 3) if idx == 0 else (3, 2)
        texts = ['Merged Title Row', '', '', 'Item', 'Qty', 'Note', 'Widget', '12', 'red', 'Gadget', '7', 'blue'] if idx == 0 else ['A1', 'B1', 'A2', 'B2', 'A3', 'B3']
        cells = [dict(type=1, flags=0, is_merged_value=int(idx == 0 and i < 3), merged_width_flag=3 if idx == 0 and i == 0 else 0, merged_height_flag=1, text_value=t, text_style=ref(17, 5), text_height=2.5, value=dict(data_type=4, data_string=t)) for i, t in enumerate(texts)]
        entity(b, 'TABLE', f, tdata={'num_rows': rows, 'num_cols': cols, 'cols': [{'name': 'C' + str(j), 'width': 30.0} for j in range(cols)], 'rows': [{'num_cells': cols, 'height': 8.0, 'cells': [{'num_cell_contents': 1, 'cell_contents': [{'type': 1, 'value': {'data_type': 4, 'data_string': texts[i * cols + j]}}]} for j in range(cols)]} for i in range(rows)]}, ins_pt=[120.0 * idx, 0.0, 0.0], scale=[1.0, 1.0, 1.0], horiz_direction=[1.0, 0.0, 0.0], num_rows=rows, num_cols=cols, num_cells=len(cells), col_widths=[30.0] * cols, row_heights=[8.0] * rows, cells=cells, title_suppressed=idx, header_suppressed=idx)
