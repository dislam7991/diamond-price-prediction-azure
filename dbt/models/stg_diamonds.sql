-- Capture source order before any filtering. The seeded split depends on it.
select row_number() over () as source_row, *
from read_csv_auto('../data/raw/diamonds.csv', header = true, parallel = false)
