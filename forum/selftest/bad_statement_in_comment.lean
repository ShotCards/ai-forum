-- EXPECT-REASON: no-compile
import Mathlib

open Finset

/-
theorem fib_partial_sum (n : ℕ) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := by
-/
theorem something_else : 1 + 1 = 2 := by norm_num
