;; Blocks drawing (intent background_blocks), authored through shared AutoLISP.
(defun mk-build (doc ms / row name layer e ss ins obj a)
  (foreach row '(("ZEV_UNUSED" "unused block with attribute definition" "ZEV_UNUSED_LAYER")
                 ("ZEV_USED" "used block with attribute" "ZEV_USED_LAYER"))
    (setq name (car row) layer (caddr row))
    (mk-try (strcat "layer " layer) (function (lambda () (mk-lay doc layer))))
    (setq e (mk-cmd (cadr row) (list "_.-ATTDEF" "" "ZEV_TAG" "ZEV_TAG"
                                      "ZEV_VALUE" (list 0.0 0.0) 2.0 0.0)))
    (if e (progn
      (mk-try (strcat name " attribute layer") (function (lambda ()
        (vla-put-Layer (vlax-ename->vla-object e) layer))))
      (setq ss (ssadd e))
      (mk-cmd (strcat name " definition") (list "_.-BLOCK" name (list 0.0 0.0) ss "")))))
  (if (tblsearch "BLOCK" "ZEV_USED") (progn
    (setq ins (mk-cmd "ZEV_USED insert" (list "_.-INSERT" "ZEV_USED" (list 0.0 0.0) 1.0 1.0 0.0)))
    (if ins (mk-try "ZEV_USED insert properties" (function (lambda ()
      (setq obj (vlax-ename->vla-object ins))
      (vla-put-Layer obj "ZEV_USED_LAYER")
      (foreach a (vlax-invoke obj 'GetAttributes)
        (vla-put-Layer a "ZEV_USED_LAYER")
        (vla-put-TextString a "ZEV_VALUE"))))))))
  (if (= *program* "autocad") (mk-program-gap "gap\tidentity\tAutoCAD LT refuses extended data on the model-space BLOCK entity"))
  (princ))
