;; Text drawing a_text (intent feature_a_text), authored through shared AutoLISP.
;; Aligned text takes its height from the distance between its two points and the text length (AutoCAD recomputes it
;; whenever either changes), so move the second point along the same direction until the height is the intended one.
(defun mk-a-refit (obj h / p q k)
  (setq p (vlax-safearray->list (vlax-variant-value (vla-get-InsertionPoint obj)))
        q (vlax-safearray->list (vlax-variant-value (vla-get-TextAlignmentPoint obj)))
        k (/ h (vla-get-Height obj)))
  (vla-put-TextAlignmentPoint obj (vlax-3d-point (list (+ (car p) (* k (- (car q) (car p)))) (+ (cadr p) (* k (- (cadr q) (cadr p)))) 0.0))))
(defun mk-build (doc ms / names row i y name textlay deflay attlay p q e obj ss ins a tag mt style)
  (setq names
    '(
      "F01_text_aligned"
      "F01_text_bottom_center"
      "F01_text_bottom_left"
      "F01_text_bottom_right"
      "F01_text_center"
      "F01_text_fit"
      "F01_text_left"
      "F01_text_middle"
      "F01_text_middle_center"
      "F01_text_middle_left"
      "F01_text_middle_right"
      "F01_text_right"
      "F01_text_top_center"
      "F01_text_top_left"
      "F01_text_top_right"
      "F02_insert"
      "F03_attdef_aligned"
      "F03_attdef_bottom_center"
      "F03_attdef_bottom_left"
      "F03_attdef_bottom_right"
      "F03_attdef_center"
      "F03_attdef_fit"
      "F03_attdef_left"
      "F03_attdef_middle"
      "F03_attdef_middle_center"
      "F03_attdef_middle_left"
      "F03_attdef_middle_right"
      "F03_attdef_right"
      "F03_attdef_top_center"
      "F03_attdef_top_left"
      "F03_attdef_top_right"
      "F04_attdef_multiline"
      "F04_attrib_multiline"
      "F05_attrib_aligned"
      "F05_attrib_bottom_center"
      "F05_attrib_bottom_left"
      "F05_attrib_bottom_right"
      "F05_attrib_center"
      "F05_attrib_fit"
      "F05_attrib_left"
      "F05_attrib_middle"
      "F05_attrib_middle_center"
      "F05_attrib_middle_left"
      "F05_attrib_middle_right"
      "F05_attrib_right"
      "F05_attrib_top_center"
      "F05_attrib_top_left"
      "F05_attrib_top_right"
      "F07_style_widthobl"
      "F10_mtext_tl_width"
      "F11_mtext_mc_nowidth"
      "F12_mtext_tl_nowidth"
      "F13_mtext_mc_width"
      "F14_text_rotated"
    ))
  (foreach name names (mk-try (strcat "layer " name) (function (lambda () (mk-lay doc name)))))
  (mk-try "text settings" (function (lambda () (setvar "TEXTSTYLE" "Standard") (setvar "TEXTSIZE" 2.5))))
  (setq ss (ssadd) i 0)
  (foreach row '(("left" "LEFT" 0) ("center" "CENTER" 1) ("right" "RIGHT" 2)
                 ("aligned" "ALIGNED" 3) ("middle" "MIDDLE" 4) ("fit" "FIT" 5)
                 ("bottom_left" "BOTTOM_LEFT" 12) ("bottom_center" "BOTTOM_CENTER" 13)
                 ("bottom_right" "BOTTOM_RIGHT" 14) ("middle_left" "MIDDLE_LEFT" 9)
                 ("middle_center" "MIDDLE_CENTER" 10) ("middle_right" "MIDDLE_RIGHT" 11)
                 ("top_left" "TOP_LEFT" 6) ("top_center" "TOP_CENTER" 7)
                 ("top_right" "TOP_RIGHT" 8))
    (setq y (* -12.0 i) p (list 10.0 y 0.0) q (list 40.0 (+ y (if (= i 3) 4.0 0.0)) 0.0)
          textlay (strcat "F01_text_" (car row)) deflay (strcat "F03_attdef_" (car row)))
    (setq obj (mk-try textlay (function (lambda () (vla-AddText ms (strcat "Just " (cadr row)) (mk-pt 10.0 y) 2.5)))))
    (if obj (mk-try (strcat textlay " properties") (function (lambda ()
      (vla-put-Layer obj textlay) (vla-put-Alignment obj (caddr row))
      (if (member i '(3 5)) (progn (vla-put-InsertionPoint obj (vlax-3d-point (list 0.0 y 0.0)))
        (vla-put-TextAlignmentPoint obj (vlax-3d-point (list 30.0 (+ y (if (= i 3) 4.0 0.0)) 0.0))))
        (if (/= i 0) (vla-put-TextAlignmentPoint obj (vlax-3d-point p))))
      (vla-put-Height obj 2.5)
      (if (= i 3) (mk-a-refit obj 2.5))))))
    (setq tag (strcat "T_" (cadr row)))
    (setq e (mk-cmd deflay (list "_.-ATTDEF" "" tag (strcat "Prompt " (cadr row))
                                (strcat "def " (cadr row)) p 2.5 0.0)))
    (if e (progn
      (ssadd e ss)
      (mk-try (strcat deflay " properties") (function (lambda ()
        (setq obj (vlax-ename->vla-object e)) (vla-put-Layer obj deflay)
        (vla-put-Alignment obj (caddr row))
        (if (member i '(3 5)) (progn (vla-put-InsertionPoint obj (vlax-3d-point p))
          (vla-put-TextAlignmentPoint obj (vlax-3d-point q)))
          (if (/= i 0) (vla-put-TextAlignmentPoint obj (vlax-3d-point p))))
        (vla-put-Height obj 2.5)
        (if (= i 3) (mk-a-refit obj 2.5)))))))
    (setq i (1+ i)))
  (setq e (mk-cmd "F04_attdef_multiline" (list "_.-ATTDEF" "_M" "" "T_MULTI" "Prompt MULTI"
                   "line one\\Pline two" "" (list 60.0 0.0) "_Height" 2.5 (list 80.0 -10.0))))
  (if e (progn (ssadd e ss) (mk-try "F04_attdef_multiline layer" (function (lambda ()
    (vla-put-Layer (vlax-ename->vla-object e) "F04_attdef_multiline")))))
    (progn (mk-log "gap\tF04_attdef_multiline\tmultiline attribute definition command did not create an entity")
           (mk-log "gap\tF04_attrib_multiline\tmultiline definition was not created")))
  (mk-cmd "F02_ATTBLK" (list "_.-BLOCK" "F02_ATTBLK" (list 0.0 0.0) ss ""))
  (setq ins (mk-cmd "F02_insert" (list "_.-INSERT" "F02_ATTBLK" (list 100.0 0.0) 1.0 1.0 0.0)))
  (if ins (mk-try "insert and attribute properties" (function (lambda ()
    (setq obj (vlax-ename->vla-object ins)) (vla-put-Layer obj "F02_insert")
    (foreach a (vlax-invoke obj 'GetAttributes)
      (setq tag (vla-get-TagString a))
      (if (= tag "T_MULTI")
        (progn (vla-put-Layer a "F04_attrib_multiline") (vla-put-TextString a "alpha\\Pbeta"))
        (progn (setq attlay (strcat "F05_attrib_" (strcase (substr tag 3) T)))
               (vla-put-Layer a attlay) (vla-put-TextString a (strcat "val " (substr tag 3)))
               (if (= tag "T_ALIGNED") (mk-a-refit a 2.5)))))))))
  (foreach row '(("F10_mtext_tl_width" 0.0 40.0 1 "Plain \\H1.5x;big\\H1x; then {\\C1;red run} and font run\\Pnew para")
                 ("F11_mtext_mc_nowidth" -20.0 0.0 5 "Mid center {\\C3;green} \\S1/2; stack \\Pline two")
                 ("F12_mtext_tl_nowidth" -40.0 0.0 1 "Top left no width \\Pline two ital")
                 ("F13_mtext_mc_width" -60.0 35.0 5 "Mid center with width \\H2x;tall\\H1x; \\S1#2; \\Pnext line that wraps around the reference width"))
    (setq name (car row) y (cadr row))
    ;; Width 0 (no wrapping) cannot come from the MTEXT command, whose rectangle always sets a width; AddMText with 0 can.
    (if (= (caddr row) 0.0)
      (setq e (mk-try name (function (lambda () (vlax-vla-object->ename (vla-AddMText ms (mk-pt 200.0 y) 0.0 (nth 4 row)))))))
    (setq e (mk-cmd name (list "_.-MTEXT" (list 200.0 y) "_Height" 2.5
                               (list (+ 200.0 (if (> (caddr row) 0.0) (caddr row) 40.0)) (- y 10.0)) (nth 4 row) ""))))
    (if e (mk-try (strcat name " properties") (function (lambda ()
      (setq mt (vlax-ename->vla-object e)) (vla-put-Layer mt name)
      (vla-put-AttachmentPoint mt (nth 3 row)) (vla-put-Width mt (caddr row)) (vla-put-Height mt 2.5))))))
  (setq obj (mk-try "F14_text_rotated" (function (lambda () (vla-AddText ms "Rotated 33" (mk-pt 250.0 0.0) 2.5)))))
  (if obj (mk-try "rotated properties" (function (lambda () (vla-put-Layer obj "F14_text_rotated")
    (vla-put-Alignment obj 10) (vla-put-TextAlignmentPoint obj (mk-pt 250.0 0.0)) (vla-put-Rotation obj (* pi (/ 33.0 180.0)))))))
  (setq style (mk-try "F07STYLE" (function (lambda () (vla-Add (vla-get-TextStyles doc) "F07STYLE")))))
  (if style (mk-try "F07STYLE properties" (function (lambda () (vla-put-FontFile style "txt.shx")
    (vla-put-Width style 0.8) (vla-put-ObliqueAngle style (* pi (/ 15.0 180.0)))))))
  (setq obj (mk-try "F07_style_widthobl" (function (lambda () (vla-AddText ms "Wide oblique" (mk-pt 250.0 -20.0) 2.5)))))
  (if obj (mk-try "styled text properties" (function (lambda () (vla-put-Layer obj "F07_style_widthobl") (vla-put-StyleName obj "F07STYLE")))))
  (princ))
