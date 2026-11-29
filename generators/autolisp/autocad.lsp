;; AutoCAD LT session and save operations.
;; AutoCAD LT loads its 3D modeling commands on first use: the first BOX in a session reports "Unknown command" and
;; later calls work. mk-main calls this once before mk-build so a topic's first 3D command is not lost.
(defun mk-warm () (vl-catch-all-apply (function (lambda () (command "_.BOX"))) nil) (if (> (logand (getvar "CMDACTIVE") 3) 0) (command)))
(defun mk-save (path args / r)
  (if (findfile path) (vl-file-delete path))
  (setq r (vl-catch-all-apply (function (lambda () (apply (quote command) (append (list "_.SAVEAS") args (list path))))) nil))
  (mk-idle)
  (mk-log (strcat "save\t" path "\t" (cond ((vl-catch-all-error-p r) (strcat "ERROR " (vl-catch-all-error-message r))) ((findfile path) "ok") (t "missing")))))
(defun mk-save-all (/ base)
  (setq base (strcat *out-dir* *topic* "_"))
  (foreach v '("2018" "2013" "2010" "2007" "2004" "2000" "R12")
    (mk-save (strcat base v "_ASCII.dxf") (list "DXF" "Version" v ""))
    (mk-save (strcat base v "_binary.dxf") (list "DXF" "Version" v "Binary"))
    (if (/= v "R12") (mk-save (strcat base v "_binary.dwg") (list v)))))
(defun mk-main (/ doc ms)
  (mk-log (strcat "start\t" *topic* "\t" *intent* "\t" (getvar "ACADVER")))
  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)) ms (vla-get-ModelSpace doc))
  (mk-warm)
  (mk-try "build" (function (lambda () (mk-build doc ms))))
  (mk-identity)
  (mk-save-all)
  (mk-log "end")
  ;; QUIT on a drawing with unsaved changes opens a dialog. A failed save leaves the drawing modified, so a last DWG save
  ;; to <topic>.final.dwg (not an output) makes QUIT safe.
  (if (/= (getvar "DBMOD") 0) (mk-save (strcat *out-dir* *topic* ".final.dwg") (list "2018")))
  (command "_.QUIT")
  (princ))
