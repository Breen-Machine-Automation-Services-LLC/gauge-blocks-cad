;; Styles drawing (intent background_styles), authored through shared AutoLISP.
(defun mk-build (doc ms / style oldscale oldasz f)
  ;; unused text style
  (setq style (mk-try "unused text style" (function (lambda ()
    ;; (or ...) would return T, not the style's entity name that the linetype's text element needs in group 340.
    (cond ((tblobjname "STYLE" "ZEV_TEXT"))
        (t (entmake (list '(0 . "STYLE") '(100 . "AcDbSymbolTableRecord")
          '(100 . "AcDbTextStyleTableRecord") '(2 . "ZEV_TEXT") '(70 . 0)
          '(40 . 2.5) '(41 . 0.8) '(50 . 0.0) '(71 . 0) '(42 . 2.5)
          '(3 . "txt") '(4 . "")))
          (tblobjname "STYLE" "ZEV_TEXT")))))))
  ;; unused linetype
  (mk-try "unused linetype" (function (lambda ()
    (if (not (entmake (list '(0 . "LTYPE") '(100 . "AcDbSymbolTableRecord")
      '(100 . "AcDbLinetypeTableRecord") '(2 . "ZEV_DASH") '(70 . 0)
      '(3 . "ZEV pattern") '(72 . 65) '(73 . 2) '(40 . 1.0)
      '(49 . 0.5) '(74 . 0) '(49 . -0.5) '(74 . 0))))
      (mk-log "unused linetype\tcreation refused")))))
  ;; unused text-bearing linetype. entmake of a complex LTYPE is refused (returns nil); loading a one-entry .lin file works.
  (mk-try "unused text-bearing linetype" (function (lambda ()
    (if style
      (progn
        (setq f (open (strcat *out-dir* "zev_text_pattern.lin") "w"))
        (write-line "*ZEV_TEXT_PATTERN," f)
        (write-line "A,0.5,-0.2,[\"ZEV\",ZEV_TEXT,S=0.1,R=0.0,X=0.0,Y=0.0],-0.2" f)
        (close f)
        (vla-Load (vla-get-Linetypes doc) "ZEV_TEXT_PATTERN" (strcat *out-dir* "zev_text_pattern.lin")))
      (mk-log "unused text-bearing linetype\ttext style creation failed")))))
  ;; unused dimension style
  (mk-try "unused dimension style settings" (function (lambda ()
    (setq oldscale (getvar "DIMSCALE") oldasz (getvar "DIMASZ"))
    (setvar "DIMSCALE" 2.0) (setvar "DIMASZ" 3.0))))
  (mk-cmd "unused dimension style" (list "_.-DIMSTYLE" "_Save" "ZEV_DIM"))
  (mk-try "restore dimension settings" (function (lambda ()
    (if oldscale (setvar "DIMSCALE" oldscale))
    (if oldasz (setvar "DIMASZ" oldasz)))))
  (if (= *program* "autocad") (mk-program-gap "gap\tidentity\tAutoCAD LT refuses extended data on the model-space BLOCK entity"))
  (princ))
