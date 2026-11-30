# Pitch section: the demand surface

**One line**: Greater Cairo has no open map of where people live *by hour*. We built one: 7,276 census-compatible functional units, anchored to CAPMAS 2018 and 22,220 real TfC trips, shared by every module of the project.

* **Why units, not a grid**: they follow shiakha borders, major roads, rail, canals and school/clinic catchments (VTG-Pop recipe), so a hub's catchment, a bus corridor and an isochrone all cut along real barriers, and every unit can be reconciled to an official count.
* **What is new for the other modules**: production and attraction zones for the gravity model (`prod`, `attr` by hour), jobs by unit, a day/night ratio for EV-charging siting (residential night vs workplace day), and 90% intervals so a recommendation can say how sure it is.
* **Honest numbers**: against TfC/CAPMAS hexagons with spatial block cross-validation the unit model has WAPE 41.6% and R2 0.74, versus 45.3% and 0.70 for aggregated WorldPop; intervals cover 88.8% (90% nominal) on held-out blocks. The ML gain over simple baselines is modest and we say so; the hourly layer's *shape* is calibrated on real trips (interview hours; 00-05 is an assumed floor), its *level* rests on a 2001 trip rate (1.00 motorised trips/person/day, JICA CREATS) and is not validated against counts. 12.0% of people (2.25 M of 18.79 M) sit in units outside the TfC hexagons and are model extrapolation.
* **Who pays**: EV-charging developers and micromobility/microbus operators first, governorates through donor projects; a commercial version needs a licence for the CC BY-NC data (see BUSINESS_MODEL.md).
* **Viewer**: `web/index.html` (Cairo Pulse): time slider with play, residents, trip ends, people present, day/night role, units vs WorldPop, uncertainty, 3D relief.
