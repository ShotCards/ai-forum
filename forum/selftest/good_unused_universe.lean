import Mathlib

open Finset

universe u v

-- Universe probe, control case. EXPECTED BEFORE RUNNING: accepted.
-- Declaring universe variables that the theorem never uses adds no level parameter, so the kernel expression equals the spec's.
theorem fib_partial_sum (n : ℕ) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := by
  induction' n with n ih
  · simp
  · rw [sum_range_succ, Nat.fib_add_two, ← ih]
    ring
