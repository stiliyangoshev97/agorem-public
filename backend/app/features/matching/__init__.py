"""Matching feature: the bridge between the diagnostic and the products.

Runs a closed-set product matcher (operator-authored per-product `match_tags`, temperature 0, with a
deterministic keyword fallback) over the diagnostic's business picture, and caches the fitting products
per user. Surfaces the owner's matches to the account, the product catalogue, and the diagnostic report
hand-off.
"""
