;; Metadata drawing (intent background_metadata), authored in AutoCAD LT.
(defun mk-build (doc ms / point ent xd nd var)
  (mk-try "registered application ZEV_APP" (function (lambda () (regapp "ZEV_APP"))))
  (setq point (mk-try "metadata point" (function (lambda () (vla-AddPoint ms (mk-pt 1.0 2.0))))))
  (if point (progn
    (setq ent (mk-try "point entity" (function (lambda () (vlax-vla-object->ename point)))))
    (if ent (mk-try "extended data" (function (lambda ()
      (if (not (entmod (append (entget ent) (list (list -3 (list "ZEV_APP" (cons 1000 "ZEV_DATA") (cons 1040 12.5)))))))
        (error "extended data entmod refused"))))))
    (setq xd (mk-try "extension dictionary with XRECORD owner" (function (lambda () (vla-GetExtensionDictionary point)))))))
  (mk-log "gap\textension dictionary with XRECORD\tAutoCAD LT refuses XRECORD creation; the point and extension dictionary are attempted.")
  (setq nd (mk-try "ZEV_DICT" (function (lambda () (vla-Add (vla-get-Dictionaries doc) "ZEV_DICT")))))
  (if nd (progn
    (setq var (mk-try "DICTIONARYVAR create" (function (lambda ()
      (entmakex '((0 . "DICTIONARYVAR") (100 . "DictionaryVariables") (280 . 0) (1 . "ZEV_VAR_VALUE")))))))
    (if var (mk-try "DICTIONARYVAR attach ZEV_VAR" (function (lambda ()
      (dictadd (vlax-vla-object->ename nd) "ZEV_VAR" var)))))))
  (princ))
