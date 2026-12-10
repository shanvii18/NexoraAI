"""
Relational analytics layer.

MongoDB stays the system of record for enriched products (nested documents
fit the product schema). This package copies them into flat SQL tables
(PostgreSQL in CI and production; SQLite works for local runs) so that
reporting questions are plain SQL: see ``sql/analytics.sql``.
"""
