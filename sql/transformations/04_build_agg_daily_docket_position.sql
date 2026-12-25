-- =============================================================================
-- Purpose: Populate daily EOD position snapshot table `agg_daily_docket_position`
--          supporting daily opened, closed, backlog, beyond-standard, and
--          backlog age band analysis (BRD R9, R11, R14).
-- Grain:   1 row per (date_key, subdivision_key, effective_area_class, nature_canonical).
-- Upstream Dependencies:
--   - dim_calendar
--   - fct_dockets_enriched
--   - _wh_build_params (as_of_cutoff_ts)
-- Assumptions & Provisional Rules:
--   - Calendar snapshot evaluates up to explicit `as_of_cutoff_ts`. On the
--     cutoff day itself, EOD is capped at `as_of_cutoff_ts`.
--   - Age bands (0-1d, 1-3d, 3-7d, >7d) remain marked provisional per PR #5
--     Section 6 pending final client sign-off.
--   - Dockets excluded via confirmed planned shutdown (`is_planned_shutdown = TRUE`)
--     are kept out of open-beyond-standard breach counts (R20).
--   - Dockets with unknown allowed_hours are counted separately in
--     `open_unknown_std_eod_count` rather than marked beyond standard.
-- =============================================================================

DELETE FROM agg_daily_docket_position;

WITH params AS (
    SELECT as_of_cutoff_ts FROM _wh_build_params LIMIT 1
),
active_slices AS (
    SELECT DISTINCT
        subdivision_key,
        effective_area_class,
        nature_canonical
    FROM fct_dockets_enriched
),
active_days AS (
    SELECT
        cal.date_key,
        LEAST(
            CAST(cal.date_key AS TIMESTAMP) + INTERVAL '23 hours 59 minutes 59.999999 seconds',
            p.as_of_cutoff_ts
        ) AS eod_ts,
        p.as_of_cutoff_ts
    FROM dim_calendar AS cal
    CROSS JOIN params AS p
    WHERE cal.date_key <= CAST(p.as_of_cutoff_ts AS DATE)
      AND EXISTS (
          SELECT 1
          FROM fct_dockets_enriched AS f
          WHERE f.logged_date_key <= cal.date_key
      )
),
daily_flows AS (
    SELECT
        logged_date_key AS date_key,
        subdivision_key,
        effective_area_class,
        nature_canonical,
        COUNT(*) AS opened_count
    FROM fct_dockets_enriched
    GROUP BY logged_date_key, subdivision_key, effective_area_class, nature_canonical
),
daily_closures AS (
    SELECT
        closed_date_key AS date_key,
        subdivision_key,
        effective_area_class,
        nature_canonical,
        COUNT(*) AS closed_count
    FROM fct_dockets_enriched
    WHERE closed_date_key IS NOT NULL
    GROUP BY closed_date_key, subdivision_key, effective_area_class, nature_canonical
),
daily_backlog AS (
    SELECT
        ad.date_key,
        f.subdivision_key,
        f.effective_area_class,
        f.nature_canonical,
        COUNT(*) AS still_open_eod_count,
        SUM(
            CASE
                WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE
                 AND f.allowed_hours IS NOT NULL
                 AND (EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) > f.allowed_hours
                    THEN 1
                ELSE 0
            END
        ) AS open_beyond_std_eod_count,
        SUM(
            CASE
                WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE
                 AND f.allowed_hours IS NULL
                    THEN 1
                ELSE 0
            END
        ) AS open_unknown_std_eod_count,
        SUM(CASE WHEN (EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) <= 24.0 THEN 1 ELSE 0 END) AS age_0_to_1d_count,
        SUM(CASE WHEN (EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) > 24.0 AND (EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) <= 72.0 THEN 1 ELSE 0 END) AS age_1_to_3d_count,
        SUM(CASE WHEN (EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) > 72.0 AND (EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) <= 168.0 THEN 1 ELSE 0 END) AS age_3_to_7d_count,
        SUM(CASE WHEN (EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) > 168.0 THEN 1 ELSE 0 END) AS age_over_7d_count,
        AVG(EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) AS avg_open_age_hours,
        MAX(EPOCH(ad.eod_ts - f.logged_at_ts) / 3600.0) AS max_open_age_hours
    FROM active_days AS ad
    JOIN fct_dockets_enriched AS f
      ON f.logged_at_ts <= ad.eod_ts
     AND (f.closed_at_ts IS NULL OR f.closed_at_ts > ad.eod_ts)
    GROUP BY ad.date_key, f.subdivision_key, f.effective_area_class, f.nature_canonical
)
INSERT INTO agg_daily_docket_position
SELECT
    ad.date_key,
    s.subdivision_key,
    s.effective_area_class,
    s.nature_canonical,
    COALESCE(df.opened_count, 0) AS opened_count,
    COALESCE(dc.closed_count, 0) AS closed_count,
    COALESCE(db.still_open_eod_count, 0) AS still_open_eod_count,
    COALESCE(db.open_beyond_std_eod_count, 0) AS open_beyond_std_eod_count,
    COALESCE(db.open_unknown_std_eod_count, 0) AS open_unknown_std_eod_count,
    COALESCE(db.age_0_to_1d_count, 0) AS age_0_to_1d_count,
    COALESCE(db.age_1_to_3d_count, 0) AS age_1_to_3d_count,
    COALESCE(db.age_3_to_7d_count, 0) AS age_3_to_7d_count,
    COALESCE(db.age_over_7d_count, 0) AS age_over_7d_count,
    db.avg_open_age_hours,
    db.max_open_age_hours,
    ad.as_of_cutoff_ts
FROM active_days AS ad
CROSS JOIN active_slices AS s
LEFT JOIN daily_flows AS df
  ON df.date_key = ad.date_key
 AND df.subdivision_key = s.subdivision_key
 AND df.effective_area_class = s.effective_area_class
 AND df.nature_canonical = s.nature_canonical
LEFT JOIN daily_closures AS dc
  ON dc.date_key = ad.date_key
 AND dc.subdivision_key = s.subdivision_key
 AND dc.effective_area_class = s.effective_area_class
 AND dc.nature_canonical = s.nature_canonical
LEFT JOIN daily_backlog AS db
  ON db.date_key = ad.date_key
 AND db.subdivision_key = s.subdivision_key
 AND db.effective_area_class = s.effective_area_class
 AND db.nature_canonical = s.nature_canonical
WHERE COALESCE(df.opened_count, 0) > 0
   OR COALESCE(dc.closed_count, 0) > 0
   OR COALESCE(db.still_open_eod_count, 0) > 0
ORDER BY ad.date_key, s.subdivision_key, s.effective_area_class, s.nature_canonical;
