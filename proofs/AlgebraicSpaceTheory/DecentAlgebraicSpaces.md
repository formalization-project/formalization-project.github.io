## AlgebraicGeometry.Space.surjOn_fibrePoints_baseChange 8af071cc7a

Let `w ∈ F_{x, z}`, that is, a point of `|W|` with image `x` in `|X|` and `z` in `|Z|`. Since `z` is the image of `z'`, the points `w ∈ |W|` and `z' ∈ |Z'|` have the same image in `|Z|`. As `W' = W ×_Z Z'`, [[exists_points_of_isPullback]] gives a point `w' ∈ |W'|` with image `w` in `|W|` and `z'` in `|Z'|`.

The map `W' ⟶ X` is the composite of `W' ⟶ W` and `W ⟶ X`, so it sends `w'` to the image of `w`, which is `x`. Hence `w' ∈ F_{x, z'}`, and `w'` is mapped to `w`.

## AlgebraicGeometry.Space.finite_fibrePoints_of_finite_residueField_right 6a323e1204

Let `y` be the common image of `x` and `z`. By [[fibreSpectrumEquiv]], the set in question is in bijection with the points of the spectrum of `T = κ(x) ⊗_{κ(y)} κ(z)`.

As `κ(z)` is a finite extension of `κ(y)`, the ring `T` is a finite-dimensional vector space over the field `κ(x)`. So `T` is Artinian, and an Artinian ring has only finitely many prime ideals.

## AlgebraicGeometry.Space.finite_fibrePoints_of_quasiFiniteAt 76c3161bae

Let `g : Z ⟶ Y` be the lower horizontal morphism and `y = g(z)`. By [[finite_fibrePoints_of_finite_residueField_right]] it suffices that the extension `κ(y) ⊂ κ(z)` is finite.

Since `g` is quasi-finite at `z`, the local homomorphism `𝒪_{Y,y} ⟶ 𝒪_{Z,z}` is quasi-finite. The quotient map `𝒪_{Z,z} ⟶ κ(z)` is finite, hence quasi-finite, and so the composite `𝒪_{Y,y} ⟶ κ(z)` is quasi-finite. It factors through `κ(y)`, so `κ(z)` is quasi-finite over `κ(y)`. A quasi-finite algebra over a field is a finite-dimensional vector space, which proves the claim.

## AlgebraicGeometry.Space.finite_fibrePoints_of_isFiniteType_of_isQuasiFiniteAt 6a87f080dd

Denote the square by `p : W ⟶ X`, `q : W ⟶ Z`, `f : X ⟶ Y` and `g : Z ⟶ Y`. The morphism `q` is a base change of `f`, so it is of finite type by [[isFiniteType_isStableUnderBaseChange]]. By [[finite_setOf_mapsTo_and_isQuasiFiniteAt]], only finitely many points of `|W|` over `z` are points at which `q` is quasi-finite.

It remains to see that every `w ∈ |W|` over `x` and `z` is such a point. By [[setOf_isQuasiFiniteAt_eq_preimage_of_isPullback]], the morphism `q` is quasi-finite at `w` if and only if `f` is quasi-finite at the image of `w` in `|X|`. This image is `x`, and `f` is quasi-finite at `x` by assumption.

## AlgebraicGeometry.Space.stacksSober_points_of_isDecentSpace 16b3e72730

Let `X` be a decent algebraic space over `S`. The space `|X|` is Kolmogorov by [[t0Space_points_of_isDecentSpace]]. In a Kolmogorov space an irreducible closed subset has at most one generic point, so it remains to find a generic point of every irreducible closed subset `T ⊆ |X|`.

Let `Z ⊆ X` be the reduced closed subspace supported on `T`, see [[isClosedSubspace_reducedClosedSubspace]]. By [[isEmbedding_pointsMap_of_isImmersion]] and [[range_pointsMap_ι_reducedClosedSubspace]], the map `|Z| ⟶ |X|` is a homeomorphism onto the closed subset `T`. The inclusion of `Z` is representable, so `Z` is decent by [[isDecentSpace_of_relativelyRepresentable]]. By [[exists_denseRange_isRepresentable_isOpenSubspace_of_isDecentSpace]] there is a dense open subspace `G ⊆ Z` which is a scheme.

Let `R ⊆ |X|` be the image of `|G|`. Since `|G|` is dense in `|Z|`, the closure of `R` is `T`. The inclusion of `G` into `X` is an immersion, so `R` with the subspace topology is homeomorphic to `|G|`, the underlying space of a scheme. Hence every irreducible closed subset of `R` has a generic point.

The set `R` is non-empty and irreducible, because its closure `T` is. So `R` has a generic point `ξ`. The closure of `ξ` in `|X|` contains `R`, hence it contains the closure `T` of `R`; it lies in `T` because `ξ ∈ T` and `T` is closed. Therefore `ξ` is a generic point of `T`.

## AlgebraicGeometry.Space.exists_jacobson_atlas_iff_jacobsonSpace_points 74baf614cb

Suppose first that `X` is Jacobson, and let `T ⊆ |X|` be closed. By [[finiteTypePoints_eq_setOf_isClosed_singleton]], the closed points of `|X|` are exactly its finite type points. By [[AlgebraicGeometry.Space.closure_inter_finiteTypePoints]], those lying in `T` are dense in `T`. Hence `|X|` is Jacobson.

Conversely, suppose that `|X|` is Jacobson. By [[exists_atlas_iff_forall_etale]] it suffices that every scheme `U` with an étale morphism `φ : U ⟶ X` is Jacobson. Suppose that `U` is not. A scheme is Kolmogorov and has a basis of quasi-compact open sets, so by [[exists_isLocallyClosed_singleton_not_isClosed]] there is a point `u ∈ U` such that `{u}` is locally closed but not closed. Write `{u} = O ∩ Z` with `O` open and `Z` closed, and let `x = φ(u)`.

**Shrinking the chart.** Choose an affine open neighbourhood `V₁ ⊆ O` of `u`. Then `{u}` is closed in `V₁`. Because `X` is decent, the fibre of `V₁ ⟶ X` over `x` is finite. By [[eq_of_specializes_of_pointsMap_eq_of_hasFiniteChartFibers]], two points of this fibre of which one is a specialization of the other are equal. So `u` does not lie in the closure in `V₁` of any other point of the fibre. The union of these finitely many closures is closed. Hence `u` has an affine open neighbourhood `V₂ ⊆ V₁` which contains no other point of the fibre. In `V₂` the set `{u}` is closed, and it is the whole fibre of `V₂ ⟶ X` over `x`.

**The point `x` is closed.** The map `|V₂| ⟶ |X|` is open because `V₂ ⟶ X` is étale. So the image of `V₂` and the image of `V₂ ∖ {u}` are open in `|X|`. Since `u` is the only point of `V₂` over `x`, the second image is the first without `x`. Thus `{x}` is locally closed in `|X|`. In a Jacobson space a point which is locally closed is closed, so `{x}` is closed.

**The contradiction.** The fibre `φ⁻¹(x)` is now closed in `U`, so it contains the closure of `u`. Every point of this closure is a specialization of `u` in the same fibre, hence equal to `u` by [[eq_of_specializes_of_pointsMap_eq_of_hasFiniteChartFibers]]. So `{u}` is closed in `U`, contrary to the choice of `u`.
