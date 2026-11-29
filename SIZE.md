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
| cross/ezdxf__autocad | 447 | 39,826,757 | 237,415 | 40,064,172 |
| cross/ezdxf__bricscad | 449 | 248,594,577 | 225,598 | 248,820,175 |
| cross/ezdxf__cadcraft | 430 | 14,129,793 | 219,838 | 14,349,631 |
| cross/ezdxf__oda | 466 | 33,605,272 | 218,775 | 33,824,047 |
| cross/oda__bricscad | 449 | 249,212,901 | 224,950 | 249,437,851 |
| native/autocad | 390 | 43,638,564 | 205,540 | 43,844,104 |
| native/bricscad | 400 | 170,433,672 | 198,743 | 170,632,415 |
| native/cadcraft | 360 | 7,508,464 | 418,040 | 7,926,504 |
| native/ezdxf | 233 | 8,650,291 | 102,572 | 8,752,863 |

Measured total: **1,554,336,358 bytes** (1482.33 MiB).

Mean drawing size by the program that wrote the file (sidecar program) and format:

| Writer | Format | Files | Mean bytes |
| --- | --- | ---: | ---: |
| AutoCAD LT | DWG | 576 | 60,135 |
| AutoCAD LT | DXF ASCII | 512 | 148,154 |
| AutoCAD LT | DXF binary | 496 | 93,329 |
| BricsCAD | DWG | 792 | 382,201 |
| BricsCAD | DXF ASCII | 645 | 1,024,887 |
| BricsCAD | DXF binary | 611 | 89,383 |
| CADCraft | DWG | 573 | 30,468 |
| CADCraft | DXF ASCII | 464 | 89,269 |
| CADCraft | DXF binary | 464 | 62,925 |
| ezdxf | DXF ASCII | 125 | 38,028 |
| ezdxf | DXF binary | 108 | 36,080 |
| ODA File Converter | DWG | 593 | 97,936 |
| ODA File Converter | DXF ASCII | 520 | 339,296 |
| ODA File Converter | DXF binary | 503 | 87,929 |

BricsCAD writes ASCII DXF files of about one megabyte even for a few entities, and DWG 2000 to 2010 of several hundred kilobytes (its default objects and preview), so the BricsCAD streams dominate the total.

For four programs, the design has four native streams and twelve ordered cross streams: sixteen streams total. Treating each of the thirteen drawn-content topics and six background topics as one intent gives nineteen intents before expanding justifications, block transforms, hatch islands, old and lightweight polylines, and multilingual encodings. Forty to eighty intents is a planning range for that expansion. The current six background intents supply the per-intent baseline. The estimate scales the measured ezdxf native set to four native streams and the measured ODA cross set to twelve cross streams. Other programs may have different formats, compression, and overhead, so this extrapolation is uncertain.

| Planned intents | Estimated bytes for four programs | MiB |
| ---: | ---: | ---: |
| 19 | 1,396,183,384 | 1331.50 |
| 40 | 2,939,333,440 | 2803.17 |
| 80 | 5,878,666,880 | 5606.33 |

These estimates assume all programs can build every intent and all ordered cross streams exist. They are capacity estimates, not measured output sizes. Tables, images, dense hatches, embedded previews, and conversion behavior can increase or decrease the average considerably. AutoCAD-only dynamic blocks and proxies remain placeholders, without fabricated byte estimates.

Every drawing, native and resaved, is stored in git.
