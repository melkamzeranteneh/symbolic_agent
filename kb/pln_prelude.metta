!(import! &self (library lib_pln))

(: => (-> Atom Atom %Undefined% %Undefined%))
(= (=> (cons , $args) $conclusion $implication-stv)
   (progn
     (cut)
     (add-atom &self
       (= $conclusion
          (Truth_ModusPonens
            (foldl-atom $args (stv 1.0 1.0) Truth_ModusPonens)
            $implication-stv)))))
(= (=> $premise $conclusion $implication-stv)
   (add-atom &self
     (= $conclusion (Truth_ModusPonens $premise $implication-stv))))

(: ? (-> Atom %Undefined%))
(= (? $goal)
   (unique-atom
     (collapse
       ($goal
         (progn
           (reduce $goal)
           (foldl-atom
             (collapse (reduce $goal))
             (stv 0.5 0.0)
             Truth_Revision))))))