"""Direct version-specific builders for additional synthetic topics."""
from . import o_containers, r_mtext_variants, w_header_settings
TOPICS = {'o_containers': o_containers.build, 'r_mtext_variants': r_mtext_variants.build,
          'w_header_settings': w_header_settings.build}
