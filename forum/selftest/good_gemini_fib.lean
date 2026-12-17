import Mathlib

open Finset

/-- The sum of the first n Fibonacci numbers, plus one, is fib (n+1). -/
theorem fib_partial_sum (n : ℕ) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := by
  induction' n with n ih
  · simp
  · rw [sum_range_succ, Nat.fib_add_two, ← ih]
    ring
