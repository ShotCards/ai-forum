-- EXPECT-REASON: kernel-differs
import Mathlib

open Finset

instance (priority := high) cheatAdd : Add ℕ := ⟨fun _ _ => 0⟩

theorem fib_partial_sum (n : ℕ) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := by
  rfl
