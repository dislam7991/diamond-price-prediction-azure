-- Keep the first occurrence of each complete observation, as pandas does.
select min(source_row) as source_row,
       carat, cut, color, clarity, depth, "table", price, x, y, z
from {{ ref('stg_diamonds') }}
where x > 0 and y > 0 and z > 0
group by all
