# Size and storage

Measured by `measure_size.py`; bytes include drawings and identity sidecars, and exclude measurement tables, code, and intent definitions.

| Set | Drawings | Drawing bytes | Sidecar bytes | Total bytes |
| --- | ---: | ---: | ---: | ---: |
| cross/autocad__bricscad | 390 | 156,618,258 | 192,667 | 156,810,925 |
| cross/autocad__cadcraft | 352 | 36,987,052 | 177,224 | 37,164,276 |
| cross/autocad__oda | 390 | 42,399,710 | 183,757 | 42,583,467 |
| cross/bricscad__autocad | 400 | 37,222,388 | 209,940 | 37,432,328 |
| cross/bricscad__cadcraft | 359 | 29,451,445 | 180,706 | 29,632,151 |
| cross/bricscad__oda | 400 | 170,464,501 | 188,300 | 170,652,801 |
| cross/cadcraft__autocad | 347 | 36,097,333 | 182,814 | 36,280,147 |
| cross/cadcraft__bricscad | 360 | 193,510,216 | 178,308 | 193,688,524 |
| cross/cadcraft__oda | 360 | 32,269,589 | 170,388 | 32,439,977 |
| cross/ezdxf__autocad | 518 | 45,664,398 | 275,621 | 45,940,019 |
| cross/ezdxf__bricscad | 524 | 289,776,977 | 263,539 | 290,040,516 |
| cross/ezdxf__cadcraft | 502 | 15,643,536 | 256,900 | 15,900,436 |
| cross/ezdxf__oda | 544 | 38,863,211 | 257,007 | 39,120,218 |
| cross/libredwg__oda | 212 | 22,893,853 | 95,177 | 22,989,030 |
| cross/oda__bricscad | 524 | 290,489,923 | 262,891 | 290,752,814 |
| native/autocad | 390 | 43,638,564 | 205,540 | 43,844,104 |
| native/bricscad | 400 | 170,433,672 | 198,743 | 170,632,415 |
| native/cadcraft | 360 | 7,508,464 | 418,040 | 7,926,504 |
| native/ezdxf | 272 | 9,479,925 | 120,137 | 9,600,062 |
| native/libredwg | 350 | 4,954,419 | 657,722 | 5,612,141 |

Native ezdxf topics:

| Topic | Files | Drawing bytes |
| --- | ---: | ---: |
| background_blocks | 13 | 188,451 |
| background_layers | 13 | 346,373 |
| background_metadata | 13 | 180,225 |
| background_named | 13 | 182,546 |
| background_plots | 12 | 182,365 |
| background_styles | 13 | 186,022 |
| feature_a_text | 13 | 830,642 |
| feature_b_geometry | 13 | 666,977 |
| feature_c_layouts | 13 | 652,251 |
| feature_d_dimensions | 13 | 732,927 |
| feature_e_objects | 13 | 190,710 |
| feature_f_extents | 13 | 185,883 |
| feature_g_blocks | 13 | 722,136 |
| feature_h_attributes | 13 | 789,856 |
| feature_i_dictionaries | 13 | 672,441 |
| feature_j_raster | 13 | 638,484 |
| feature_l_proxy | 13 | 613,980 |
| feature_n_misc | 13 | 688,022 |
| feature_o_containers | 13 | 395,522 |
| feature_r_mtext_variants | 13 | 248,469 |
| feature_w_header_settings | 13 | 185,643 |

Measured total: **1,679,042,855 bytes** (1601.26 MiB).

Mean drawing size by the program that wrote the file (sidecar program) and format:

| Writer | Format | Files | Mean bytes |
| --- | --- | ---: | ---: |
| AutoCAD LT | DWG | 612 | 59,825 |
| AutoCAD LT | DXF ASCII | 533 | 147,385 |
| AutoCAD LT | DXF binary | 510 | 93,045 |
| BricsCAD | DWG | 864 | 385,933 |
| BricsCAD | DXF ASCII | 687 | 1,032,930 |
| BricsCAD | DXF binary | 647 | 89,272 |
| CADCraft | DWG | 609 | 29,737 |
| CADCraft | DXF ASCII | 482 | 86,968 |
| CADCraft | DXF binary | 482 | 61,331 |
| ezdxf | DXF ASCII | 146 | 35,663 |
| ezdxf | DXF binary | 126 | 33,913 |
| LibreDWG | DWG | 120 | 7,939 |
| LibreDWG | DXF ASCII | 118 | 20,661 |
| LibreDWG | DXF binary | 112 | 13,961 |
| ODA File Converter | DWG | 632 | 93,786 |
| ODA File Converter | DXF ASCII | 650 | 297,702 |
| ODA File Converter | DXF binary | 624 | 86,716 |

BricsCAD writes ASCII DXF files of about one megabyte even for a few entities, and DWG 2000 to 2010 of several hundred kilobytes (its default objects and preview), so the BricsCAD streams dominate the total.

The declarations contain 5 native streams and 15 cross streams: 20 streams total. Treating each of the thirteen drawn-content topics and six background topics as one intent gives nineteen intents before expanding justifications, block transforms, hatch islands, old and lightweight polylines, and multilingual encodings. Forty to eighty intents is a planning range for that expansion. The current six background intents supply the per-intent baseline. The estimate scales the measured ezdxf native set to 5 native streams and the measured ODA cross set to 15 cross streams. Other programs may have different formats, compression, and overhead, so this extrapolation is uncertain.

| Planned intents | Estimated bytes for declared streams | MiB |
| ---: | ---: | ---: |
| 19 | 2,010,211,337 | 1917.09 |
| 40 | 4,232,023,867 | 4035.97 |
| 80 | 8,464,047,733 | 8071.94 |

These estimates assume all programs can build every intent and all ordered cross streams exist. They are capacity estimates, not measured output sizes. Tables, images, dense hatches, embedded previews, and conversion behavior can increase or decrease the average considerably. AutoCAD-only dynamic blocks and proxies remain placeholders, without fabricated byte estimates.

Every drawing, native and resaved, is stored in git.
