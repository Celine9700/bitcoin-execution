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
WHERE t - previous <> 5000;

-- name: decision without both possible fills
SELECT s.day, s.t, COUNT(f.wait) AS fills
FROM signal s LEFT JOIN fill f ON f.day = s.day AND f.market = s.market AND f.t = s.t
WHERE s.market = 'SPOT' AND s.delay = 0
  AND s.t < (SELECT MAX(t) FROM fill x WHERE x.day = s.day)
GROUP BY 1, 2 HAVING fills <> 2;

-- name: impossible book marked valid
SELECT day, market, t, delay FROM signal
WHERE valid = 1 AND (bid >= ask OR bid_qty <= 0 OR ask_qty <= 0 OR bid_depth < bid_qty OR ask_depth < ask_qty OR mid2 <> bid + ask);

-- name: larger order got a better price than half of it
SELECT f.day, f.t, f.wait FROM fill f
WHERE f.valid = 1 AND (f.buy_filled < f.half_buy_filled OR f.sell_filled < f.half_sell_filled
   OR f.half_buy_notional * 1.0 / f.half_buy_filled > f.buy_notional * 1.0 / f.buy_filled + 1e-9
   OR f.half_sell_notional * 1.0 / f.half_sell_filled < f.sell_notional * 1.0 / f.sell_filled - 1e-9);
