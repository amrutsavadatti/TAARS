# Atlas

## The problem

A local bakery planned its van deliveries by hand each morning, which took about an hour.

## What I built

Atlas takes the day's orders and returns a route for each van. It is written in Python, stores orders in PostgreSQL, and has a small React screen for the drivers.

The planner starts from a nearest-neighbour route and improves it by swapping stops (2-opt). Each stop has a delivery window, and a route that misses one is rejected.

## Results

Planning went from about an hour to under a minute. Average distance driven fell by 18 percent over the first two months.

The first version recalculated every distance on each request and took 800 ms. Caching distances between known addresses brought it to 120 ms.

## What I would change

I would use a proper solver instead of 2-opt once there are more than five vans. The distance cache also never expires, so a road closure is missed until it is cleared by hand.

Demo: https://example.com/rowan/atlas-demo
