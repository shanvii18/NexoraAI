-- NEXORA catalogue analytics.
-- Runs on PostgreSQL (CI) and SQLite (local) over the tables created by
-- backend/migrations (alembic upgrade head) and filled by
-- `python -m app.analytics.sync`.
-- Each query starts with a "-- name:" line; tests/validate_analytics.py runs
-- every one of them and checks the answers.

-- name: status_by_brand
-- Data quality per brand: how many products passed validation.
SELECT
    COALESCE(brand_name, '(no brand)')                                   AS brand,
    COUNT(*)                                                             AS product_count,
    SUM(CASE WHEN validation_status = 'VALID' THEN 1 ELSE 0 END)         AS valid,
    SUM(CASE WHEN validation_status = 'NEEDS_REVIEW' THEN 1 ELSE 0 END)  AS needs_review,
    SUM(CASE WHEN validation_status = 'WARNING' THEN 1 ELSE 0 END)       AS warning,
    ROUND(100.0 * SUM(CASE WHEN validation_status = 'VALID' THEN 1 ELSE 0 END) / COUNT(*), 1) AS valid_pct
FROM products
GROUP BY COALESCE(brand_name, '(no brand)')
ORDER BY product_count DESC, MAX(brand_name) IS NULL, brand;

-- name: attribute_fill_rate
-- For each standardized attribute label ("Max pressure" and "Maximum Pressure"
-- count together): in how many products it was extracted with a value.
SELECT
    a.canonical_label                                                    AS label,
    COUNT(DISTINCT a.product_id)                                         AS products_with_value,
    ROUND(100.0 * COUNT(DISTINCT a.product_id) / (SELECT COUNT(*) FROM products), 1) AS fill_pct
FROM product_attributes a
WHERE a.canonical_label IS NOT NULL
  AND COALESCE(a.normalized_value, a.value, a.raw_value) IS NOT NULL
GROUP BY a.canonical_label
ORDER BY products_with_value DESC, a.canonical_label;

-- name: label_spellings
-- Raw labels that were standardized to the same name: where suppliers and the
-- model disagree on wording.
SELECT
    canonical_label,
    COUNT(DISTINCT label)                                                AS spellings,
    MIN(label)                                                           AS example_a,
    MAX(label)                                                           AS example_b
FROM product_attributes
WHERE canonical_label IS NOT NULL
GROUP BY canonical_label
HAVING COUNT(DISTINCT label) > 1
ORDER BY spellings DESC, canonical_label;

-- name: brand_spellings
-- Manufacturers whose products carry more than one brand spelling: candidates
-- for an approved brand alias (see /api/vocabulary/suggestions).
SELECT
    manufacturer_name,
    COUNT(DISTINCT brand_name)                                           AS spellings,
    MIN(brand_name)                                                      AS example_a,
    MAX(brand_name)                                                      AS example_b
FROM products
WHERE manufacturer_name IS NOT NULL AND brand_name IS NOT NULL
GROUP BY manufacturer_name
HAVING COUNT(DISTINCT brand_name) > 1
ORDER BY spellings DESC, manufacturer_name;

-- name: top_issues
-- The most frequent validation problems: what to fix upstream first.
SELECT
    kind,
    detail,
    COUNT(*)                                                             AS occurrences
FROM product_issues
GROUP BY kind, detail
ORDER BY occurrences DESC, kind, detail
LIMIT 10;

-- name: confidence_bands
-- Distribution of model confidence, and how much of each band needs review.
SELECT
    CASE
        WHEN confidence_score IS NULL THEN 'unknown'
        WHEN confidence_score >= 0.9 THEN 'high (>= 0.9)'
        WHEN confidence_score >= 0.7 THEN 'medium (0.7-0.9)'
        ELSE 'low (< 0.7)'
    END                                                                  AS band,
    COUNT(*)                                                             AS product_count,
    SUM(CASE WHEN human_review_required THEN 1 ELSE 0 END)               AS sent_to_review
FROM products
GROUP BY 1
ORDER BY band;

-- name: review_activity
-- Audit trail: decisions per reviewer.
SELECT
    COALESCE(reviewed_by, '(auth off)')                                  AS reviewer,
    review_action,
    COUNT(*)                                                             AS decisions
FROM products
WHERE review_action IS NOT NULL
GROUP BY COALESCE(reviewed_by, '(auth off)'), review_action
ORDER BY reviewer, review_action;

-- name: review_backlog
-- Products still waiting for a human, lowest confidence first.
SELECT
    product_id,
    brand_name,
    product_name,
    validation_status,
    confidence_score
FROM products
WHERE human_review_required
  AND review_action IS NULL
ORDER BY confidence_score IS NULL, confidence_score, product_id
LIMIT 20;
