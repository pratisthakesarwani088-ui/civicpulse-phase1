# CivicPulse: Findings Report

Vidarbha Urja Vitaran Limited (VUVL), November 2025 to October 2026

## Our answer

**Yes, if the six areas outside Nagpur city are rural.** In these areas, about 1 in 3 No Supply complaints (35.5%) was not fixed within 24 hours. 24 hours is the limit for rural areas. The six areas are Umred, Katol, Hingna, Butibori, Saoner and Kamptee. Umred and Katol are the worst. In the city, only 11.4% took more than 24 hours. The gap between the two is not growing. The data does not say which areas are rural, so please confirm this.

## What we found

**1. Areas outside the city are slower.** All six are slower than all eight city areas. Umred is the slowest. Half of its complaints were not fixed in 24 hours. The middle (median) time to fix a complaint is 16.0 hours outside the city and 3.6 hours in the city.

![Bar chart: complaints not fixed within 24 hours, by area](charts/1_late_24_hours.png)

**2. The gap is not growing.** The gap was 22.2 points in the first six months and 21.8 points in the last six months. We left out storm days here, because one storm can bring hundreds of complaints. With storm days, the gap is 20.9 and then 23.0. This rise comes only from July.

![Line chart: complaints not fixed within 24 hours, by month](charts/2_monthly_gap.png)

**3. Four storm days were very bad.** On these days, almost nothing was fixed within 24 hours.

| Date | Area | Complaints | Fixed within 24 hours |
|:--|:--|--:|--:|
| 2 July 2026 | Butibori | 341 | 0.6% |
| 9 July 2026 | Umred | 334 | 4.8% |
| 13 July 2026 | Umred | 223 | 3.1% |
| 21 September 2026 | Katol | 278 | 0.7% |

**4. The city also misses its own limit.** The city limit is 4 hours, not 24. Half of the city complaints (51.1%) were not fixed in 4 hours.

![Bar chart: city complaints not fixed within 4 hours](charts/3_city_4_hours.png)

## How sure we are

- **Sure:** Areas outside the city are slower. We see this in every month, with or without storm days.
- **Not fully sure:** The exact numbers. The office often closes complaints late, so the real repair may be earlier. Also, 1,713 complaints were never closed, and we counted them as late. Without them, the numbers are 30.4% outside the city and 2.6% in the city.
- **Not known:** Which areas are rural, and which complaints came during a planned power cut.

## What to do

1. **Start with Umred and Katol.** Find out why repairs take so long there.
2. **Check the four bad storm days.** Find out what went wrong and make a plan before the next rainy season.
3. **Share two lists and record one time.** We need the list of rural and city areas, and the list of planned power cuts. Please also record the time when the lineman finishes the repair.

## About the numbers

| Rows | Count |
|:--|--:|
| Rows we received | 36,518 |
| Kept aside (missing details, repeated, wrong time or test rows) | 3,493 |
| Billing and new connection (not part of this work) | 4,401 |
| Complaints left | 28,624 |
| No Supply complaints (used in this report) | 20,705 |

- We divide by all complaints received, also the ones still open. VUVL's monthly report does the same.
- A storm day means 30 or more No Supply complaints in one area on one day. A normal day has about 3.
- In the August file, all times look 5.5 hours early. The time taken is still right, because both times are early by the same amount.
- To get these numbers again, run `python build_data.py` and then `python report/make_report.py`.
