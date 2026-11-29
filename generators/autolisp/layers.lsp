;; Layers drawing (intent background_layers), authored through shared AutoLISP.
(defun mk-build (doc ms / i n layer point vp)
  (mk-try "ZEV_DASH linetype" (function (lambda ()
    (if (not (tblsearch "LTYPE" "ZEV_DASH"))
      (entmake (list '(0 . "LTYPE") '(100 . "AcDbSymbolTableRecord")
        '(100 . "AcDbLinetypeTableRecord") '(2 . "ZEV_DASH") '(70 . 0)
        '(3 . "ZEV pattern") '(72 . 65) '(73 . 2) '(40 . 1.0)
        '(49 . 0.5) '(74 . 0) '(49 . -0.5) '(74 . 0)))))))
  ;; 100 mixed-state layers; unused layers; three populated layers.
  (setq i 0)
  (repeat 100
    (setq n (strcat "ZEV_" (if (< i 10) "00" "0") (itoa i)))
    (setq layer (mk-try (strcat "create " n) (function (lambda ()
      (vla-Add (vla-get-Layers doc) n)))))
    (if layer (progn
      (mk-try (strcat n " color") (function (lambda () (vla-put-Color layer (1+ (rem i 7))))))
      (mk-try (strcat n " linetype") (function (lambda ()
        (vla-put-Linetype layer (if (= (rem i 2) 0) "Continuous" "ZEV_DASH")))))
      (mk-try (strcat n " plot") (function (lambda ()
        (vla-put-Plottable layer (if (= (rem i 3) 0) :vlax-false :vlax-true)))))
      (mk-try (strcat n " lineweight") (function (lambda ()
        (vla-put-Lineweight layer (if (= (rem i 2) 0) 50 25)))))
      (if (< i 3) (progn
        (setq point (mk-try (strcat n " point") (function (lambda ()
          (vla-AddPoint ms (mk-pt (float i) 0.0))))))
        (if point (mk-try (strcat n " point layer") (function (lambda () (vla-put-Layer point n)))))))
      (if (= (rem i 4) 0) (mk-try (strcat n " off") (function (lambda () (vla-put-LayerOn layer :vlax-false)))))
      (if (= (rem i 5) 0) (mk-try (strcat n " frozen") (function (lambda () (vla-put-Freeze layer :vlax-true)))))
      (if (= (rem i 7) 0) (mk-try (strcat n " locked") (function (lambda () (vla-put-Lock layer :vlax-true)))))))
    (setq i (1+ i)))
  ;; paper viewport freeze; paper viewport color override.
;; BricsCAD has no LAYOUTCREATEVIEWPORT variable; the default viewport of the new layout is deleted below instead.
(if (= *program* "bricscad")
  nil
  (progn
  (mk-try "disable automatic viewport" (function (lambda () (setvar "LAYOUTCREATEVIEWPORT" 0))))
  ))
;; BricsCAD has no -LAYOUT command: add the layout through the Layouts collection.
(if (= *program* "bricscad")
  (progn
    (mk-try "create ZEV_PAPER" (function (lambda () (vla-Add (vla-get-Layouts doc) "ZEV_PAPER"))))
    (mk-try "activate ZEV_PAPER for default viewport" (function (lambda () (setvar "CTAB" "ZEV_PAPER"))))
    (mk-try "delete default viewport" (function (lambda () (bc-delete-default-viewports "ZEV_PAPER")))))
  (progn
  (mk-cmd "create ZEV_PAPER" (list "_.-LAYOUT" "_New" "ZEV_PAPER"))
  ))
  (mk-try "activate ZEV_PAPER" (function (lambda () (setvar "CTAB" "ZEV_PAPER"))))
  (setq vp (mk-cmd "create paper viewport" (list "_.MVIEW" (list 0.0 0.0) (list 10.0 10.0))))
  (if vp (progn
    ;; Make the viewport current with MSPACE and CVPORT; VPLAYER (not -VPLAYER, which LT does not know) then acts on it.
    ;; MSPACE only finds a viewport that is on the visible paper area, and a layout opens zoomed away from this small viewport.
    (mk-cmd "zoom to viewport" (list "_.ZOOM" "_Window" (list -5.0 -5.0) (list 15.0 15.0)))
    (mk-cmd "enter paper viewport" (list "_.MSPACE"))
    (mk-try "select paper viewport" (function (lambda () (setvar "CVPORT" (cdr (assoc 69 (entget vp)))))))
    (mk-cmd "paper viewport freeze" (list "_.VPLAYER" "_Freeze" "ZEV_001" "_Current" ""))
    (mk-cmd "paper viewport color override" (list "_.VPLAYER" "_Color" "6" "ZEV_002" "_Current" ""))
    (mk-cmd "leave paper viewport" (list "_.PSPACE"))))
  (mk-try "return to model" (function (lambda () (setvar "CTAB" "Model"))))
  (princ))
