# Size and storage

Measured by `measure_size.py`; bytes include drawings and identity sidecars, and exclude measurement tables, code, and intent definitions.

| Set | Drawings | Drawing bytes | Sidecar bytes | Total bytes |
| --- | ---: | ---: | ---: | ---: |
| cross/autocad__bricscad | 390 | 156,618,258 | 192,667 | 156,810,925 |
| cross/autocad__cadcraft | 236 | 24,510,413 | 120,372 | 24,630,785 |
| cross/autocad__oda | 390 | 42,399,710 | 183,757 | 42,583,467 |
| cross/bricscad__autocad | 400 | 37,222,388 | 209,940 | 37,432,328 |
| cross/bricscad__cadcraft | 239 | 18,935,993 | 121,870 | 19,057,863 |
| cross/bricscad__oda | 399 | 170,047,268 | 187,779 | 170,235,047 |
| cross/ezdxf__autocad | 447 | 39,826,757 | 237,415 | 40,064,172 |
| cross/ezdxf__bricscad | 449 | 248,594,577 | 225,598 | 248,820,175 |
| cross/ezdxf__cadcraft | 322 | 10,245,892 | 167,014 | 10,412,906 |
| cross/ezdxf__oda | 466 | 33,605,272 | 218,775 | 33,824,047 |
| cross/oda__bricscad | 449 | 249,212,901 | 224,950 | 249,437,851 |
| native/autocad | 390 | 43,638,564 | 205,537 | 43,844,101 |
| native/bricscad | 400 | 170,433,672 | 198,740 | 170,632,412 |
| native/ezdxf | 233 | 8,650,291 | 102,569 | 8,752,860 |

Measured total: **1,256,538,939 bytes** (1198.33 MiB).

Mean drawing size by the program that wrote the file (sidecar program) and format:

| Writer | Format | Files | Mean bytes |
| --- | --- | ---: | ---: |
| AutoCAD LT | DWG | 456 | 59,875 |
| AutoCAD LT | DXF ASCII | 398 | 145,948 |
| AutoCAD LT | DXF binary | 383 | 92,158 |
| BricsCAD | DWG | 672 | 384,463 |
| BricsCAD | DXF ASCII | 525 | 995,359 |
| BricsCAD | DXF binary | 491 | 89,482 |
| CADCraft | DWG | 453 | 34,071 |
| CADCraft | DXF ASCII | 344 | 111,214 |
| ezdxf | DXF ASCII | 125 | 38,028 |
| ezdxf | DXF binary | 108 | 36,080 |
| ODA File Converter | DWG | 472 | 112,320 |
| ODA File Converter | DXF ASCII | 400 | 398,434 |
| ODA File Converter | DXF binary | 383 | 87,893 |

BricsCAD writes ASCII DXF files of about one megabyte even for a few entities, and DWG 2000 to 2010 of several hundred kilobytes (its default objects and preview), so the BricsCAD streams dominate the total.

For four programs, the design has four native streams and twelve ordered cross streams: sixteen streams total. Treating each of the thirteen drawn-content topics and six background topics as one intent gives nineteen intents before expanding justifications, block transforms, hatch islands, old and lightweight polylines, and multilingual encodings. Forty to eighty intents is a planning range for that expansion. The current six background intents supply the per-intent baseline. The estimate scales the measured ezdxf native set to four native streams and the measured ODA cross set to twelve cross streams. Other programs may have different formats, compression, and overhead, so this extrapolation is uncertain.

| Planned intents | Estimated bytes for four programs | MiB |
| ---: | ---: | ---: |
| 19 | 1,396,183,346 | 1331.50 |
| 40 | 2,939,333,360 | 2803.17 |
| 80 | 5,878,666,720 | 5606.33 |

These estimates assume all programs can build every intent and all ordered cross streams exist. They are capacity estimates, not measured output sizes. Tables, images, dense hatches, embedded previews, and conversion behavior can increase or decrease the average considerably. AutoCAD-only dynamic blocks and proxies remain placeholders, without fabricated byte estimates.

Every drawing, native and resaved, is stored in git.
