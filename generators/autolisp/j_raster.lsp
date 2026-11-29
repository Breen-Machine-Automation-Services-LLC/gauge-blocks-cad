;; Raster drawing (intent feature_j_raster), authored through shared AutoLISP.
;; The PNG carries no resolution, so AutoCAD reports a base image width of 1 unit: scale factor 40 gives the 64 x 48 pixel image a width of 40 units.
(defun mk-build (doc ms / path specs spec image obj)
  (setq path (strcat *asset-dir* "J_img.png"))
  (setq specs
    (list (list "F140_image_plain" (list 0.0 0.0) 0.0)
          (list "F141_image_rotated" (list 60.0 0.0) 25.0)
          (list "F142_image_clip_rect" (list 0.0 50.0) 0.0)
          (list "F143_image_clip_poly" (list 60.0 50.0) 0.0)
          (list "F144_image_adjust" (list 120.0 0.0) 0.0)))
  (foreach spec specs
    (mk-try (strcat "layer " (car spec))
      (function (lambda () (mk-lay doc (car spec)))))
    (setq image
      (mk-on-layer (car spec) (function (lambda ()
        (mk-cmd (strcat "attach " (car spec))
          (list "_.-IMAGE" "_Attach" path (cadr spec) 40.0 (caddr spec)))))))
    (if image
      (progn
        (if (= *program* "bricscad")
          (mk-try (strcat "fit " (car spec)) (function (lambda () (bc-image-fit image 40.0)))))
        (if (= *program* "bricscad")
          (mk-try (strcat "bare image name " (car spec)) (function (lambda () (bc-imagedef-bare-name image)))))
        (mk-try (strcat "set layer " (car spec)) (function (lambda ()
          (setq obj (vlax-ename->vla-object image))
          (vla-put-Layer obj (car spec)))))
        (cond
          ((= (car spec) "F142_image_clip_rect")
            (mk-cmd "clip rectangle" (list "_.IMAGECLIP" image "_New" "_Rectangular"
              (list 6.25 56.25) (list 31.25 75.0))))
          ((= (car spec) "F143_image_clip_poly")
            (mk-cmd "clip polygon" (list "_.IMAGECLIP" image "_New" "_Polygonal"
              (list 66.25 53.125) (list 93.75 57.5) (list 97.5 75.0)
              (list 78.75 78.75) (list 62.5 68.75) "")))
          ((= (car spec) "F144_image_adjust")
            (mk-try "brightness" (function (lambda () (vla-put-Brightness obj 70))))
            (mk-try "contrast" (function (lambda () (vla-put-Contrast obj 30))))
            (mk-try "fade" (function (lambda () (vla-put-Fade obj 20))))))))))
