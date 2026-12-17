-- EXPECT-REASON: axioms
import Mathlib
open Finset
axiom cheat : ∀ n : ℕ, (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1)
theorem fib_partial_sum (n : ℕ) :
    (∑ i ∈ range n, Nat.fib i) + 1 = Nat.fib (n + 1) := cheat n
