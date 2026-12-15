# Places and buyers for the medical layer

Background to [USE_CASES.md](USE_CASES.md), which holds the use cases of the concept itself. This file only lists
where a person-down alert could be sold, with market numbers, rivals and rules.

12 December 2026. Draft for the owner's review. It changes nothing in `SCOPE.md` or `BUILD_PLAN.md`.

## The short version

1. **We can sell nothing yet.** The layer today is the measuring kit: labels, a review page and scorers.
   There is no person finder, tracker, event engine or alert. Every use case below depends on the plan.
2. **One engine covers most of the list.** "A person is down, is not getting up, and someone nearby must
   accept the alert" is the core of 50 of the 92 use cases here. Build that once and sell it in many places.
3. **Best first markets: care homes, and workplaces with people alone or in quiet areas.** Both have
   staff who can respond, few innocent reasons for lying on the floor, and an owner who carries the risk.
4. **Gyms are the best place to learn, but a weak first customer.** Members lie down all day, which is
   the hardest false-alarm test, and an average Indian gym earns only about ₹35 lakh a year.
5. **Homes are the hardest camera sale.** Falls happen in bathrooms and bedrooms, where radar sellers
   already advertise "no cameras, ever". Enter homes through care operators, or add a radar sensor.
6. **Our planned benchmark is too small to prove the false-alarm promise.** Details are in section 6.

Three decisions for the owner are in section 8.

## 1. What exists today

| Part | State on 12 December 2026 |
|---|---|
| Event labels | 13 events (2 confirmed by the owner, 11 drafts) and 10 normal samples, from 13 files |
| People labels | 32 boxes and 40 body points on 8 frames, all drafts |
| Scorers | Events, boxes, body points, identity changes, and identity after a person is hidden. Checked with scripted answers only |
| Tests | 40 medical-layer tests and the boundary test pass |
| Person finder, body points, tracker, place, events, alerts, console | Not started (phases 2 to 10) |
| Benchmark target | 30+ real incidents, 100+ real falls, 20+ hours of normal footage. Far from met |
| Real-fall training videos (OOPS) | 0 of 818 downloaded; the source link is dead |

**A risk for selling.** CrowdHuman, OOPS-Fall and MOT17 are for non-commercial use, and some other sets
have no clear licence (`DATA.md`). The owner accepted that for the prototype. A model trained on them may not be
sellable, so the first paying customer needs a model trained on data we have the right to use.

## 2. What the engine can become

Each use case names the abilities it needs. The evidence behind the limits is in `SCOPE.md` section 4 and
the local research report.

| Code | Ability | Plan | Confidence |
|---|---|---|---|
| **D** | Person down and not getting up | Phases 2 to 7 | Good, and the only one with evidence of better outcomes |
| **A** | Alert, acceptance, escalation to the next person | Phase 9 | Good. Ordinary software, carefully done |
| **Z** | Zones: where lying, sitting or being is normal | Phase 5 | Good once a person confirms the zones |
| **T** | Time: too long in a place, did not come back, nobody came | Small addition to 7 | Good. Simple and underrated |
| **G** | Several people: helpers arriving, a ring of people, a fight | Phases 4 and 7 | Medium. Hidden people are the hard part |
| **B** | Body measures over weeks: walking speed, getting up from a chair | Phase 6 and later | Medium. Small studies only |
| **R** | Replay: what happened before, during and after | Phase 8 | Good |
| **S** | Sound: a call for help, an answer to "are you okay?" | Later | Medium. Poor in loud noise (F7) |
| **C** | Crowd density in people per square metre | Later | Medium, only from calibrated cameras |
| **X** | A separate sensor or a separately validated medical module | Not planned | Must be proven on its own |

**What no use case may claim:** cardiac arrest, stroke, heatstroke, overdose, low sugar, unconsciousness, or
why someone fell. The camera sees a person down. People find out why.

## 3. How to read the list

- **First**: the first product, or the same engine in a nearby place.
- **Next**: needs one more ability, or a harder place. Worth planning for.
- **Later**: plausible, but needs new data, a new sensor, or a partner.
- **No**: considered and rejected, with the reason.

These verdicts are my judgement, based on the evidence in section 9.

## 4. The use cases

### 4.1 Care homes, senior living and dementia care

The strongest evidence anywhere. In six US memory-care homes, live video detection cut time on the floor by
29.6 minutes and time until help by 28.3 minutes [1]. The lead author advised the company. India has few organised
units (about 22,000 [2]), but demand is growing fast and the same product sells abroad.

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 1 | Fall in a corridor, lounge or dining room | Alerts the attendant on duty with place and replay | D A Z | Operator | First |
| 2 | Fall in a resident's room, with consent | Same. Skeleton replay only | D A Z R | Operator, family | First |
| 3 | Night rounds | Watches when few staff are awake; reports "nobody down" per area | D A T | Operator | First |
| 4 | Serious fall or lowered themselves? | Staff see how the person went down before deciding on hospital | R | Operator | First |
| 5 | Nobody accepted the alert | Moves to the next person and records the delay | A T | Operator | First |
| 6 | Resident up at night and has not come back | Prompts a check after the resident's usual time | T Z | Operator | Next |
| 7 | Person with dementia heading for an exit | Alerts staff at the door. About 60% of people with dementia wander [3] | Z T | Operator | Next |
| 8 | Unsafe transfer: standing up alone when help is needed | Early alert for residents on that care plan | Z B | Operator | Next |
| 9 | Slow decline in walking or standing up | Shows a trend to the care team. Never a diagnosis | B | Operator, family | Later |
| 10 | Why falls happen here | Falls by place, hour, lighting and furniture, to fix the building | D R Z | Operator | Next |
| 11 | Proof of care for families and regulators | Response times, with the evidence behind them | A R | Operator | Next |

### 4.2 Homes

5.7% of Indians over 60 live alone (9.0% of women), and about 12 to 13% of people over 60 reported a fall [4].
Long waits on the floor are common: in a UK study of people over 90, 30% of those who fell lay there for an hour or more [5].

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 12 | Parent living alone falls in the living room or kitchen | Calls the family in order until someone accepts | D A | Children, often abroad | Next |
| 13 | "Went into the bathroom and has not come out" | Camera outside the door, or radar inside. Never a camera inside | T A (X) | Family | Next |
| 14 | No sign of movement this morning | A gentle check compared with the person's own routine | T | Family | Next |
| 15 | After discharge: first 30 days at home | Extra watching when the risk is highest, then removed | D A T | Hospital, insurer | Next |
| 16 | Home-care visit: the caregiver is the one who falls | Covers everyone in view, not only the patient | D A | Home-care company | Next |
| 17 | Neighbours and building guard as first responders | The alert reaches the gate before a child in another city | A | Housing society | Next |
| 18 | Domestic worker alone in the house | Same engine; needs that person's own consent | D A | Household | Later |
| 19 | Person with a disability who may not be able to call | Help sign, or down and not moving; personal contact list | D A S | Family, NGO | Later |
| 20 | Night convulsions in bed, for a person with epilepsy | Separate validated module. Evidence that supervision prevents deaths is weak [6] | X | Family, clinic | Later |
| 21 | Baby's breathing or sleep safety | Not possible to promise from a room camera. False comfort could kill | - | - | No |

### 4.3 Hospitals and clinics

A Mumbai hospital recorded 97 falls in 31,732 patient-days, about 3.1 per 1,000 [7]. Indian studies point to nights
and washrooms. Hospitals pay, but buying is slow, and here the software is likely to count as a medical device (section 7).

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 22 | Fall in a corridor, lobby or stairwell | Alerts the nearest staff with the exact spot | D A Z | Hospital | First |
| 23 | Collapse in an outpatient or emergency waiting room | A person sliding off a chair is seen even in a crowd | D A G | Hospital | Next |
| 24 | Fall beside the bed | Ward camera, consented. Nurse visits are the main false alarm | D A Z | Hospital | Next |
| 25 | Getting out of bed unsafely at night | Alert before the fall. A crowded market already (Ocuvera, Dozee's sheet) | Z T | Hospital | Later |
| 26 | Patient has not returned from the washroom | Timer at the door, no camera inside | T A | Hospital | Next |
| 27 | Attendant or visitor collapses | Nobody is monitoring them today | D A | Hospital | First |
| 28 | Parking, ambulance bay, grounds, back stairs | Places with cameras and no staff | D A | Hospital | First |
| 29 | Staff member attacked, then down | Fight raises attention; a person down raises the alert | G D A | Hospital | Next |
| 30 | Virtual sitter support | One nurse watches many rooms; the system orders what to look at | D Z T | Hospital | Later |
| 31 | Turning a patient on time | Logs position changes. Compliance was about 61% before prompts in one nursing-home study [8] | B T | Hospital | Later |
| 32 | Getting patients moving after surgery | Counts time out of bed. A Stanford ICU study reached 87% sensitivity [9] | B | Hospital | Later |
| 33 | Dialysis, day-care and infusion rooms | Person slumps or goes down after treatment | D Z A | Clinic chain | Next |
| 34 | Code response times | When help, trolley and team arrived, from video time | G T R | Hospital quality team | Next |
| 35 | Pulse or breathing rate from a ward camera | Separate, regulated product | X | Hospital | No, for now |

### 4.4 Workplaces

Employers have cameras, budgets and a legal duty. India's 2026 central rules require a safety committee at 500 or more
workers, and the Code requires safety officers in large factories and building sites [10]. Western rivals are well funded (Protex AI
raised $36 million [11]), but they mostly sell unsafe-behaviour detection, with "man down" as one feature.

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 36 | Worker alone on a night shift | Down and not moving: calls the control room | D A | Employer | First |
| 37 | Warehouse aisles and loading bays | Finds a person hidden between racks | D A Z | Employer | First |
| 38 | Plant rooms, pump houses, substations, server rooms | Rarely visited places, so a long wait is likely | D T A | Employer | First |
| 39 | Security guard at a post or on patrol | The person watching the cameras is watched too | D T A | Security agency | First |
| 40 | Office after hours | Cleaners and late workers | D A | Employer | First |
| 41 | Cold rooms and freezers | Went in, has not come out | T A | Food, pharma | First |
| 42 | Fall from height on a building site | Person down at the base of a structure; moving sites are hard | D A Z | Contractor | Next |
| 43 | Tanks, pits and sewers: the entrance | Counts in and out, alerts when overdue, **warns against entering to rescue**. Government counts 498 sewer deaths from 2019 to June 2026 [12] | T Z A | Municipality, plant | Next |
| 44 | Gas leak: several people down | More than one down raises a different alert: do not enter | D G A | Chemical plant | Next |
| 45 | Hot-day watch | Forecast shortens waits and prompts checks. 359 heat deaths reported March to July 2026 [13] | D T A | Employer | Next |
| 46 | Person down near moving machines or forklifts | Alerts the operator. Stopping a machine needs certified safety equipment | D Z A | Factory | Later |
| 47 | Workers' housing and canteens | Shared areas only | D A | Contractor | Next |
| 48 | Commercial kitchens | Slips on wet floors; heavy occlusion and steam | D A | Hotel, canteen | Next |
| 49 | Oil, gas, mining and ships | Strong need, but needs explosion-safe cameras and partners | D A X | Operator | Later |
| 50 | Emergency drills, timed | Measures how fast people respond. Rules call for mock drills | A T R | Employer | Next |
| 51 | Measuring productivity or breaks | Would destroy workers' trust in the safety product | - | - | No |

### 4.5 Gyms, sport and recreation

India has about 46,500 commercial gyms, earning about ₹16,200 crore in total [14]. That is roughly ₹35 lakh each (my division).

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 52 | Collapse on the gym floor | Tells a person down from one doing floor exercise | D Z A | Gym chain | First (learning site) |
| 53 | 24-hour or unstaffed gym | Nobody on duty, so the value is highest | D A | Gym chain | First |
| 54 | Fall from a treadmill | Person down behind a machine | D Z | Gym chain | Next |
| 55 | Trapped under a bar | Little body movement, bar on chest. Needs its own data | Z X | Gym chain | Later |
| 56 | Badminton, football and basketball courts | Player goes down and does not get up; play often carries on | D G A | Academy, club | Next |
| 57 | Where is the defibrillator, and who is fetching it? | Alert names the nearest one and asks one person to go | A G | Venue | First (part of the alert) |
| 58 | Marathons and races | Finish line and fixed points. Many people sit or lie down normally | D G A | Event organiser | Later |
| 59 | Pool deck and changing-room entrance | Person down on the deck | D A | Club, hotel | Next |
| 60 | Drowning | A different problem with its own vendors. Published studies rarely report false alarms [15] | X | Pool operator | No, for now |
| 61 | Trekking camps and adventure parks | Fixed cameras at stations only | D A | Operator | Later |

### 4.6 Schools, colleges and hostels

CBSE has required cameras with sound in classrooms, corridors and playgrounds since July 2025, but not in toilets [16].
News reports from 2026 describe several students who collapsed at school, some on camera [17].

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 62 | Student collapses in class, corridor or playground | Alerts nurse and office at once. Play is the false alarm | D A Z | School | Next |
| 63 | Student alone on the stairs or in a lab | Person down where no teacher is present | D A | School | Next |
| 64 | Hostel corridors and common rooms | Never inside bedrooms or bathrooms | D A | College | Next |
| 65 | College campus at night | Person down on a path, routed to campus security | D A | University | Next |
| 66 | Fight, then a student is hurt | Alert on the injured student, not on who started it | G D A | School | Next |
| 67 | Special-needs school: convulsions or falls | With parents' consent and a care plan | D X | School | Later |
| 68 | Attention, mood or behaviour scoring | Not medical, intrusive, and tracking children is restricted by law | - | - | No |

### 4.7 Streets, transport and public buildings

India already has the cameras. Highways are getting automatic incident detection about every kilometre on some
routes [18]. The missing piece is a person down who is not in a vehicle crash.

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 69 | Railway or metro platform | Person down among passers-by; tells station staff where. One station's help desk saw 1,076 emergencies in 2017 [19] | D G A | Operator | Next |
| 70 | Station at night | Person down or sleeping? Asks staff to check and never assumes | D T A | Operator | Next |
| 71 | Airport terminal | Large halls, trained staff, defibrillators on site | D A | Airport | Next |
| 72 | Mall, cinema, hotel lobby | Escalators and stairs; alert goes to site security | D A Z | Property owner | Next |
| 73 | Lift and basement parking | Closed or empty spaces. A lift is too small for body points | D T A | Property owner | Next |
| 74 | City control room | One more alert type on cameras the city already owns | D G A | City | Later |
| 75 | Pedestrian hit and left on the road | Person down on a road; traffic police and ambulance told by an operator | D Z A | City, highway | Later |
| 76 | Highway rest stops and toll plazas | Person down outside a vehicle | D A | Highway operator | Later |
| 77 | Bus or train carriage | Moving camera, heavy crowding | D G | Transport operator | Later |
| 78 | Driver taken ill at the wheel | Real cases in India [20], but it belongs to in-vehicle camera makers | X | Fleet | No, partner |
| 79 | Banks, cash machines and post offices | Small rooms, cameras already there, few people | D A | Bank | Next |

### 4.8 Crowds, pilgrimages and large events

One foundation counted 297 deaths in the 2026 Char Dham season, 288 of them health-related, up from 159 the year before [21]. At
least 17 people died in a Kolkata crush in October 2026 [22].

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 80 | Pilgrim down on a route or at a rest point | Alerts the nearest medical post with the camera location | D A G | State, temple trust | Next |
| 81 | Temple queue or festival hall | Person down inside a queue, usually hidden | D G | Trust, organiser | Later |
| 82 | Crowd getting too dense | Density on a measured area, shown to an operator. It did not prevent the 2025 Kumbh crush | C | Police, organiser | Later |
| 83 | Where medical posts should go | Map of past incidents and response times | R T | Organiser | Next |
| 84 | Promise to predict a stampede | Nobody has published proof that this works | - | - | No |

### 4.9 Custody, shelters and other high-duty places

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 85 | Police lock-up | Person down or not moving; sends an officer and keeps a record nobody at the station can edit. Courts already require the cameras [23] | D T A R | State | Later |
| 86 | Night shelters and de-addiction centres | Person not rousing: staff check in person | D T A | NGO, state | Later |
| 87 | Psychiatric ward bedrooms | A UK bedroom-camera system drew an ombudsman finding on consent [24] | - | - | No |
| 88 | Public toilets | Door timers and radar work. Cameras never | T X | City | No camera; partner |

### 4.10 During and after any emergency

These make every place above more useful, and few rivals do them well.

| # | Use case | What it does | Needs | Who pays | Verdict |
|---|---|---|---|---|---|
| 89 | Is anyone actually helping? | Sees helpers arrive, or that nobody has. In a Danish camera study, many bystanders passed by [25] | G T | Every customer | Next |
| 90 | A ready script for the 112 or 108 call | Place, landmark, when it began, how many people, callback number. A person makes the call | A R | Every customer | First |
| 91 | CPR coaching from the camera | Rate can be measured; depth was inaccurate in a 2024 study [26]. Only with a validated module | X | Venue, ambulance service | Later |
| 92 | Evidence report for claims, audits and learning | Times, replay and who accepted. Facts only, no blame | R | Every customer, insurer | Next |

## 5. Where to start

Scores are my judgement, 1 (poor) to 5 (good). "Quiet" means few innocent reasons to be on the floor.

| Place | Need | Someone to respond | Cameras there | Quiet | Can pay | Easy rules | Total /30 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Workplaces: lone and quiet areas | 4 | 4 | 5 | 5 | 5 | 4 | **27** |
| Care homes and senior living | 5 | 5 | 3 | 4 | 4 | 3 | **24** |
| Hospital public areas | 4 | 5 | 5 | 3 | 4 | 2 | **23** |
| Stations, airports, malls | 3 | 4 | 5 | 3 | 4 | 3 | **22** |
| Gyms and courts | 3 | 3 | 5 | 1 | 2 | 4 | **18** |
| Schools and colleges | 3 | 4 | 5 | 2 | 2 | 2 | **18** |
| Private homes | 5 | 2 | 1 | 3 | 2 | 3 | **16** |

Order I recommend:

1. **Prove it** in a gym and one ordinary workplace. The gym gives the hardest false alarms; the workplace gives a clean case.
2. **Sell first** to workplaces (numbers 36 to 41) and care homes (1 to 5). Workplaces score highest on ease;
   care homes have the strongest proof that this helps people.
3. **Then** hospital public areas (22, 27, 28), which need no bedside monitoring.
4. **Then** stations, malls and colleges, once tracking holds up in crowds.
5. **Homes** through care operators and housing societies, with a radar option for bathrooms.

**What makes us different.** Detecting a fall is becoming common. Our edge would be the part after it: who accepted,
whether anyone came, what happened, with evidence, in the site's own languages, and with the internet down.

**Price signals.** I found no Indian price list for this exact product.

| Comparison | Price |
|---|---|
| Hosted "man down" camera software (one software firm's estimate) [27] | $25 to $60 per camera a month |
| Kami home fall camera, US [27] | $99.99 plus $45 a month |
| Emoha elder-care plans, India [28] | ₹2,999 to ₹19,999 a month |

At an assumed ₹1,000 per camera a month, 8 cameras cost ₹96,000 a year. That is about 2.8% of an average gym's revenue,
which is a hard sale. Test prices with five real buyers before fixing any.

## 6. What this changes in the build

**The benchmark cannot yet prove the promise.** `SCOPE.md` targets at most 1 false alert per site per day. To show that
with 95% confidence, we need this much footage with **zero** false alarms, and more if any occur:

| Site | Footage needed |
|---|---:|
| 4 cameras | about 290 camera-hours |
| 10 cameras | about 720 camera-hours |
| 50 cameras | about 3,600 camera-hours |

Twenty clean hours would only show "fewer than about 3.6 a day per camera". Any site can collect enough in about three
days of silent running. So quiet trial running at a real site should come well before phase 12, as soon as phase 7 works.

Small additions that unlock the most use cases:

| Addition | Unlocks | Where it fits |
|---|---|---|
| "Too long" and "has not come back" timers per zone | 6, 13, 14, 26, 38, 41, 43 | Phase 7 |
| "Help has arrived" and "nobody has come" | 34, 57, 89 | Phase 7, after tracking |
| "More than one person down" as its own alert | 44, 80 | Phase 8 |
| Defibrillator and first-aid locations on the site map | 57, 90 | Phase 5 setup |
| Silent mode: record what would have been sent, send nothing | Every pilot | Phase 8 |

**Clips to collect next**, because the first markets need them and the benchmark has none: warehouse aisles, plant rooms,
night-shift corridors, care-home lounges, and people lying between racks or furniture.

## 7. Rules that shape the choice

This is my reading, not legal advice. Get a lawyer's opinion before the first paid site.

- **Medical device or safety product?** India's July 2026 guidance says real-time patient monitoring may make software a
  medical device, and that software measuring body values for monitoring or alerting on a disease or condition is not "wellness" [29].
  Hospital wards therefore likely need approval. A workplace "person down" alert has a better case for being a safety
  product, as long as we make no medical claims.
- **Privacy law.** The main duties start in May 2027. Section 7 allows processing without consent to respond to a medical
  emergency, and for some employment purposes [30]. I read the emergency rule as covering the response, not
  clearly the constant watching before it. Plan for notice and consent.
- **Children.** Tracking children is banned by default, with exemptions for schools and creches for safety [31].
- **Cameras sold in India** must pass security testing. Whether our box is covered is unclear [32].
- **Europe** treats emergency dispatch and patient triage software as high-risk, with duties now expected from December 2027 [33].

## 8. Decisions for the owner

1. **First paying market.** I recommend workplaces and care homes, keeping the gym as the test site. `SCOPE.md` section 10 currently says
   a home, a gym, and an office or classroom.
2. **Homes.** I recommend selling through care operators and allowing one radar sensor for bathrooms. `SCOPE.md` leaves medical devices and wearables for later, and does not mention radar.
3. **Silent trial early.** I recommend one friendly site running silently right after phase 7, with written consent.

## 9. Sources and how far to trust them

**Read directly:** 10, 29, 30 and parts of 27. **Everything else comes from search summaries**; open the original before
using a number in a pitch. Internal facts come from this repository.

1. SafelyYou study, 2021: [JMIR](https://www.jmir.org/2021/6/e17551/). Small, not randomised, company-linked.
2. Indian senior-living units: [GRI Institute](https://news.griinstitute.org/en/real-estate/india-senior-living-real-estate-market-size-capital-flows-demographic-opportunity). Market sizes differ widely between reports.
3. Wandering in dementia: [night monitoring study](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8872318/) and related reviews. India has about 8.8 million people with dementia: [LASI-DAD](https://pmc.ncbi.nlm.nih.gov/articles/PMC10338640/).
4. Ageing survey, 2017-18: [living alone](https://www.iipsindia.ac.in/sites/default/files/other_files/LASI_W1_Elderly_India.pdf), [falls](https://pmc.ncbi.nlm.nih.gov/articles/PMC9746100/table/Tab3).
5. Long waits on the floor: [BMJ 2008](https://pmc.ncbi.nlm.nih.gov/articles/PMC2590903). 20 of 66 people.
6. Night supervision in epilepsy: [Cochrane review](https://cochranelibrary.com/cdsr/doi/10.1002/14651858.CD011792.pub2). Very low certainty.
7. Hospital falls in Mumbai: [IJCMPH](https://www.ijcmph.com/index.php/ijcmph/article/view/16101).
8. Turning compliance: [McKnight's](https://www.mcknights.com/?p=86451). Used sensors, not cameras.
9. ICU movement: [npj Digital Medicine 2019](https://www.nature.com/articles/s41746-019-0087-z). One ICU, depth sensors.
10. Safety committees and officers: [PRS on the 2026 central rules](https://prsindia.org/billtrack/the-occupational-safety-health-and-working-conditions-central-rules-2026). States set their own rules too. Mock drills: [SCC Online](https://www.scconline.com/blog/post/2026/05/13/osh-central-rules-2026-key-highlights-and-compliance-guide/).
11. [Protex AI funding](https://www.ishn.com/articles/114596-protex-ai-secures-36m-series-b-to-power-industrial-workplaces-with-ai). A direct "man down" rival: [viAct](https://www.viact.ai/video-analytics-solution/unconscious-worker-detection).
12. Sewer deaths: [Business Standard](https://www.business-standard.com/india-news/sanitation-workers-sewer-septic-tank-deaths-since-2019-126080500881_1.html). Campaign groups count far more.
13. Heat deaths: [HeatWatch](https://www.preventionweb.net/news/struck-heat-stocktake-indias-2026-summer). 86 confirmed, 273 suspected.
14. Gyms: [GrabOn, quoting Deloitte](https://www.grabon.in/indulge/tech/fitness-industry-statistics/), [revenue](https://www.bonafideresearch.com/product/2609000906/india-fitness-and-recreational-sports-centers-market). 2024 figures.
15. Drowning detection: [JMIR review preprint](https://preprints.jmir.org/preprint/100939).
16. School cameras: [Careers360](https://news.careers360.com/cbse-mandates-cctv-in-all-affiliated-schools-directs-installation-at-key-points-15-day-footage-backup).
17. School collapses: [Delhi](https://gulfnews.com/world/asia/india/9-year-old-class-3-girl-collapses-and-dies-in-delhi-school-cctv-captures-incident-1.500736161), [Nagaur](https://www.etvbharat.com/en/state/9-year-old-girl-collapses-dies-of-suspected-cardiac-arrest-at-school-in-nagaur-enn26022602261). Causes were not confirmed.
18. Highway cameras: [Business Today](https://www.businesstoday.in/industry/infra/story/dwarka-expressway-to-bengaluru-mysuru-how-ai-is-changing-highway-management-561137-2026-10-13), [Outlook Business](https://www.outlookbusiness.com/news/nhai-upgrades-advanced-traffic-management-system-for-enhanced-road-safety-digital-enforcement).
19. Katpadi station: [The Better India](https://www.thebetterindia.com/145979/indian-railways-medical-facilities-news/).
20. Driver illness: [Free Press Journal](https://www.freepressjournal.in/india/bus-driver-dies-of-heart-attack-in-moving-vehicle-near-rajasthans-pali-cctv-captures-his-final-moments).
21. Char Dham: [Down To Earth](https://www.downtoearth.org.in/governance/char-dham-yatra-pilgrim-numbers-rise-29-health-related-deaths-surge-81). Counts differ by source.
22. Kolkata crush: [Al Jazeera](https://www.aljazeera.com/news/2026/10/17/at-least-17-killed-in-stampede-at-religious-gathering-in-india). Later reports say 19.
23. Police station cameras: [LiveLaw](https://www.livelaw.in/amp/top-stories/supreme-court-suo-motu-mere-installation-of-cctvs-in-police-stations-not-enough-they-should-also-work-properly-rajasthan-521100). Many do not work.
24. Psychiatric wards: [ombudsman report](https://www.doctors.net.uk/news/do-remote-monitoring-systems-compromise-patients-rights), [Lampard Inquiry paper](https://lampardinquiry.org.uk/wp-content/uploads/2026/07/FINAL-Oxevision-Comparator-Trust-Evidence-Paper-10-July-2026-2.pdf).
25. Bystanders on camera: [Danish study](https://researchprofiles.ku.dk/da/publications/challenges-in-out-of-hospital-cardiac-arrest-a-study-combining-cl/). 21 cases. Indian bystander CPR is rare: 1.3% to 9.8% in [small studies](https://pmc.ncbi.nlm.nih.gov/articles/PMC10568059/).
26. CPR by camera: [Resuscitation Plus 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11570746/). Nine manikin videos.
27. Prices: [Fora Soft on fall cameras](https://www.forasoft.com/blog/article/ai-fall-detection-camera) (read), and its [industrial video article](https://www.forasoft.com/blog/article/industrial-video-surveillance-ai) (summary). A vendor's blog.
28. Emoha prices: search summary only, original page not confirmed. Radar rivals: [NoBlink](https://noblink.ai) (read), [Kubo Care](https://yourstory.com/2026/10/tech30-kubo-care-mmwave-radar-senior-fall-detection-bengaluru). Indian hospital camera rival: [Mikshi](https://mikshi.mantratec.com/Blog/ai-video-analytics-hospitals-india-patient-safety-dpdp-compliance) (read), whose own menu lists fall detection as "coming soon".
29. [CDSCO software guidance](https://www.cdsco.gov.in/opencms/export/sites/CDSCO_WEB/Pdf-documents/Guidance-document-on-Medical-Device-Software-under-MDR-2017.pdf), document pages 12 and 13.
30. [DPDP Act 2023](https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf), sections 7(f), 7(i) and 9(3). Dates: [Taxmann](https://www.taxmann.com/post/blog/analysis-indias-dpdp-act-and-rules/).
31. [DPDP Fourth Schedule](https://www.dpdpa.com/schedule/schedule4.html).
32. [STQC camera testing](https://stqc.gov.in/sites/default/files/2024-12/Process%20for%20CCTV%20testing%20under%20CRO.pdf).
33. [EU AI Act, Annex III](https://artificialintelligenceact.eu/annex/3/), [new dates](https://www.orrick.com/ja-JP/Insights/2026/07/EU-AI-Act-Update-Digital-Omnibus-Finalizes-8-Compliance-Changes).
