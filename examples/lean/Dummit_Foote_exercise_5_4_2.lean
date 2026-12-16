rw [Subgroup.commutator_le]
constructor
· intro hN g _ h hh
  rw [commutatorElement_def]
  exact H.mul_mem (hN.conj_mem h hh g) (H.inv_mem hh)
· intro hc
  constructor
  intro n hn g
  have h1 := hc g (Subgroup.mem_top g) n hn
  rw [commutatorElement_def] at h1
  have h2 := H.mul_mem h1 hn
  rwa [inv_mul_cancel_right] at h2
