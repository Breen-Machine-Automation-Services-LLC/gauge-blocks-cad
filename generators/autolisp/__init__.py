"""Shared native AutoLISP topics."""
TOPICS = {'k_tables': 'future_k_tables', 'k_regions_solids': 'future_k_regions_solids'}
TOPICS.update({t: 'feature_' + t for t in (
    'a_text', 'b_geometry', 'c_layouts', 'd_dimensions', 'e_objects', 'f_extents',
    'g_blocks', 'h_attributes', 'i_dictionaries', 'j_raster', 'l_proxy', 'n_misc')})
TOPICS.update({t: 'background_' + t for t in ('blocks', 'layers', 'styles', 'plots', 'metadata', 'named')})

