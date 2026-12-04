# Data Dictionary

## Source tables

### `flights.csv` — one row per flight leg

| Field | Type | Meaning | Validation |
|---|---|---|---|
| `travelCode` | integer | Round-trip identifier | Exactly two reversed-route legs per trip |
| `userCode` | integer | Traveler identifier | Must exist in `users.code`; one user per trip |
| `from`, `to` | string | Leg origin and destination city | Return leg must reverse outbound route |
| `flightType` | category | `economic`, `premium`, or `firstClass` | Fixed documented domain; constant within trip |
| `price` | float | Synthetic leg fare in USD | Numeric and greater than zero |
| `time` | float | Flight duration in hours | Numeric and greater than zero |
| `distance` | float | Leg distance in kilometers | Numeric and greater than zero |
| `agency` | category | Booking agency | Fixed documented domain; constant within trip |
| `date` | date | Leg departure date, `MM/DD/YYYY` | Valid date; return must follow outbound |

### `hotels.csv` — zero or one hotel stay per round trip

| Field | Type | Meaning | Validation |
|---|---|---|---|
| `travelCode` | integer | Linked round-trip identifier | Unique; must exist in flights |
| `userCode` | integer | Linked traveler | Must match both users and linked trip |
| `name` | string | Synthetic hotel name | Required; retained only in stay output |
| `place` | string | Hotel destination | Required |
| `days` | integer | Stay length | Positive and equal to trip duration |
| `price` | float | Synthetic nightly rate in USD | Numeric and greater than zero |
| `total` | float | Synthetic stay spend in USD | Must equal `days * price` within $0.01 |
| `date` | date | Stay start date, `MM/DD/YYYY` | Must equal outbound date |

### `users.csv` — one row per synthetic traveler

| Field | Type | Meaning | Validation |
|---|---|---|---|
| `code` | integer | Traveler primary key | Unique and required |
| `company` | string | Synthetic employer | Required |
| `name` | string | Synthetic traveler name | Required at source; excluded from derivatives |
| `gender` | category | `male`, `female`, or `none` | Fixed documented domain |
| `age` | integer | Synthetic traveler age | 18 through 100 |

## Primary derived table: `trip_summary.csv`

The analytical grain is one row per `travel_code` round trip.

| Field | Type | Meaning |
|---|---|---|
| `travel_code`, `user_code` | integer | Trip and synthetic traveler keys |
| `origin`, `destination`, `route` | string | Outbound route |
| `outbound_date`, `return_date` | date | Trip boundary dates |
| `trip_days` | integer | Calendar days between outbound and return |
| `flight_type`, `agency` | category | Trip cabin and booking agency |
| `flight_spend_usd` | float | Sum of two leg fares |
| `round_trip_distance_km` | float | Sum of two leg distances |
| `round_trip_flight_hours` | float | Sum of two leg durations |
| `hotel_name`, `hotel_place` | nullable string | Linked stay details, when present |
| `hotel_days` | nullable integer | Linked stay duration |
| `hotel_nightly_usd` | nullable float | Linked nightly rate |
| `hotel_spend_usd` | float | Linked hotel total; zero when no stay exists |
| `has_hotel` | boolean | Whether the trip has a hotel record |
| `total_trip_spend_usd` | float | Flight plus hotel spend |
| `company`, `gender`, `age` | category / integer | Synthetic user attributes; no name is copied |
| `outbound_year`, `outbound_month` | integer / string | Calendar features for aggregation |

## Decision boundaries

- Currency is interpreted as USD from the dataset's published schema and existing package documentation.
- Historical agency gaps compare medians within the same directional route and cabin class; they are benchmarks, not forecast savings.
- Hotel attachment means that a matching row exists, not that the traveler necessarily booked outside the dataset when absent.
- Because the dataset is synthetic and lacks trip purpose, traveler role, availability, negotiated terms, cancellation, and approval fields, recommendations are limited to which policy or supplier review should happen next.
