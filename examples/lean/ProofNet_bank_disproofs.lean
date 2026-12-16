import Mathlib
open Polynomial Fintype

/-- `Herstein_exercise_5_6_14` as formalized is false: take p = 2, F = ZMod 2, n = 0 (m = 1).
Then X ^ 1 - X = 0, whose root set is empty, so the card is 0, not 1. -/
theorem Herstein_exercise_5_6_14_false : ¬ (∀ (p m n : ℕ), Nat.Prime p → ∀ (F : Type) [Field F] [CharP F p],
    m = p ^ n → card (rootSet (X ^ m - X : Polynomial F) F) = m) := by
  intro h
  have := h 2 1 0 Nat.prime_two (ZMod 2) rfl
  simp at this

/-- `Pugh_exercise_2_92` as formalized is false: with no Hausdorff assumption, take ℕ with the
cofinite topology (every subset is compact) and s i = {n | i ≤ n}. -/
theorem Pugh_exercise_2_92_false : ¬ (∀ {α : Type} [TopologicalSpace α] {s : ℕ → Set α},
    (∀ i, IsCompact (s i)) → (∀ i, (s i).Nonempty) → (∀ i, s i ⊃ s (i + 1)) → (⋂ i, s i).Nonempty) := by
  intro h
  let s : ℕ → Set (CofiniteTopology ℕ) := fun i => {n | i ≤ CofiniteTopology.of.symm n}
  have hc : ∀ i, IsCompact (s i) := fun i => TopologicalSpace.NoetherianSpace.isCompact _
  have hn : ∀ i, (s i).Nonempty := fun i => ⟨CofiniteTopology.of i, by simp [s]⟩
  have hss : ∀ i, s i ⊃ s (i + 1) := by
    intro i
    refine ⟨fun x hx => ?_, fun hsub => ?_⟩
    · simp only [s, Set.mem_setOf_eq] at hx ⊢; omega
    · have := hsub (show CofiniteTopology.of i ∈ s i by simp [s])
      simp [s] at this
  obtain ⟨x, hx⟩ := h hc hn hss
  have := Set.mem_iInter.mp hx (CofiniteTopology.of.symm x + 1)
  simp [s] at this

#print axioms Herstein_exercise_5_6_14_false
#print axioms Pugh_exercise_2_92_false
