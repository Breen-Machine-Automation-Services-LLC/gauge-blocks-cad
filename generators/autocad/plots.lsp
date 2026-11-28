;; Plots drawing (intent background_plots), authored in AutoCAD LT.
(defun mk-build (doc ms / setup ss ent)
  ;; empty layout: activate it once, then remove the automatically created floating viewport.
  (mk-cmd "empty layout" (list "_.-LAYOUT" "_New" "ZEV_EMPTY"))
  (mk-try "empty layout activate" (function (lambda () (setvar "CTAB" "ZEV_EMPTY"))))
  (mk-try "empty layout remove default viewport" (function (lambda ()
    (setq ss (ssget "_X" (list (cons 0 "VIEWPORT") (cons 410 "ZEV_EMPTY"))))
    (if ss (repeat (sslength ss)
      (setq ent (ssname ss 0))
      (ssdel ent ss)
      (if (/= (cdr (assoc 69 (entget ent))) 1)
        (vla-Delete (vlax-ename->vla-object ent))))))))
  (mk-try "return to model" (function (lambda () (setvar "CTAB" "Model"))))

  ;; named page setup: use AutoCAD's plot configuration and the standard ISO A4 media.
  (setq setup (mk-try "named page setup" (function (lambda ()
    (vla-Add (vla-get-PlotConfigurations doc) "ZEV_SETUP" :vlax-false)))))
  (if setup (progn
    (mk-try "named page setup device" (function (lambda ()
      (vla-put-ConfigName setup "DWG To PDF.pc3")
      (vla-RefreshPlotDeviceInfo setup))))
    (mk-try "named page setup paper" (function (lambda ()
      (vla-put-CanonicalMediaName setup "ISO_A4_(210.00_x_297.00_MM)"))))
    ;; plot-style table reference: preserve the invented name if LT accepts it.
    (if (not (mk-try "plot-style table reference" (function (lambda ()
      (vla-put-StyleSheet setup "ZEV_STYLE.ctb") T))))
      (mk-log "gap\tplot-style table reference\tAutoCAD LT rejected the invented CTB name.")))
    (mk-log "gap\tnamed page setup\tAutoCAD LT could not create the plot configuration."))
  (mk-log "gap\tidentity\tAutoCAD LT refuses extended data on the model-space BLOCK entity.")
  (princ))
