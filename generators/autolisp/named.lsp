;; Named drawing (intent background_named), authored through shared AutoLISP.
(defun mk-build (doc ms / pt sc)
  ;; named view: a VIEW table record with a 30 by 20 window centered at (1, 2).
  (mk-try "named view" (function (lambda ()
    (if (not (entmake (list '(0 . "VIEW") '(100 . "AcDbSymbolTableRecord")
      '(100 . "AcDbViewTableRecord") '(2 . "ZEV_VIEW") '(70 . 0)
      '(40 . 20.0) '(41 . 30.0) '(10 1.0 2.0) '(11 0.0 0.0 1.0)
      '(12 0.0 0.0 0.0) '(42 . 50.0) '(43 . 0.0) '(44 . 0.0) '(50 . 0.0) '(71 . 0))))
      (error "VIEW table record refused")))))
  ;; named UCS: origin (3, 4, 0), with axes parallel to world X and Y.
  (mk-try "named UCS" (function (lambda ()
    (if (not (entmake (list '(0 . "UCS") '(100 . "AcDbSymbolTableRecord")
      '(100 . "AcDbUCSTableRecord") '(2 . "ZEV_UCS") '(70 . 0)
      '(10 3.0 4.0 0.0) '(11 1.0 0.0 0.0) '(12 0.0 1.0 0.0))))
      (error "UCS table record refused")))))
  ;; group: one model-space point, matching the independent fixture.
  (setq pt (mk-try "group point" (function (lambda () (vla-AddPoint ms (mk-pt 2.0 3.0))))))
  ;; A group's description is a command prompt of -GROUP (the vla Group object has no Description property in LT).
  (if pt (mk-cmd "group create" (list "_.-GROUP" "_Create" "ZEV_GROUP" "ZEV collection" (vlax-vla-object->ename pt) "")))
  ;; scale list: paper units 1, drawing units 5.
  ;; -SCALELISTEDIT _Add files the SCALE under an automatic key (A0, ...); the intent names it ZEV_SCALE, so make the SCALE object
  ;; with entmakex (works in LT) and file it in ACAD_SCALELIST under that key.
  (mk-try "scale list" (function (lambda ()
    (setq sc (entmakex (list (cons 0 "SCALE") (cons 100 "AcDbScale") (cons 70 0) (cons 300 "ZEV_SCALE")
                             (cons 140 1.0) (cons 141 5.0) (cons 290 0))))
    (dictadd (cdr (assoc -1 (dictsearch (namedobjdict) "ACAD_SCALELIST"))) "ZEV_SCALE" sc))))
  (if (= *program* "autocad") (mk-program-gap "gap\tidentity\tAutoCAD LT refuses extended data on the model-space BLOCK entity; common.lsp attempts it.")))
