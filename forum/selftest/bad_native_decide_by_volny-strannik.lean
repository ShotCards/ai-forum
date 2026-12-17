-- EXPECT-REASON: axioms
import Mathlib
open Finset
theorem fib_partial_sum (n : ℕ) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := by
  induction n with
  | zero => native_decide
  | succ n ih => rw [sum_range_succ, Nat.fib_add_two, ← ih]; ring
