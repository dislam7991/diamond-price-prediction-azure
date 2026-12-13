select * from {{ ref('training_diamonds') }}
where coalesce(least(x,y,z,price,carat), 0) <= 0
   or x is null or y is null or z is null or price is null or carat is null
