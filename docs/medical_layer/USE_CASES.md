# Use cases of the concept

12 December 2026. Draft for the owner's review. Based on the vision in the session handoff, the vision boards and the
environment levels in `BUILD_PLAN.md` phase 5. Places, buyers and rules are in [USE_CASE_PLACES.md](USE_CASE_PLACES.md).

## The concept, as I understand it

The camera picture is only the input. From it the system builds a **live model of the whole scene**, in layers:

1. **Place**: floor, walls, equipment, road, what is fixed and what moved.
2. **People**: each one found, followed and measured, as one continuous identity.
3. **Activity**: what each person is doing, to whom, with what.
4. **Incidents**: what is going wrong, one record per person.

Because it is a model and not a video, you can do things video does not allow:

| Power | Meaning |
|---|---|
| **Isolate** | Hide the crowd, or the room, or everyone except one person |
| **Locate** | Say exactly where, in terms of the place: "beside rack 3, left of the treadmill" |
| **Relate** | Link people, objects and events: who is helping whom, what was touched, what moved |
| **Rewind** | Go back before the event for any person or object |
| **Rebuild** | See the event from an angle no camera had, with hidden parts marked as estimated |
| **Tell** | Send each responder the words and the picture that person needs |

A fall alarm answers "did someone fall?" This answers **"what is happening here, to whom, why, and what does each
helper need to know right now?"**

**Test for this list:** if an ordinary fall alarm could do it, it is not here.

## Six scenes that show the whole idea

### 1. The gym collapse, with everyone crowding round
Someone goes down beside a weight rack. In ten seconds six people surround them and the camera sees only backs.
- **Isolate:** the bystanders fade. The last clear position and posture of the hidden person stays, marked with its age.
- **Locate:** "Floor 1, beside rack 3. Clear way in from the east door."
- **Relate:** one person is kneeling with them, five are standing.
- **Rewind:** they were bent forward for four seconds before going down.
- **Tell:** staff get the place and picture. The ambulance caller gets a script. The family gets different words.

### 2. The crowd surge, with three people down
Operators see a moving mass. One switch leaves only the people who are down and those beside them. Person A: down
1 min 12 s, someone kneeling. Person B: down 58 s, **nobody with them**. Help is sent to B first by an
operator who can now see that. Each person keeps their own incident.

### 3. The hospital corridor nobody was watching
A patient is found on the floor and says they "just slipped". Staff hide the passers-by and rewind. The patient reached for a
trolley and the trolley rolled. It had been left there 20 minutes earlier. Doctors learn how the person landed.
The hospital learns why it happened.

### 4. The factory floor: did the machine hit them, or did they collapse first?
From the only camera, a rack hides the key moment. The scene is rebuilt from body points and the known position of
the machine, and viewed from the side. What was measured is solid, what was estimated is faded, and what nobody saw stays
**unknown**. The investigator sees the order of events and the limits of the evidence.

### 5. The street fight
Several people move fast and then scatter. The model keeps each one separate. It shows who went down, how they landed, and
who is hurt while everyone looks at the fight. The injured person gets the medical incident. Responders get height,
build and clothing, never a guessed name.

### 6. The handover at the ambulance door
Today the crew hears a hurried story from a stranger. Here they receive one page: went down at 18:41:25, backwards, head
reached the floor, moved an arm at 18:42:10, chest compressions began at 18:43, with the replay beside it.

## All the use cases

**Place level** is the environment level from the build plan: 1 categories, 2 individual objects, 3 parts, 4 physical
relationships. "-" means it does not depend on the place. **Ready after** is the earliest build phase that could support a
first version. "Later" means beyond the thirteen phases.

### A. See through the chaos (isolate)

| # | Use case | What the layers make possible | Place level | Ready after |
|---|---|---|:-:|---|
| 1 | Person hidden by the people helping | Last seen position and posture are kept, with their age | 1 | 10 |
| 2 | Several people down at once | Only they remain on screen, ordered by time down and whether anyone is with them | 1 | 10 |
| 3 | The second casualty nobody noticed | While all attention is on one person, another is found behind them | 1 | 10 |
| 4 | Evacuation | Everyone moving out fades. Whoever is **not moving** stands out | 1 | 10 |
| 5 | A helper becomes a casualty | The helper's own record changes from helping to down, in the same scene | 1 | 10 |
| 6 | Injured person inside a fight | Separates those fighting, those leaving and the one left lying | 1 | 10 |
| 7 | Road crash with people around vehicles | Hides vehicles and onlookers to count people on the road | 1 | 10 |
| 8 | Person or object? | A coat, mannequin, poster or reflection belongs to the place layer, so no false incident opens | 1 | 5 |

### B. Tell each person exactly what they need

| # | Use case | What the layers make possible | Place level | Ready after |
|---|---|---|:-:|---|
| 9 | "Where exactly?" | Location in landmarks a stranger can follow, with a marked picture | 1 | 9 |
| 10 | One incident, different messages | Guard: where to run. Nurse: how they fell. Family: what is known. Operator: everything | 1 | 9 |
| 11 | Emergency call with the scene ready | Place, number of people, what was seen and when. A person makes the call | 1 | 9 |
| 12 | Way in for the responder | Shows which door and aisle are clear now, and where the crowd blocks | 1 | 10 |
| 13 | Update while they are on the way | "Now sitting up" or "second person down", without a phone call | - | 9 |
| 14 | Private places | Staff see a body shape and the room, never the person's image. Used only with consent | 1 | 10 |
| 15 | No shared language | A picture of body, place and arrow works for any responder | 1 | 9 |

### C. Coordinate the people helping

| # | Use case | What the layers make possible | Place level | Ready after |
|---|---|---|:-:|---|
| 16 | Is anyone really helping? | Tells kneeling and touching from standing and watching | - | 7 |
| 17 | What has not been done yet | Nobody is at the door for the ambulance; nobody has fetched the defibrillator | 2 | Later |
| 18 | Danger to the helpers | Two people down in the same spot: warns others not to walk in | 1 | 7 |
| 19 | Make space | Shows who is blocking the stretcher route | 1 | 10 |
| 20 | Where is the equipment now? | Follows the wheelchair, trolley or defibrillator, not its place on an old map | 2 | Later |
| 21 | Handover page for the ambulance or ward | A timed, sourced story of what happened before they arrived | 1 | 8 |

### D. Find out what happened and why (rewind and rebuild)

| # | Use case | What the layers make possible | Place level | Ready after |
|---|---|---|:-:|---|
| 22 | Fall nobody saw | How they went down and which body part landed first, where visible | 1 | 8 |
| 23 | Collapsed first, or hit first? | Order of events between a person and an object | 4 | Later |
| 24 | The moment hidden from the camera | Rebuilt from a new angle, with measured, estimated and unknown kept apart | 1 | Later |
| 25 | Two cameras, half the story each | One timeline and one scene from both | 1 | 8 |
| 26 | Life of a hazard | When the spill or trolley appeared, who passed it, when it was cleared | 2 | Later |
| 27 | Fall from height | Where they stood, the path down and where they landed | 3 | Later |
| 28 | Where the crush began | Plays the crowd backwards from the first person down | 1 | Later |
| 29 | Pedestrian and vehicle | Paths of both before contact, with the size of the error stated | 2 | Later |
| 30 | Witnesses disagree | Compares each account with what was measured. People decide blame | 1 | 8 |
| 31 | Was the staff response reasonable? | What staff could see from where they stood, and when they acted | 1 | Later |
| 32 | Restraint or custody incident | Body position, time held down and who was present | 1 | 8 |
| 33 | Sports head injury | All contacts before the player went down, for the team doctor to review | - | Later |

### E. Follow one person through time

| # | Use case | What the layers make possible | Place level | Ready after |
|---|---|---|:-:|---|
| 34 | The minutes before | Slowing, holding a wall, sitting down. Shown as facts, not a diagnosis | 1 | 8 |
| 35 | Card for an unknown patient | Height, build, clothing, where they came in and who was with them | 1 | 10 |
| 36 | Walked away after being hurt | Finds where an injured person went on the site's cameras | 1 | 10 |
| 37 | This fall against the last one | Same person, same place, same movement? Enrolled people only | 1 | 8 |
| 38 | Who else was exposed? | After a gas leak, lists the tracks that passed through the same area | 1 | 8 |
| 39 | Change over months | How an enrolled person walks and stands up now and earlier, in the same corridor | 1 | Later |

### F. Let the place learn

| # | Use case | What the layers make possible | Place level | Ready after |
|---|---|---|:-:|---|
| 40 | Near-miss map | Where people stumble and recover, before anyone is hurt | 1 | 8 |
| 41 | What changed before the incidents began? | Connects a moved bed, a new rack or poor light to a rise in falls | 2 | Later |
| 42 | What the cameras cannot see | A map of blind spots, made from the place model | 1 | 5 |
| 43 | Blocked exit or aisle | Compares the place now with how it should be | 1 | 5 |
| 44 | Try a new layout before building it | Moves furniture in the model and replays real walking paths | 2 | Later |
| 45 | Compare sites | Same incident, two branches: why did one take 40 seconds and the other 6 minutes? | 1 | 8 |

### G. Learn and train from the record

| # | Use case | What the layers make possible | Place level | Ready after |
|---|---|---|:-:|---|
| 46 | Ask the record a question | "Show every time a person waited over two minutes", each answer linked to evidence | 1 | 8 |
| 47 | Stand inside a past incident | Staff train on a real event from any position, with no faces | 1 | Later |
| 48 | Drill review | Each team member followed: who moved first, who waited | 1 | 10 |
| 49 | Emergency-room team review | The team and patient around one bed. Earlier research read the stage of care correctly 91% of the time in one hospital [1] | 2 | Later |
| 50 | One real incident becomes many training examples | Change the angle, crowd and light. Kept apart from real test results | 1 | Later |
| 51 | A record of real collapses | We found no public dataset of them. Body-only records, shared with consent, would be ours | 1 | 8 |
| 52 | Disaster triage support | Casualties found and ordered for a human medic, from many cameras or drones. DARPA ran a three-year contest on this problem, ending in November 2026 [2] | 1 | Later |

## What outside research says about the idea

- **Video already changed what people believe about falls.** 227 real falls in two Canadian care homes were filmed. 41%
  came from a badly shifted body weight, 21% from a trip and 11% from a collapse. Earlier knowledge relied on
  people's memory [3]. Those videos were studied **by hand**. Our layers could do much of that work for every incident.
- **The parts exist separately.** Some tools already filter and search people in recorded video [4]. One US service shares building
  cameras and floor plans with emergency centres [5]. Forensic teams rebuild scenes in 3D, usually from careful scans [6].
- **The closest product is Teton** (updated 14 December 2026). In care homes and hospitals it models room, objects, people and
  actions, and shows an anonymised 3D fall clip from new angles ([Teton](https://www.teton.ai/blog/3d-spatial-intelligence)).
- **I did not find a product that does this for crowds and public places**, isolates chosen people, or reports who is
  helping. That is a search result, not proof.
- **Nobody handed us proof for the hardest part.** I found no study that measured body accuracy from ordinary low-quality
  security video. Our own tests must supply it.

## What this means for the build

1. **Level 1 goes further than it looks.** 43 of the 52 use cases need only Level 1 or no place model at all. Putting it first is right.
2. **Level 2 should be small, not skipped.** I recommend identities for only a few objects at first: things that help
   (defibrillator, wheelchair, trolley) and things that get moved into the way. Numbers 17, 20, 26, 29, 41, 44 and 49 depend on it.
3. **Level 4 is the deepest answer to "why".** "Did the rack hit them?" needs contact evidence. Until then the report must say
   "beside the rack", never "hit by the rack".
4. **Phase 4 must keep hidden people alive.** A person who vanishes behind helpers is the core case, not an edge case. The
   489 returns after occlusion already scored on public footage are the right place to start.
5. **Store layers, not only clips.** The trolley story needs the 20 minutes before the incident. A 30-second video buffer
   cannot give that. A history of positions and place maps, with no images, can.

## Where the concept must stay honest

- Hiding a person does not reveal what was behind them. That area is old, estimated or unknown, and is labelled so.
- One ordinary camera gives approximate distances and speeds. Every number needs an error range.
- In a packed crowd, body points fail. Scene 2 works in a loose crowd first; a dense crush needs a separate method.
- The system shows order and contact. It does not decide medical cause, blame or intent.
- A rebuilt scene can look more certain than it is. The real video stays beside it.
- Zooming in cannot add detail the camera never captured.

## Which to prove first

**Scene 1, the gym collapse.** It uses every layer in one room and needs only Level 1. We already have one real clip and
a draft place map for two of its frames. Everything in the six scenes is a target. None of it runs today.

It works when, on clips the system has never seen:
- the person down stays one person while helpers cover them;
- the place named in the alert is correct;
- helpers are told apart from onlookers;
- the report separates seen, estimated and unknown;
- a stranger given only the alert can walk to the right spot.

Then scene 3, the hospital corridor, which adds history and "why" and needs Level 2 for the trolley. Then scene 2, the loose crowd with several people down.

## Questions for the owner

1. Is scene 1 the right first proof of the concept?
2. May a site keep the **layers** (positions and place maps, no images) for a set time, such as 24 hours, so a hazard can
   be traced back? Today's decision covers only the short video buffer.
3. Shall we add Level 2 for a short list of objects, as recommended above?

## Sources

1. Stage of care in a trauma room, depth camera, 33 test cases: [Zhang and others, 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8560574).
2. [DARPA Triage Challenge finals](https://www.darpa.mil/news/2026/triage-finals-winners). The page gives no accuracy figures.
3. [Robinovitch and others, The Lancet](https://pmc.ncbi.nlm.nih.gov/articles/PMC3540102). Shared areas only.
4. [BriefCam](https://www.milestonesys.com/products/software/briefcam/), vendor page, read as a search summary.
5. [RapidSOS building safety](https://rapidsos.com/enterprise/commercial-building-safety/), vendor page, read as a search summary.
6. [3D scene accuracy study, 2026](https://www.frontiersin.org/journals/computer-science/articles/10.3389/fcomp.2026.1755361/full), read as a search summary. It used good cameras, not security video.
