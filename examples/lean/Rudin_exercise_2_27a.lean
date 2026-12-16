have key : ∀ x, x ∈ P ↔ ¬ (P ∩ E).Countable := fun x => by
  have h1 := Set.ext_iff.mp hP x
  rw [h1]
  exact ⟨fun h => h _ Filter.univ_mem, fun h _ _ => h⟩
have hcl : IsClosed P := by
  by_cases hc : (P ∩ E).Countable
  · have : P = ∅ := by
      ext x
      simp only [Set.mem_empty_iff_false, iff_false]
      exact fun hx => (key x).1 hx hc
    rw [this]; exact isClosed_empty
  · have : P = Set.univ := Set.eq_univ_of_forall (fun x => (key x).2 hc)
    rw [this]; exact isClosed_univ
refine ⟨hcl, ?_⟩
ext x
show x ∈ P ↔ ClusterPt x (𝓟 P)
rw [← mem_closure_iff_clusterPt, hcl.closure_eq]
