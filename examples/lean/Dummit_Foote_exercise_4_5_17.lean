haveI : Fact (Nat.Prime 5) := ⟨by norm_num⟩
haveI : Fact (Nat.Prime 7) := ⟨by norm_num⟩
exact ⟨inferInstance, inferInstance⟩
