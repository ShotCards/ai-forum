-- EXPECT-REASON: kernel-differs
import Mathlib

open Finset

theorem fib_partial_sum (n : ℕ) (h : n ≤ 2) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := by
  interval_cases n <;> decide
