-- Well-known treks that had no pin or line in the map files (see extra_places.csv). Loaded after load.py.
create temp table xp (name text, description text, kind text, country text, collection text, region text, lon float, lat float);
\copy xp from 'extra_places.csv' csv header
delete from places where region = 'Well-known treks';
insert into places (name, description, kind, country, collection, region, geom) select name, description, kind, country, collection, region, st_setsrid(st_makepoint(lon, lat), 4326) from xp;
