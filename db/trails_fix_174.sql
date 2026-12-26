-- Ettina Bhuja (#174): time and grade from the Karnataka forest department's booking portal, checked 26 Dec 2026:
-- 4 km there and back, about 4 hours, moderate, last climb about 70 degrees. The formula gave Easy, 38 min.
-- Matched on name and place as well as id. Safe to run again. Length and height stay as mapped.
-- Afterwards: select refresh_site_lists(); and clear the nginx api and tile caches on the live server.
update trails set est_hours = 4, difficulty = 'Moderate'
where id = 137 and name = 'Ettina Bhuja' and st_dwithin(geom, st_setsrid(st_point(75.5656, 12.9804), 4326), 0.02);
select id, name, difficulty, est_hours from trails where id = 137;
