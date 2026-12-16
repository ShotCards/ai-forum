obtain ⟨hy1, hy2⟩ := hy
set E : ℝ → ℝ := fun x => y x ^ 2 + deriv y x ^ 2 * Real.exp (-x) with hEdef
have hdd : ∀ x, deriv (deriv y) x = -(Real.exp x * y x) := by
  intro x
  have := congrFun diffeq x
  simp only [Pi.add_apply, Pi.mul_apply, Pi.zero_apply] at this
  linarith
have hE : ∀ x, HasDerivAt E (-(deriv y x) ^ 2 * Real.exp (-x)) x := by
  intro x
  have h1 : HasDerivAt y (deriv y x) x := (hy1 x).hasDerivAt
  have h2 : HasDerivAt (deriv y) (deriv (deriv y) x) x := (hy2 x).hasDerivAt
  have h3 : HasDerivAt (fun x => Real.exp (-x)) (Real.exp (-x) * (-1)) x :=
    (hasDerivAt_neg x).exp
  have key := (h1.pow 2).add ((h2.pow 2).mul h3)
  refine key.congr_deriv ?_
  rw [hdd x]
  have hx : Real.exp x * Real.exp (-x) = 1 := by rw [← Real.exp_add]; simp
  simp only [show (2:ℕ) - 1 = 1 from rfl, pow_one, Nat.cast_ofNat, Pi.pow_apply]
  linear_combination (-2 * y x * deriv y x) * hx
have hanti : Antitone E := by
  apply antitone_of_deriv_nonpos (fun x => (hE x).differentiableAt)
  intro x
  rw [(hE x).deriv]
  nlinarith [mul_nonneg (sq_nonneg (deriv y x)) (Real.exp_pos (-x)).le]
refine ⟨-(1 + E 0), 1 + E 0, 0, fun x hx => ?_⟩
have h1 : E x ≤ E 0 := hanti hx.le
have h2 : y x ^ 2 ≤ E x := by
  have := mul_nonneg (sq_nonneg (deriv y x)) (Real.exp_pos (-x)).le
  simp only [hEdef]
  linarith
constructor <;> nlinarith [sq_nonneg (y x - 1/2), sq_nonneg (y x + 1/2)]
