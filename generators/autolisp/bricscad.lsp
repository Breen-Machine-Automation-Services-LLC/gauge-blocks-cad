;; BricsCAD save operations measured by the native authoring probe.
(defun mk-save-all (/ doc v r p)
  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))
  (foreach v '("2018" "2013" "2010" "2007" "2004" "2000" "R12")
    (setq p (strcat *out-dir* *topic* "_" v "_ASCII.dxf"))
    (setq r (vl-catch-all-apply 'vla-SaveAs (list doc p (cdr (assoc v '(("2018" . 65) ("2013" . 61) ("2010" . 49) ("2007" . 37) ("2004" . 25) ("2000" . 13) ("R12" . 1)))))))
    (mk-log (strcat "save\t" p "\t" (if (vl-catch-all-error-p r) (vl-catch-all-error-message r) (if (findfile p) "ok" "missing"))))
    (setq p (strcat *out-dir* *topic* "_" v "_binary.dxf"))
    (setq r (vl-catch-all-apply (function (lambda () (command "_.DXFOUT" p "_V" v "_B"))) nil))
    (mk-log (strcat "save\t" p "\t" (if (vl-catch-all-error-p r) (vl-catch-all-error-message r) (if (findfile p) "ok" "missing"))))
    (if (/= v "R12")
      (progn
        (setq p (strcat *out-dir* *topic* "_" v "_binary.dwg"))
        (setq r (vl-catch-all-apply 'vla-SaveAs (list doc p (cdr (assoc v '(("2018" . 64) ("2013" . 60) ("2010" . 48) ("2007" . 36) ("2004" . 24) ("2000" . 12)))))))
        (mk-log (strcat "save\t" p "\t" (if (vl-catch-all-error-p r) (vl-catch-all-error-message r) (if (findfile p) "ok" "missing"))))))))
(defun mk-warm () nil)
(defun mk-main (/ doc ms)
  (mk-log (strcat "start\t" *topic* "\t" *intent* "\t" (getvar "ACADVER")))
  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)) ms (vla-get-ModelSpace doc))
  (mk-try "build" (function (lambda () (mk-build doc ms))))
  (mk-identity)
  (mk-save-all)
  (mk-log "end")
  (princ))

;; ---- Helpers called only from BricsCAD branches of the topic files ----
;; Objects with no command in BricsCAD are made with entmakex and filed with dictadd under the named dictionary.
(defun bc-root-dict (name / d)
  (setq d (dictsearch (namedobjdict) name))
  (if d (cdr (assoc -1 d))))
;; A custom visual style (BricsCAD fills in its own default property set around the name). marker: add the ACAD application data
;; (AcRTDxfName, VISUALSTYLE) to it.
(defun bc-visual-style (name marker / dict v e)
  (setq dict (bc-root-dict "ACAD_VISUALSTYLE"))
  (if (null dict) (setq dict (dictadd (namedobjdict) "ACAD_VISUALSTYLE" (entmakex (list (cons 0 "DICTIONARY") (cons 100 "AcDbDictionary") (cons 280 0) (cons 281 1))))))
  (setq v (entmakex (list (cons 0 "VISUALSTYLE") (cons 100 "AcDbVisualStyle") (cons 2 name) (cons 70 0))))
  (if v (dictadd (if (listp dict) (cdr (assoc -1 dict)) dict) name v))
  (if (and v marker)
    (progn
      (regapp "ACAD")
      (setq e (entget v (list "ACAD")))
      (entmod (append e (list (list -3 (list "ACAD" (cons 1000 "AcRTDxfName") (cons 1000 "VISUALSTYLE"))))))))
  v)
;; An XRECORD (tags are DXF pairs) filed in the root dictionary under key.
(defun bc-root-xrecord (key tags / x)
  (setq x (entmakex (append (list (cons 0 "XRECORD") (cons 100 "AcDbXrecord") (cons 280 1)) tags)))
  (if x (dictadd (namedobjdict) key x))
  x)
;; BricsCAD's entmakex of DICTIONARYVAR drops group 1, so the value is set with entmod after creation.
(defun bc-dictvar-value (var value / e)
  (setq e (entget var))
  (entmod (subst (cons 1 value) (assoc 1 e) e)))

;; ---- Gap logging for BricsCAD ----
;; Topic files log AutoCAD LT gaps through mk-program-gap. For BricsCAD a BricsCAD branch states the outcome first:
;; (bc-built key) when BricsCAD built the feature, or (bc-gap key reason) when BricsCAD truly cannot. mk-program-gap then stays silent
;; for those keys; a gap no BricsCAD branch has settled is still logged, as an unsettled fallback.
(setq *bc-settled* nil)
(defun bc-built (key) (setq *bc-settled* (cons key *bc-settled*)))
(defun bc-gap (key reason) (setq *bc-settled* (cons key *bc-settled*)) (mk-log (strcat "gap\t" key "\tbricscad: " reason)))
(defun mk-program-gap (s / end key)
  (setq end (vl-string-search "\t" s 4) key (substr s 5 (- end 4)))
  (if (not (member key *bc-settled*))
    (mk-log (strcat (substr s 1 (1+ end)) "bricscad: unsettled gap, no BricsCAD branch built it"))))
;; An XRECORD filed under key in the dictionary whose entity name is owner.
(defun bc-add-xrecord (owner key tags / x)
  (setq x (entmakex (append (list (cons 0 "XRECORD") (cons 100 "AcDbXrecord") (cons 280 1)) tags)))
  (if x (dictadd owner key x))
  x)
;; The dictionary a (vla) owner object holds as its extension dictionary, as an entity name (created when absent).
(defun bc-xdict (obj) (vlax-vla-object->ename (vla-GetExtensionDictionary obj)))

;; ---- Properties the BricsCAD vla interface lacks ----
;; The topic files call vla-put-Verify (attribute definition: verify flag) and vla-put-Backward (text generation: mirrored text). BricsCAD
;; has no such functions, so they are defined here, writing the same DXF group through entmod: group 70 bit 4 on an ATTDEF, group 71 bit 2
;; on TEXT, ATTDEF and ATTRIB.
(defun bc-put-bit (obj grp bit on / e v)
  (setq e (entget (vlax-vla-object->ename obj)) v (cdr (assoc grp e)))
  (setq v (if on (logior v bit) (logand v (~ bit))))
  (entmod (subst (cons grp v) (assoc grp e) e)))
(defun bc-on-p (f) (and f (/= f :vlax-false) (/= f 0)))
(defun vla-put-Verify (obj f) (bc-put-bit obj 70 4 (bc-on-p f)))
(defun vla-put-Backward (obj f) (bc-put-bit obj 71 2 (bc-on-p f)))
;; Raster image adjustments: BricsCAD has neither the vla properties Brightness, Contrast and Fade nor an -IMAGEADJUST command, so they are
;; written as the IMAGE groups 281, 282 and 283 through entmod.
(defun bc-put-group (obj grp val / e)
  (setq e (entget (vlax-vla-object->ename obj)))
  (entmod (subst (cons grp val) (assoc grp e) e)))
(defun vla-put-Brightness (obj v) (bc-put-group obj 281 v))
(defun vla-put-Contrast (obj v) (bc-put-group obj 282 v))
(defun vla-put-Fade (obj v) (bc-put-group obj 283 v))
;; BricsCAD attaches a PNG with no resolution data at 1 pixel = 1/72 inch (0.3528 mm) times the scale factor, not at AutoCAD's 1 unit.
;; Rescale an attached image to width units wide.
(defun bc-image-fit (image width / e px u)
  (setq e (entget image) px (cadr (assoc 13 e)) u (distance '(0.0 0.0 0.0) (cdr (assoc 11 e))))
  (vla-put-ScaleFactor (vlax-ename->vla-object image) (* (vla-get-ScaleFactor (vlax-ename->vla-object image)) (/ (/ width px) u))))
;; A layout added through the Layouts collection holds a default viewport besides the layout's own (viewport number 1); delete the default one.
;; The layout must be the current tab.
(defun bc-delete-default-viewports (layout / ss i e)
  (setq ss (ssget "_X" (list (cons 0 "VIEWPORT") (cons 410 layout))) i 0)
  (if ss (repeat (sslength ss)
    (setq e (ssname ss i) i (1+ i))
    (if (/= (cdr (assoc 69 (entget e))) 1) (vla-Delete (vlax-ename->vla-object e))))))
;; BricsCAD's viewport object has no TwistAngle property (vla-get-TwistAngle fails), entmod of the VIEWPORT view twist (group 51) returns nil,
;; the VIEWTWIST variable is read-only and DVIEW ends at once in a script. Probed 2026-11-28. So setting a viewport twist is a BricsCAD gap:
;; the call logs it and ends with an error that names the reason.
(defun vla-put-TwistAngle (obj rad)
  (bc-gap "F167_viewport_twisted" "BricsCAD cannot set a viewport view twist: the viewport has no TwistAngle property, entmod of group 51 returns nil, VIEWTWIST is read-only and DVIEW ends at once in a script; the viewport is built untwisted.")
  (vl-exit-with-error "BricsCAD cannot set a viewport view twist"))
;; A named page setup (PLOTSETTINGS in ACAD_PLOTSETTINGS): BricsCAD's PlotConfiguration refuses ConfigName, CanonicalMediaName and a
;; style sheet it cannot find (DISP_E_UNKNOWNNAME), so after vla-Add the media name, paper size and style sheet name are written
;; into the PLOTSETTINGS object (groups 4, 44, 45, 7) through entmod.
(defun bc-plot-setup (name media width height style / dict o e)
  (setq dict (cdr (assoc -1 (dictsearch (namedobjdict) "ACAD_PLOTSETTINGS")))
        o (cdr (assoc -1 (dictsearch dict name)))
        e (entget o))
  (foreach g (list (cons 4 media) (cons 44 width) (cons 45 height) (cons 7 style))
    (setq e (subst g (assoc (car g) e) e)))
  (entmod e))

;; ---- Commands BricsCAD does not run in a script session ----
;; Topic files run some objects through mk-cmd by label. Where BricsCAD has no working command for the label, *bc-cmd-overrides* maps the
;; label to a function that builds the same object another way; mk-cmd (redefined here, otherwise identical to common.lsp's) calls it.
;; "_.BOX" is not recognized in a BricsCAD script session (its arguments would then run as commands); vla-AddBox builds the same solid, on
;; the current layer, from the center of the 12 x 8 x 6 box the BOX arguments describe.
(setq *bc-cmd-overrides*
  (list (cons "BOX" (function (lambda ()
    (vla-AddBox (vla-get-ModelSpace (vla-get-ActiveDocument (vlax-get-acad-object))) (vlax-3d-point 86.0 4.0 3.0) 12.0 8.0 6.0))))))
(defun mk-cmd (label args / e0 e1 n ov)
  (setq e0 (entlast) ov (assoc label *bc-cmd-overrides*))
  (if ov
    (mk-try label (cdr ov))
    (progn
      (mk-try label (function (lambda () (apply (quote command) args))))
      (setq n (mk-idle))
      (if (> n 0) (mk-log (strcat label "\tleft waiting for input; ended with " (itoa n) " empty answers")))))
  (setq e1 (entlast))
  (if (and e1 (not (equal e0 e1))) e1 nil))
;; BricsCAD stores the absolute path the image was attached from in the IMAGEDEF (group 1). Rewrite it to the bare file name so the drawing holds no
;; machine path; the image is already attached and sized, so nothing reloads it.
(defun bc-imagedef-bare-name (image / def e path)
  (setq def (cdr (assoc 340 (entget image))) e (entget def) path (cdr (assoc 1 e)))
  (entmod (subst (cons 1 (vl-filename-base-ext path)) (assoc 1 e) e)))
(defun vl-filename-base-ext (p / b) (setq b (vl-filename-base p)) (strcat b (vl-filename-extension p)))
