;; Shared synthetic drawing helpers. Load common, program, then topic after setting *program*.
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
    (mk-log (strcat "gap\tidentity\t" *program* " refuses extended data on the model-space BLOCK entity (entmod returns nil)"))
    (mk-log "identity\tok")))

;; AutoCAD messages retain their measured wording. Other programs report a builder limitation,
;; not an unmeasured program capability. Keep the feature key for row gap matching.
(defun mk-program-gap (s / end)
  (setq end (vl-string-search "\t" s 4))
  (mk-log (if (= *program* "autocad") s
    (strcat (substr s 1 (1+ end)) *program* ": shared builder omission or fallback; native capability pending measurement"))))
(mk-log (strcat "program\t" *program*))
