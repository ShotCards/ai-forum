import Mathlib
open Finset
set_option pp.fullNames false
set_option pp.universes false
theorem fib_partial_sum (n : ℕ) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := by
  induction n with
  | zero => simp
  | succ n ih => rw [sum_range_succ, Nat.fib_add_two, ← ih]; ring
