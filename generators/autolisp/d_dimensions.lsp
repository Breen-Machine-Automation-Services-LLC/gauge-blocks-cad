;; Dimensions drawing (intent feature_d_dimensions), authored through shared AutoLISP.
(defun mk-build (doc ms / n e l1 l2 c)
  (foreach n '("F50_dim_linear" "F51_dim_aligned" "F52_dim_angular"
               "F53_dim_radial" "F54_dim_override_text" "F55_dim_dimstyle_xdata")
    (mk-try (strcat "layer " n) (function (lambda () (mk-lay doc n)))))

  ;; Picking an object by point only finds objects on the visible screen, so show the whole drawing first.
  (mk-cmd "zoom to drawing" (list "_.ZOOM" "_W" (list -20.0 -30.0) (list 170.0 70.0)))
  (setq e (mk-cmd "F50_dim_linear" (list "_.DIMLINEAR" (list 0.0 0.0) (list 40.0 0.0) (list 0.0 10.0))))
  (if e (mk-try "F50 layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object e) "F50_dim_linear")))))

  (setq e (mk-cmd "F51_dim_aligned" (list "_.DIMLINEAR" (list 0.0 30.0) (list 30.0 50.0) "_Rotated" 33.69006752597979 (list 12.2265 44.1603))))
  (if e (mk-try "F51 layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object e) "F51_dim_aligned")))))
;; The intent expects dimension type 32 (a rotated linear dimension), so DIMLINEAR with Rotated, not DIMALIGNED (type 33).

  (setq l1 (mk-cmd "F52 first line" (list "_.LINE" (list 60.0 0.0) (list 100.0 0.0) "")))
  (if l1 (mk-try "F52 first line layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object l1) "F52_dim_angular")))))
  (setq l2 (mk-cmd "F52 second line" (list "_.LINE" (list 60.0 0.0) (list 90.0 30.0) "")))
  (if l2 (mk-try "F52 second line layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object l2) "F52_dim_angular")))))
  (if (and l1 l2) (progn
    (setq e (mk-cmd "F52_dim_angular" (list "_.DIMANGULAR" (list 80.0 0.0) (list 75.0 15.0) (list 110.0 20.0))))
    (if e (mk-try "F52 dimension layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object e) "F52_dim_angular")))))))

  (setq c (mk-try "F53 circle" (function (lambda () (vla-AddCircle ms (mk-pt 140.0 20.0) 10.0)))))
  (if c (progn
    (mk-try "F53 circle layer" (function (lambda () (vla-put-Layer c "F53_dim_radial"))))
;; BricsCAD writes type 164 for DIMRADIUS with a text location and for AddDimRadial with a leader length; AddDimRadial with leader length 0
;; writes plain type 36 (text at its default position), the intent value.
(if (= *program* "bricscad")
  (setq e (mk-try "F53_dim_radial" (function (lambda () (vlax-vla-object->ename (vla-AddDimRadial ms (mk-pt 140.0 20.0) (mk-pt 150.0 20.0) 0.0))))))
  (progn
    (setq e (mk-cmd "F53_dim_radial" (list "_.DIMRADIUS" (list 150.0 20.0) (list 153.0 31.0))))
  ))
    ;; AutoCAD writes type 164 (36 plus bit 128, text position set by the user) for any radial dimension with a given location; the intent has 36.
    (if e (mk-try "F53 dimension layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object e) "F53_dim_radial")))))))

  (setq e (mk-cmd "F54_dim_override_text" (list "_.DIMLINEAR" (list 0.0 -5.0) (list 40.0 -5.0) (list 0.0 -15.0))))
  (if e (progn
    (mk-try "F54 layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object e) "F54_dim_override_text"))))
    (mk-try "F54 text" (function (lambda () (vla-put-TextOverride (vlax-ename->vla-object e) "OVR <> mm"))))))

  (mk-try "F55 overrides" (function (lambda () (setvar "DIMTXT" 1.5) (setvar "DIMCLRT" 1) (setvar "DIMDEC" 3))))
  (setq e (mk-cmd "F55_dim_dimstyle_xdata" (list "_.DIMLINEAR" (list 60.0 -5.0) (list 100.0 -5.0) (list 60.0 -15.0))))
  (if e (mk-try "F55 layer" (function (lambda () (vla-put-Layer (vlax-ename->vla-object e) "F55_dim_dimstyle_xdata")))))
  (princ))
