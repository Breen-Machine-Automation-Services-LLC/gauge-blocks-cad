;; Regions and solids drawing (intent future_k_regions_solids), authored through shared AutoLISP. Same content as the
;; BricsCAD-authored drawing: a region from a circle of radius 10, and a 12 x 8 x 6 box.
(defun mk-build (doc ms / c reg box)
  (foreach n '("F152_region" "F154_solid3d") (mk-lay doc n))
  (setq c (vla-AddCircle ms (mk-pt 0.0 0.0) 10.0))
  (vla-put-Layer c "F152_region")
  (setq reg (mk-try "AddRegion" (function (lambda () (vla-AddRegion ms (mk-arr (list c)))))))
  (if reg (foreach rg (vlax-safearray->list (vlax-variant-value reg)) (vla-put-Layer rg "F152_region")))
  (vla-Delete c)
  ;; AutoCAD LT refuses vla-AddBox (SetObjectId failed); the BOX command makes the same solid, on the current layer.
  (mk-on-layer "F154_solid3d" (function (lambda () (mk-cmd "BOX" (list "_.BOX" (list 80.0 0.0 0.0) (list 92.0 8.0 0.0) 6.0))))))
