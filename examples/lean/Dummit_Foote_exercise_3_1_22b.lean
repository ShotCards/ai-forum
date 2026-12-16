constructor
intro n hn g
rw [Subgroup.mem_iInf] at hn ⊢
intro i
exact (hH i).conj_mem n (hn i) g
