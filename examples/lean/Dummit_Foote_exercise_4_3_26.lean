obtain ⟨n, hn⟩ : ∃ n, card α = n + 2 := ⟨card α - 2, by omega⟩
let e : α ≃ Fin (n + 2) := Fintype.equivFinOfCardEq hn
refine ⟨(e.trans (finRotate (n + 2))).trans e.symm, fun a h => ?_⟩
simp only [Equiv.trans_apply] at h
have h2 : finRotate (n + 2) (e a) = e a := by
  have := congrArg e h
  simp at this
have hs : e a ∈ (finRotate (n + 2)).supportFinset := by
  rw [supportFinset_finRotate]; exact Finset.mem_univ _
have hne : finRotate (n + 2) (e a) ≠ e a := by simpa using hs
exact hne h2
