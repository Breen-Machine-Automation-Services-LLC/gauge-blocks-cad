;; Shared helpers for the AutoCAD LT-authored masters. All drawing values are invented.
;; generators/run_autocad.py starts one AutoCAD LT session per topic, loads this file and then the topic file into the
;; startup drawing, after setting *out-dir* (absolute, forward slashes, trailing slash), *topic*, *intent* and
;; *asset-dir*. The topic file defines (mk-build doc ms). mk-main builds the topic, saves it at every format and version
;; AutoCAD LT writes (ASCII and binary DXF R12 to 2018, DWG 2000 to 2018; AutoCAD writes no R12 DWG) and quits.
;; One session per topic because an unknown command (see mk-warm) cancels the rest of the script file that started it,
;; so nothing after (mk-main) in the script can be relied on.
(vl-load-com)
(setvar "ATTDIA" 0)
(setvar "ATTREQ" 0)
(setvar "EXPERT" 5)
(setvar "OSMODE" 0)
(defun mk-log (s / f) (setq f (open (strcat *out-dir* *topic* ".build.log") "a")) (write-line s f) (close f))
(defun mk-try (label fn / r)
  (setq r (vl-catch-all-apply fn nil))
  (mk-log (strcat label "\t" (if (vl-catch-all-error-p r) (strcat "ERROR " (vl-catch-all-error-message r)) "ok")))
  (if (vl-catch-all-error-p r) nil r))
;; End any command still waiting for input. CMDACTIVE bit 4 is the running script itself, so only bits 1 and 2 count.
(defun mk-idle (/ n) (setq n 0) (while (and (> (logand (getvar "CMDACTIVE") 3) 0) (< n 5)) (command "") (setq n (1+ n))) n)
;; Run a command from a list of arguments and return the newest entity it made, or nil.
(defun mk-cmd (label args / e0 e1 n)
  (setq e0 (entlast))
  (mk-try label (function (lambda () (apply (quote command) args))))
  (setq n (mk-idle))
  (if (> n 0) (mk-log (strcat label "\tleft waiting for input; ended with " (itoa n) " empty answers")))
  (setq e1 (entlast))
  (if (and e1 (not (equal e0 e1))) e1 nil))
;; AutoCAD LT loads its 3D modeling commands on first use: the first BOX in a session reports "Unknown command" and
;; later calls work. mk-main calls this once before mk-build so a topic's first 3D command is not lost.
(defun mk-warm () (vl-catch-all-apply (function (lambda () (command "_.BOX"))) nil) (if (> (logand (getvar "CMDACTIVE") 3) 0) (command)))
;; Run commands with layer n current, so even objects entget cannot read back (3D solids in AutoCAD LT) land on it.
(defun mk-on-layer (n fn / old r) (setq old (getvar "CLAYER")) (setvar "CLAYER" n) (setq r (vl-catch-all-apply fn nil)) (setvar "CLAYER" old) (if (vl-catch-all-error-p r) nil r))
(defun mk-lay (doc n) (vl-catch-all-apply 'vla-Add (list (vla-get-Layers doc) n)) n)
(defun mk-lay-color (doc n c / l) (setq l (vl-catch-all-apply 'vla-Add (list (vla-get-Layers doc) n))) (if (not (vl-catch-all-error-p l)) (vla-put-Color l c)) n)
(defun mk-arr (objs / a) (setq a (vlax-make-safearray vlax-vbObject (cons 0 (1- (length objs))))) (vlax-safearray-fill a objs) a)
(defun mk-pt (x y) (vlax-3d-point x y 0.0))
;; The checker reads the drawing's identity from ZEV_IDENTITY extended data on the model-space BLOCK entity.
;; AutoCAD LT refuses this entmod (it returns nil), so it is logged as a gap.
(defun mk-identity (/ ent r)
  (regapp "ZEV_IDENTITY")
  (setq ent (entget (tblobjname "BLOCK" "*Model_Space") (list "ZEV_IDENTITY")))
  (setq r (vl-catch-all-apply 'entmod (list (append ent (list (list -3 (list "ZEV_IDENTITY" (cons 1000 *intent*) (cons 1000 "reference_1"))))))))
  (if (or (null r) (vl-catch-all-error-p r))
    (mk-log "gap\tidentity\tAutoCAD LT refuses extended data on the model-space BLOCK entity (entmod returns nil)")
    (mk-log "identity\tok")))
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
