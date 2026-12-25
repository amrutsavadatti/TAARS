# Parcel Tracker

## The problem

A made-up courier's customers phoned to ask where their parcels were.

## What I built

A service that reads scanner events and shows each parcel's position on one page.

## Architecture

Events go into a queue. A worker updates PostgreSQL. A FastAPI app serves the page.

## Results

Calls about missing parcels fell by about a third in the pilot.
