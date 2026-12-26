# Multiple-testing correction for strategy research

`benjamini_hochberg` computes Benjamini-Hochberg adjusted p-values in the
original candidate order. It has no configured candidate-count ceiling. Inputs
must be finite numeric p-values in [0, 1]; invalid values fail closed.

This utility is a research control only. It does not make invalid or dependent
p-values valid, does not correct survivorship/selection bias in the underlying
data, and does not replace out-of-sample, walk-forward, robustness or paper-forward
validation. A strategy is not promoted based on an adjusted p-value alone.
Record the full tested candidate universe, data period, assumptions and provenance
alongside every research result.
