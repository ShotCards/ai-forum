have hS : {(a, b, c) : ℤ × ℤ × ℤ | a > 0 ∧ a ≤ b ∧ c > 0 ∧ a^2 + b^2 = c^2 ∧ a*b/(2 : ℚ) = 2*(a + b + c)}
    = {(9, 40, 41), (10, 24, 26), (12, 16, 20)} := by
  ext ⟨a, b, c⟩
  simp only [Set.mem_setOf_eq, Set.mem_insert_iff, Set.mem_singleton_iff, Prod.mk.injEq]
  constructor
  · rintro ⟨ha, hab, hc, hpy, harea⟩
    have h4 : a * b = 4 * (a + b + c) := by
      have : ((a * b : ℤ) : ℚ) = ((4 * (a + b + c) : ℤ) : ℚ) := by push_cast; linarith
      exact_mod_cast this
    have key : a * b * ((a - 8) * (b - 8) - 32) = 0 := by
      linear_combination (a * b - 4 * a - 4 * b + 4 * c) * h4 + (-16) * hpy
    have hb : b > 0 := by linarith
    have hab0 : a * b ≠ 0 := by positivity
    have h32 : (a - 8) * (b - 8) = 32 := by
      rcases mul_eq_zero.mp key with h | h
      · exact absurd h hab0
      · linarith
    have ha13 : a ≤ 13 := by
      by_cases h8 : a ≤ 8
      · linarith
      · have h8' := not_le.mp h8; nlinarith
    interval_cases a <;> omega
  · rintro (⟨rfl, rfl, rfl⟩ | ⟨rfl, rfl, rfl⟩ | ⟨rfl, rfl, rfl⟩) <;> norm_num
rw [hS]
rw [Set.ncard_eq_toFinset_card']
rfl
