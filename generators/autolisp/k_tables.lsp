;; Tables drawing (intent future_k_tables), authored through shared AutoLISP. Same content as the BricsCAD-authored tables drawing.
(defun mk-build (doc ms / t1 t2)
  (foreach n '("F150_table_merged_title" "F151_table_plain") (mk-lay doc n))
  (setq t1 (mk-try "AddTable merged" (function (lambda () (vla-AddTable ms (mk-pt 0.0 0.0) 4 3 8.0 30.0)))))
  (if t1 (progn
    (vla-put-Layer t1 "F150_table_merged_title")
    (mk-try "SetText title" (function (lambda () (vla-SetText t1 0 0 "Merged Title Row"))))
    (mk-try "SetText cells" (function (lambda ()
      (vla-SetText t1 1 0 "Item") (vla-SetText t1 1 1 "Qty") (vla-SetText t1 1 2 "Note")
      (vla-SetText t1 2 0 "Widget") (vla-SetText t1 2 1 "12") (vla-SetText t1 2 2 "red")
      (vla-SetText t1 3 0 "Gadget") (vla-SetText t1 3 1 "7") (vla-SetText t1 3 2 "blue"))))))
  (setq t2 (mk-try "AddTable plain" (function (lambda () (vla-AddTable ms (mk-pt 120.0 0.0) 3 2 8.0 25.0)))))
  (if t2 (progn
    (vla-put-Layer t2 "F151_table_plain")
    ;; The default table style makes row 0 a merged title row and row 1 a header row; the plain table has neither.
    (mk-try "plain: no title row" (function (lambda () (vla-put-TitleSuppressed t2 :vlax-true))))
    (mk-try "plain: no header row" (function (lambda () (vla-put-HeaderSuppressed t2 :vlax-true))))
    (mk-try "SetText plain" (function (lambda ()
      (vla-SetText t2 0 0 "A1") (vla-SetText t2 0 1 "B1") (vla-SetText t2 1 0 "A2") (vla-SetText t2 1 1 "B2")
      (vla-SetText t2 2 0 "A3") (vla-SetText t2 2 1 "B3")))))))
