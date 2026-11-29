;; Geometry drawing b_geometry (intent feature_b_geometry), authored through shared AutoLISP.
(defun mk-b-layer (e name)
  (if e (mk-try (strcat name " layer")
    (function (lambda () (vla-put-Layer (vlax-ename->vla-object e) name))))))
(defun mk-b-rect (x y size / e)
  (mk-cmd "boundary rectangle" (list "_.RECTANG" (list x y) (list (+ x size) (+ y size)))))
(defun mk-b-hatch (name x island nested / a b c h)
  ;; Pick-point hatch inside the ring: AutoCAD finds the boundary loops itself, so loop flags and the island style
  ;; (HPISLANDDETECTION 0 normal, 1 outer, 2 ignore) are AutoCAD's own. Only the visible screen is searched (ZOOM in mk-build).
  (setq a (mk-b-rect x 0.0 20.0)
        b (mk-b-rect (+ x 4.0) 4.0 12.0)
        c (if nested (mk-b-rect (+ x 8.0) 8.0 4.0)))
  (setvar "HPISLANDDETECTION" island)
  (setq h (mk-cmd name (list "_.-HATCH" "_Properties" "_SOLID" (list (+ x 2.0) 2.0) "")))
  (mk-b-layer h name))
(defun mk-build (doc ms / n e o a h ss p)
  (foreach n '("F20_hatch_solid_style0" "F20_hatch_solid_style1" "F20_hatch_solid_style2"
               "F23_hatch_flags7_22" "F24_hatch_pattern" "F25_hatch_gradient"
               "F30_lwpoly_bulge_width" "F31_arc" "F32_circle" "F33_ellipse"
               "F34_spline" "F35_linetype_custom" "F36_linetype_dashed_ltscale")
    (mk-try (strcat "layer " n) (function (lambda () (mk-lay doc n)))))
  (mk-cmd "zoom to drawing" (list "_.ZOOM" "_W" (list -10.0 -10.0) (list 230.0 90.0)))
  (mk-try "F20_hatch_solid_style0" (function (lambda () (mk-b-hatch "F20_hatch_solid_style0" 0.0 0 T))))
  (mk-try "F20_hatch_solid_style1" (function (lambda () (mk-b-hatch "F20_hatch_solid_style1" 30.0 1 T))))
  (mk-try "F20_hatch_solid_style2" (function (lambda () (mk-b-hatch "F20_hatch_solid_style2" 60.0 2 T))))
  (mk-try "F23_hatch_flags7_22" (function (lambda () (mk-b-hatch "F23_hatch_flags7_22" 100.0 0 nil))))
  (setq e (mk-b-rect 130.0 0.0 20.0))
  (if e (progn
    (setq ss (ssadd e))
    (setq h (mk-cmd "F24_hatch_pattern" (list "_.-HATCH" "_Properties" "ANSI31" 0.5 15.0 "_Select" ss "" "")))
    (mk-b-layer h "F24_hatch_pattern")))
  (setq e (mk-b-rect 160.0 0.0 20.0))
  (if e (progn
    (setq ss (ssadd e))
    ;; BricsCAD names the linear gradient LINEAR (AutoCAD: GR_LINEAR); the color step and the pick step are otherwise the same.
    (if (= *program* "bricscad")
      (progn
        (mk-cmd "F25 gradient colors" (list "_.-HATCH" "_Properties" "_Gradient" "_Two" "1" "5" ""))
        (setq h (mk-cmd "F25_hatch_gradient" (list "_.-HATCH" "_Properties" "_Gradient" "LINEAR" 30.0 "_Yes" (list 162.0 2.0) ""))))
      (progn
    (mk-cmd "F25 gradient colors" (list "_.-HATCH" "_Properties" "_Gradient" "_Two" "1" "5" ""))
    (setq h (mk-cmd "F25_hatch_gradient" (list "_.-HATCH" "_Properties" "_Gradient" "GR_LINEAR" 30.0 "_Yes" (list 162.0 2.0) "")))
    ))
    (mk-b-layer h "F25_hatch_gradient")))
  (setq p (mk-try "F30_lwpoly_bulge_width" (function (lambda ()
    (setq a (vlax-make-safearray vlax-vbDouble '(0 . 7)))
    (vlax-safearray-fill a '(0.0 40.0 20.0 40.0 40.0 55.0 60.0 40.0))
    (vla-AddLightWeightPolyline ms a)))))
  (if p (progn
    (mk-try "F30 layer" (function (lambda () (vla-put-Layer p "F30_lwpoly_bulge_width"))))
    (mk-try "F30 widths and bulges" (function (lambda ()
      (vla-SetWidth p 0 0.5 1.0) (vla-SetBulge p 0 0.8)
      (vla-SetWidth p 1 1.5 0.2) (vla-SetBulge p 1 -0.6)
      (vla-SetWidth p 2 0.0 0.0) (vla-SetWidth p 3 0.3 0.3))))))
  (setq o (mk-try "F31_arc" (function (lambda () (vla-AddArc ms (mk-pt 80.0 45.0) 8.0 (* pi (/ 20.0 180.0)) (* pi (/ 250.0 180.0)))))))
  (if o (mk-try "F31 layer" (function (lambda () (vla-put-Layer o "F31_arc")))))
  (setq o (mk-try "F32_circle" (function (lambda () (vla-AddCircle ms (mk-pt 105.0 45.0) 7.0)))))
  (if o (mk-try "F32 layer" (function (lambda () (vla-put-Layer o "F32_circle")))))
  (setq o (mk-try "F33_ellipse" (function (lambda () (vla-AddEllipse ms (mk-pt 135.0 45.0) (mk-pt 12.0 4.0) 0.5)))))
  (if o (progn
    (mk-try "F33 layer" (function (lambda () (vla-put-Layer o "F33_ellipse"))))
    (mk-try "F33 end parameter" (function (lambda () (vla-put-EndParameter o 5.0))))))
  (setq e (mk-cmd "F34_spline" (list "_.SPLINE" (list 160.0 40.0) (list 170.0 55.0) (list 180.0 38.0) (list 190.0 52.0) "" "" "")))
  (mk-b-layer e "F34_spline")
  (mk-try "F35CUSTOM linetype" (function (lambda ()
    (entmake '((0 . "LTYPE") (100 . "AcDbSymbolTableRecord") (100 . "AcDbLinetypeTableRecord")
      (2 . "F35CUSTOM") (70 . 0) (3 . "custom dash dot") (72 . 65) (73 . 4) (40 . 8.0)
      (49 . 4.0) (74 . 0) (49 . -2.0) (74 . 0) (49 . 0.0) (74 . 0) (49 . -2.0) (74 . 0))))))
  (mk-try "load DASHED" (function (lambda () (vla-Load (vla-get-Linetypes doc) "DASHED" (if (= *program* "bricscad") "default.lin" "acadlt.lin")))))
  (setq o (mk-try "F35_linetype_custom" (function (lambda () (vla-AddLine ms (mk-pt 0.0 70.0) (mk-pt 80.0 70.0))))))
  (if o (progn
    (mk-try "F35 layer" (function (lambda () (vla-put-Layer o "F35_linetype_custom"))))
    (mk-try "F35 linetype" (function (lambda () (vla-put-Linetype o "F35CUSTOM"))))))
  (setq o (mk-try "F36_linetype_dashed_ltscale" (function (lambda () (vla-AddLine ms (mk-pt 0.0 76.0) (mk-pt 80.0 76.0))))))
  (if o (progn
    (mk-try "F36 layer" (function (lambda () (vla-put-Layer o "F36_linetype_dashed_ltscale"))))
    (mk-try "F36 linetype" (function (lambda () (vla-put-Linetype o "DASHED"))))
    (mk-try "F36 scale" (function (lambda () (vla-put-LinetypeScale o 2.5))))))
  (princ))
