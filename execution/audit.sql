-- Each query lists rows that break a rule. An empty result is a pass.
-- Tables: signal(day, market, ...engine columns), fill(day, market, ...engine columns).

-- name: duplicate signal
SELECT day, market, t, delay FROM signal GROUP BY 1, 2, 3, 4 HAVING COUNT(*) > 1;

-- name: duplicate fill
SELECT day, market, t, wait FROM fill GROUP BY 1, 2, 3, 4 HAVING COUNT(*) > 1;

-- name: signal uses data from after its cutoff
SELECT day, market, t, delay, source_ts FROM signal WHERE source_ts > t - delay;

-- name: fill uses a book from after its arrival
SELECT day, market, t, wait, source_ts FROM fill WHERE source_ts > t + wait;

-- name: older feed delay shows newer data
SELECT * FROM (
    SELECT day, market, t, delay, source_ts,
           LAG(source_ts) OVER (PARTITION BY day, market, t ORDER BY delay) AS fresher
    FROM signal)
WHERE source_ts > fresher;

-- name: hole in the decision grid
SELECT * FROM (
    SELECT day, market, delay, t, LAG(t) OVER (PARTITION BY day, market, delay ORDER BY t) AS previous
    FROM signal)
