# Executive Summary

## Business question

Where should a corporate travel program focus its first policy and supplier reviews to reduce simulated travel spend without confusing activity volume with guaranteed savings?

## Decision context

The dataset contains **135,944 round trips** from **2019-09-26 through 2023-07-24**, representing **$282.0 million** in synthetic flight and hotel spend. Every trip reconciles to two reversed flight legs and one valid user. All hotel rows reconcile to the linked trip's traveler, start date, and duration.

## Key insights and recommendations

1. **Cabin mix:** first-class represents **42.8% of legs** but **52.8% of flight spend**.
   - **Recommendation:** review first-class eligibility and approval rules before applying broad fare cuts. In operational data, report exceptions by trip purpose and traveler role.
   - **Decision limit:** the source has no trip purpose, role, approval, or service-requirement fields, so it cannot identify unjustified trips.

2. **Agency benchmark:** after controlling for directional route and cabin class, **FlyingDrops** has the largest historical gap to the lowest agency median: **$42.74 per matched leg**, or **$1.66 million** across its historical synthetic legs.
   - **Recommendation:** start a supplier review with FlyingDrops first-class quotes, then validate comparable schedule, availability, terms, and service before changing allocation.
   - **Decision limit:** this is a historical median benchmark, not a savings forecast. FlyingDrops only serves first-class rows in this dataset.

3. **Hotel concentration:** **Recife (PE) and Salvador (BH)** account for approximately **31.7% of hotel spend**.
   - **Recommendation:** prioritize those two destinations for a preferred-hotel or negotiated-rate review, using stay volume and nightly rate as the entry evidence.
   - **Decision limit:** room type, occupancy, quality, availability, cancellations, and negotiated rates are not present.

4. **Data grain:** all **135,944** travel codes reconcile to exactly two valid flight legs; **40,552** trips have a hotel record, a **29.8%** attachment rate.
   - **Recommendation:** use the trip table for spend decisions and the leg table only for route, cabin, and agency benchmarking.
   - **Decision limit:** absence of a hotel row means only that no hotel record is present in this package.

## Next decision

For this portfolio case, evaluate a bounded first-class approval scenario and a supplier-negotiation scenario against the validated baseline. Before estimating real savings, obtain operational fields for trip purpose, traveler role, negotiated rates, availability, cancellations, policy approval, and service levels.

## Overall limitation

The remaining constraint is inherent rather than a pipeline defect: the package is synthetic. The project is suitable for demonstrating reproducible analysis, data controls, and decision framing, but its monetary figures must not be presented as a forecast for a real organization.
