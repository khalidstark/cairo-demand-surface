# Business model: a dynamic population ("who is where, when") product for Greater Cairo

Honest framing first: the demand surface is an **enabling layer** that the other hackathon modules (micromobility feeder hubs,
microbus coverage, EV charging, heat exposure) consume. It is not a stand-alone venture today. The question below is whether it
could become one, and who would pay.

## What is actually being sold
| Product | Content | Maturity |
|---|---|---|
| Unit layer + `pop_api` | ~7,300 functional spatial units (census-compatible: every unit lies inside one shiakha or qism), population, jobs, 90% intervals | built, validated on TfC hexagons (see METHOD.md) |
| Hourly demand layer | trip-end intensity and presence by hour for each unit, with intervals | built; shape calibrated on 22k real TfC trips, absolute hourly counts **not** independently validated |
| Refresh pipeline | everything is open-data + one command (`scripts/01..05`), so it can be re-run when OSM/buildings update | built |

## Who would pay (and why)
| Buyer | Job-to-be-done | What they use today | Willingness to pay (honest) |
|---|---|---|---|
| Micromobility / ride-hail / microbus operators | place hubs and size fleets by time of day; defend a permit application with numbers | WorldPop rasters, own ride logs (rarely shared), intuition | Medium. Value is real for site selection and rebalancing, but they hold better data after launch. A one-off licence or per-city subscription; low ticket (low thousands of USD per year per operator in Cairo). |
| EV-charging network developers (utilities, fuel retailers, CPOs) | locate chargers where people are parked/present at charging-relevant hours (night residential, daytime workplace) | traffic counts, land use, rule of thumb | Medium-high for the day/night ratio and workplace presence; ties directly to utilisation forecasts, which investors ask for. |
| Governorates / NUCA / ministry of transport | transit-desert and coverage analysis, school/clinic planning, emergency planning with day-time population | CAPMAS census (2017/2006 tables, shiakha level) and donor studies (CREATS) | High need, low budget per transaction; realistic route is donor or World Bank / EBRD projects rather than direct sales. |
| Retail / FMCG / telco site selection | footfall proxy and catchment populations by daypart | in-house, consultants, cell-tower data (not shareable) | Medium; competitors with mobile-phone data are more accurate but expensive and privacy-heavy. Our edge is cheapness and transparency. |
| Insurance / utilities / disaster agencies | exposure by hour (heat events, outages) | static census | Niche, but the heat module shows the use case. |

## Pricing logic (assumption-labelled)
* Open-data core is free (the pipeline is reproducible; competing is cheap), so revenue must come from **service**: calibration to a client's own
  data (ride logs, charger sessions, till data), custom unit definitions, and keeping the layer fresh.
* Indicative: city-wide licence 3k-10k USD/yr (operators, retail), 20k-60k USD project fees (governorate / donor studies). These are
  **assumptions**, not market evidence; no price discovery was done.
* Cost to serve is tiny (compute is minutes on a laptop; the cost is analyst time), so margins are limited by sales effort, not by infrastructure.

## Viability, honestly
* **For**: Greater Cairo (~20M people) has almost no open sub-district population or daypart data; CAPMAS is released rarely and at shiakha level;
  operators about to launch (micromobility, EV charging, new metro feeder services) need numbers now.
* **Against**: (1) WorldPop is free and, at hexagon level, hard to beat (see METHOD.md: the model improves on it, but modestly); buyers may not pay
  for a modest gain. (2) The hourly layer is inferred from a survey and POI features, with no mobile-phone validation: sophisticated buyers will
  ask for a pilot against their own data. (3) CC BY-NC licence on the TfC OD/jobs data used for calibration **prohibits commercial use** of the
  calibrated product: a commercial version needs a licence from Transport for Cairo or a re-calibration on other data (e.g. CREATS HIS or client data).
  (4) OSM POI coverage in Egypt is incomplete (about 700 education and 900 health POIs in the metro area), which biases POI-driven features toward better-mapped districts.
* **Most credible path**: bundle with a concrete client (an EV-charging or micromobility launch), use their sessions/trip logs to recalibrate the hourly curves (this converts "inferred" to "validated"),
  then productise the refreshed layer as a subscription. Until then it is best positioned as shared infrastructure for the competition modules
  and as a methods contribution.

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| Non-commercial data licence (TfC) | keep the commercial variant on OSM + GBA + WorldPop (CC BY / ODbL) and re-fit supervision on a licensed target |
| Over-claiming accuracy at unit level | only hexagon-level accuracy is measured; intervals state this; units flagged `model_extrapolated` outside the supervised area |
| Data staleness (population 2018, WorldPop 2020, census 2006 shiakha) | refresh script; growth in new cities is the main error source, shown in METHOD.md |
