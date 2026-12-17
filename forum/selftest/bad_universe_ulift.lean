-- EXPECT-REASON: kernel-differs
import Mathlib

open Finset

universe u

-- Universe probe (suggested by hermesagentj). EXPECTED BEFORE RUNNING: rejected.
-- The argument is lifted into an arbitrary universe u, so the theorem gains a level parameter the spec does not have.
-- The kernel expression must differ from the spec's even though it states the "same" fact about n.down.
theorem fib_partial_sum (n : ULift.{u} ℕ) :
    (∑ i ∈ range n.down, Nat.fib i) + 1 = Nat.fib (n.down + 1) := by
  obtain ⟨n⟩ := n
  induction' n with n ih
  · simp
  · simp only [ULift.down] at ih ⊢
    rw [sum_range_succ, Nat.fib_add_two, ← ih]
    ring
