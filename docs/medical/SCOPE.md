<!-- Status, 15 December 2026. This file is the specification, kept as agreed on 4 December 2026.
     It includes capabilities that need more hardware or clinical review. What runs today is
     in the repository README and in docs/medical/PLAN.md. Section numbers (§) in PLAN.md,
     SCENARIOS.md and AGENTS.md refer to this file. -->

# GestureLair V4 — Medical Intelligence Master Scope
Product requirements & research specification
4 December 2026
Mission: Build a privacy-first human-observation system that measures physical and behavioral signals in real time, identifies deviations from expected patterns, recognizes situations that may require assistance, and coordinates appropriate responses.

This document defines the complete capability scope, not an implementation sequence. It includes what GestureLair should be capable of observing, analyzing, simulating and responding to, including capabilities that will require additional hardware or clinical validation.
Executive product definition
GestureLair's medical layer should answer six questions continuously:
1. Who is present? How many people are visible, which person does each measurement belong to, and who has agreed to be monitored?
2. What is happening? What movements, positions, interactions and changes are actually observable?
3. Is it unusual? Does the observation differ from the person's baseline, task, environment or recent behavior?
4. Could someone need help? Does the sequence of events resemble a recognizable safety concern, and what evidence is missing?
5. What should happen next? Should Ruby record an observation, ask a question, request assistance, or initiate an authorized emergency workflow?
6. Did the response work? Was the person reached, was an alert delivered, did someone acknowledge it, and is the situation resolved?
Observe

People, body landmarks, movement, audio and optional sensors
Measure + Establish Context

Motion characteristics, baselines, environmental conditions, task awareness
Analyze Events and Combinations

Simultaneity, temporal sequence, change, evidence quality and uncertainty
Ruby / Analysis

Explanation, conversation, trends, reports
Safety Controller

Rule-controlled check-ins, SOS, verified notifications
The five principles that govern this scope
1. Movement observations are not medical diagnoses. A lowered head is a pose. A sudden collapse is an event. Neither independently establishes the cause.

2. More active signs do not automatically mean greater medical severity. Two correlated signals can describe one ordinary movement. A single confirmed request for emergency assistance can matter more than ten ambiguous movement features.

3. Multiple people must never be merged into a single medical event. Each monitored person needs independent tracking, evidence, baselines and response states.

4. Measurement failure is not a negative medical result. A person disappearing from the camera cannot be classified as unconscious, safe or unsafe based solely on disappearance.

5. The safety engine must be independently testable. Ruby can communicate observations, but a conversational model must not invent a medical diagnosis or independently authorize emergency dispatch.
Research foundation: what is established, and what isn't
Research supports using video to quantify certain movements, but not treating ordinary cameras as universally reliable medical monitors.
- A 2024 study in npj Digital Medicine assessed MediaPipe-based tremor measurements in two cohorts totaling 66 patients with essential tremor. It reported good agreement with clinical assessments and reference measurement systems under its study conditions. 
  Nature
- A 2026 systematic review of real-time vision-based fall detection found that much of the literature relied on controlled simulations rather than real-world falls among older adults. 
  PubMed Central (PMC)
- A 2026 real-world feasibility study of camera-based fall detection in people with parkinsonian syndromes reported 39 detections among 74 analyzable falls, approximately 52.7% event sensitivity. A specialized system still missed many falls. 
  PubMed Central (PMC)
- A 2026 review of vision-based seizure monitoring found that research remains dominated by proof-of-concept and pilot evaluations, rather than deployment-ready systems. 
  PubMed Central (PMC)
Therefore, V4 should be designed as a serious measurement-and-safety research platform, but it must not advertise that it can keep someone safe from every medical emergency.
Part I — Complete human signal scope
1. The signal taxonomy
Every measurement should belong to one or more of these categories.
Signal family    What it measures    Example
Position    Where a landmark is relative to the body or camera    Wrist relative to shoulder
Orientation    Direction and angular alignment    Head yaw, pitch, roll
Motion    Speed, acceleration, displacement    Hand movement velocity
Rhythm    Repeated cycles and timing variation    Finger-tapping cadence
Stability    Small movements during an intended hold    Hand steadiness
Symmetry    Differences between corresponding sides    Left/right arm movement
Coordination    Timing and coupling between body regions    Two-arm movement synchrony
Posture    Body configuration over time    Forward trunk flexion
Behavioral state    Observable action sequence    Sitting, standing, reaching
Responsiveness    Response to an explicit, accessible check-in    Spoken or button response
Physiology    Vital measurements when suitable sensors support them    Wearable heart rate
Context and quality    Conditions affecting interpretation    Occlusion, camera movement
The important engineering distinction is between raw observations, derived signals and interpretations.

A pose model detecting a wrist at image coordinate (x, y) is a raw observation. Calculating wrist velocity is a derived measurement. Calling that velocity abnormal is an interpretation dependent on context.
2. Comprehensive body-region inventory
The following is the measurement universe for V4, including future research capabilities.
Region    Signals to capture    Derived information
Fingers    Finger joints, fingertip positions, extension, flexion, finger separation, tapping    Dexterity proxies, rhythm, range, movement irregularity
Hands    Palm position, orientation, bilateral tracking, finger configuration    Hand stability, tremor characteristics, coordination
Wrists    Relative position, wrist-to-elbow alignment, oscillation    Motion smoothness, approximate wrist movement
Forearms and elbows    Elbow angle, extension, flexion, trajectory    Arm mobility and movement symmetry
Shoulders    Elevation, rotation proxies, bilateral alignment    Shoulder asymmetry, upper-body movement
Head    Yaw, pitch, roll, translation, repeated motion    Head stability, head movement trajectories
Neck    Head-to-shoulder relative geometry    Approximate neck posture and movement
Face    Eyebrows, cheeks, mouth, jaw, facial landmarks    Facial movement symmetry, expression geometry
Eyes    Iris positions, eyelid opening, blink events    Blink frequency, closure duration, approximate gaze
Torso    Shoulder-to-hip alignment, trunk angle, visible motion    Leaning, postural change, stability
Hips and pelvis    Relative position, hip alignment    Torso orientation, supported full-body motion
Legs and knees    Knee angle, leg extension, bilateral motion    Gait-related features and mobility
Ankles and feet    Foot placement, ankle movement when visible    Stepping, stance and balance proxies
Full body    Body center, transitions, apparent height, movement trajectories    Sitting, standing, falling-like events
Breathing-related movement    Visible chest or abdominal motion    Experimental respiratory-rate estimation
Voice and sound    Speech activity, response latency, coughing, vocal distress    Conversational responsiveness and audio event observations
The last three rows require particular caution.

A laptop camera cannot always see the whole body, and clothing, perspective, lighting and motion introduce errors. Breathing estimation from ordinary RGB cameras is a research topic, not a dependable substitute for clinical respiratory monitoring. A 2025 review and benchmark describes both motion-based methods and their measurement limitations. DOI


Audio also requires separate microphone permission, and sound-event recognition needs validation. A classifier hearing a cough, cry or gasping-like sound is not a diagnosis.
3. What additional sensors could contribute
The architecture should permit other modalities without assuming that they are already present.
Sensor    Additional information    Why it matters
RGB camera    Visible movement, face, pose    Core GestureLair capability
Depth / stereo camera    More reliable 3D spatial structure    Falls, distance, movement trajectories
Accelerometer / IMU    Linear acceleration, angular velocity    Tremor and fall-event reference measurements
Smartwatch    Heart-rate readings, movement, supported alerts    Corroborating physiological information
Pulse oximeter    Measured oxygen saturation    Information RGB pose tracking cannot provide reliably
ECG-enabled device    Electrical cardiac measurements    Separate cardiovascular monitoring capability
Microphone    Speech, responses, some audible events    Accessibility and check-in interaction
Bed or chair sensor    Presence, weight/pressure changes    Monitoring when a camera view is incomplete
Room environmental sensors    Lighting, ambient temperature, device movement    Measurement context
Remote photoplethysmography can experimentally estimate pulse-related signals using video, but ambient illumination, skin properties and movement remain substantial confounders. Camera-only estimates should not be equated with clinical ECG, blood-pressure or oxygen-saturation readings. ScienceDirect+1


A crucial point: the number of sensors should increase evidence quality, not automatically increase the number of emergency alarms.
Part II — How GestureLair should interpret signals
4. Replace pose-counting with event intelligence
Your current laboratory has a useful principle: all simultaneously active signs should be retained, rather than choosing a single winning pose.

Keep that principle. Change how severity is calculated.

Right now, two active signs cause Send. But consider these examples:
Observations    What the observations establish    Appropriate interpretation
Chin down + hands still    Head lowered while hands are stationary    Common resting or reading posture
Arms raised + shoulders tilted    Arms elevated with a change in shoulder alignment    Possibly stretching
Hands moving rapidly + chin down    Rapid hand motion while looking downward    Could be ordinary activity
Sudden collapse + no response to direct check-in    Possible collapse followed by unresolved responsiveness    Potential urgent safety event
Sudden one-sided weakness reported by the user    User reports a recognized emergency symptom    Immediate emergency guidance
User says “Ruby, I need emergency help”    Explicit request for assistance    Activate the authorized SOS pathway
The first three combinations should not automatically contact emergency contacts.

The last three have substantially different safety implications, even though their raw sign counts may be lower.
Proposed event model
Every observation needs separate fields for:
- Identity: Which person and body region produced the observation?
- Measurement: Which physical quantity changed, in what units?
- Temporal relationship: Did it occur before, during or after another event?
- Quality: Is the observation reliable, uncertain or unavailable?
- Context: Was the person intentionally performing an action?
- Consequence: Is there evidence of impaired function, injury, an explicit request for help, or another safety concern?
- Disposition: What response is justified, and what remains unverified?
The state of an event must distinguish observed, ended, last observed, missing measurement and not evaluated.

For example, if a person lowers their chin and subsequently leaves the frame, the system can preserve the historical sequence. But it should not claim their chin is currently down after the head is no longer visible.
5. Temporal intelligence
A genuinely useful monitoring system must understand more than simultaneous poses.
Example: possible collapse sequence
1. Before event: A person is seated upright and moving normally.
2. Onset: Their upper body suddenly descends or loses its previous alignment.
3. Afterward: They remain in an unusual low position, with limited observed movement.
4. Verification: Ruby requests a response using suitable accessible channels.
5. Disposition: A response, an explicit request for help, or a separately validated emergency detector determines what happens next.
This sequence is a candidate safety event, not proof of unconsciousness or a diagnosis.
V4 should support these temporal relationships:
Relationship    Meaning    Example
Simultaneous    Two observations overlap    Arm movement and head movement
Precedes    One event occurs before another    Loss of balance before a fall-like descent
Follows    An event begins after another ends    Movement resumes after a still period
Persists    A measurement remains within defined criteria    Sustained trunk lean
Repeats    Similar events occur over time    Repeated rhythmic jerks
Escalates    An observable feature grows in magnitude    Increasing movement variability
Recovers    An abnormal observation returns toward baseline    Movement steadiness improves
Recurs    A new episode begins after resolution    Repeated fall-like events
Contradicts    Evidence does not fit the proposed interpretation    User is deliberately exercising
Becomes unknown    Measurement stops being trustworthy    Body becomes occluded
The last relationship matters as much as the others. Loss of visibility is a change in observability, not necessarily a change in health.
6. Understanding the user's normal behavior
V4 should establish personal baselines, but those baselines must be task-specific.

Possible contexts include:
Context    What may be normal
Typing    Rapid finger movement, limited forearm movement
Reading    Long periods of head-down posture
Video calls    Facial motion, nodding, hand gestures
Gaming    Fast hand movement and repeated postural changes
Exercise    Increased movement amplitude and frequency
Resting    Extended periods with relatively little motion
Music practice    Repetitive and precisely timed finger movement
Eating    Hand-to-mouth movement
Stretching    Sustained elevated-arm and tilted-body positions
Guided motor assessment    Controlled movements defined by the test
These contexts should be inferred cautiously or explicitly selected by the user.

Personal baselines should include expected variation by task, time, camera geometry and measurement quality. They should also retain historical reference periods, rather than continuously adapting until gradual deterioration is reclassified as normal.

A comparison is meaningful only when the measurements are sufficiently comparable.
7. Signal quality and feasibility labels
I propose that every feature carry a measurement-grade label.
Grade    Definition
Q0 — Unavailable    Required anatomy or sensor not available
Q1 — Unreliable    Observable but too noisy or occluded for interpretation
Q2 — Relative measurement    Useful for within-session movement comparisons
Q3 — Calibrated measurement    Validated against a defined reference under specified conditions
Q4 — Clinically validated    Appropriate evidence supports a specific medical intended use
These are proposed internal GestureLair labels, not published medical-standard grades.

A critical rule: the quality grade belongs to a particular measurement, under particular conditions. Calibrating head pitch does not validate eye tracking, and validating tremor frequency does not validate seizure detection.
8. What the Analysis agent should understand
Ruby's Analysis agent should have access to an event history rather than isolated snapshots.

It should be capable of answering questions such as:
- Has the same movement appeared previously?
- Did the movement occur while the person was using gesture control?
- Did another independent signal change at the same time?
- Was this a gradual change or an abrupt event?
- Is the measurement reliable enough to compare?
- Does the user have a plausible explanation?
- Did the event resolve on its own?
- Is the result worth recording for future comparison?
- Is there enough evidence to ask for assistance, rather than merely report an observation?
The agent should produce observations, comparisons, uncertainties and suggestions, not unsupported medical diagnoses.

For example:
“I observed repeated small movements in your right hand during the hold test. The pattern was more variable than your previous comparable session, but the camera angle also changed. I can't determine the cause. Would you like to repeat the measurement?”

That is a useful, technically defensible output.
Part III — Medical and safety event catalogue
This is the heart of the product scope.

The catalogue below separates observable evidence, possible medical relevance, and safe product behavior. The named conditions describe research use cases, not diagnoses GestureLair can make.
9. Falls, collapses and loss of responsiveness
A fall detector needs to recognize a sequence, not simply a body orientation.

Fast descent, a transition toward floor level, subsequent posture, and recovery behavior may all contribute evidence. Even a well-trained system must account for sitting, bending, lying down voluntarily and people partially outside the camera view.
Event family    Candidate observable combination    What must remain uncertain
Sudden collapse    Abrupt downward motion + unusual final position    Cause of descent
Possible fall    Change from upright to low posture + floor-level occupancy    Whether a real fall occurred
Fall with little subsequent movement    Fall-like event + prolonged limited movement    Responsiveness, injury
Seated slump    Sudden trunk/head descent while seated    Sleep, fatigue, fainting, voluntary posture
Possible loss of responsiveness    Concerning event + no confirmed response to check-in    Actual consciousness
Repeated loss of balance    Recurrent abrupt trunk corrections or instability    Medical cause
Difficulty getting up    Repeated unsuccessful-looking rise movements    Weakness, injury, intentional activity
Fall followed by recovery    Fall-like event + verified movement/responsiveness    Whether injury still requires evaluation
Required behavior: preserve the event sequence, initiate a clear safety check when warranted, allow immediate SOS, and offer emergency assistance when the person reports serious symptoms or injury.

A fall that looks benign on video can still involve head injury or other complications. Equally, a person lying still may simply be resting.
10. Neurological and motor-function events
The body-tracking foundation is strongest here, particularly for quantitative motor assessment.
Event family    Measurements and combinations    Interpretation boundary
Repeated hand oscillation    Spectral frequency, amplitude proxy, duration    Tremor-like movement, not a diagnosis
Changes in finger coordination    Tapping speed, variability, amplitude    Motor-performance change
Reduced arm movement    One-sided trajectory change or reduced range    Not proof of weakness
Unilateral arm drift    Guided arm-holding task + one arm descends    May warrant urgent assessment if sudden and unexplained
Facial movement asymmetry    Smile/mouth landmark comparison under controlled pose    Not proof of stroke
Sudden coordination change    New asymmetry + disrupted movement    Possible functional change
Repeated involuntary-looking jerks    Rhythmic or irregular repeated movement    Cause unknown
Generalized seizure-like movement    Whole-body repeated movement + possible fall or altered responses    Not proof of seizure
Focal seizure-like event    Repetitive localized movement or unusual pauses    Many similar normal behaviors exist
Sudden head instability    New head oscillations, repeated loss of alignment    Not proof of neurological disease
Difficulty initiating movement    Pauses and delayed motion in guided tasks    Requires task context
Progressive movement changes    Longitudinal changes in validated motor features    Requires clinical interpretation
A stroke-related use case deserves a particularly strict response policy.

The CDC's May 2026 guidance identifies sudden balance problems, visual changes, facial weakness, arm weakness and speech disturbance as reasons to seek emergency assistance. A confirmed or credible report of these symptoms must not wait for multiple camera signs to accumulate. CDC


GestureLair could support a guided face/arm/speech check, but should not treat a negative camera assessment as ruling out stroke. Nor should it delay emergency calling to finish an assessment.

For seizure-like events, the CDC identifies prolonged seizures, repeated seizures, breathing difficulty, injury and failure to recover as important reasons to seek urgent help. CDC


Again, the product can measure visible movement and elapsed time; it cannot assume a neurological cause from those measurements.
11. Breathing, cardiac and other acute concerns
This domain has potentially life-saving applications, but a standard webcam offers substantially weaker evidence.
Event family    Potential sources    What GestureLair could legitimately do
Reported breathing difficulty    User speech or manual distress input    Immediate assistance workflow
Visible labored breathing    Torso movement, audio, posture    Research observation and check-in
Choking-like behavior    Hand near throat + distress behavior + speech/breathing difficulty    Request clarification; respond urgently to confirmed inability to breathe
Possible respiratory arrest    Reliable external respiratory sensor or qualified human report    Emergency workflow according to validated criteria
Suspected cardiac arrest    Witness reports unresponsiveness and absent/abnormal breathing    Emergency calling and CPR/AED guidance
Reported severe chest discomfort    User report    Emergency guidance and SOS
Sudden loss of balance or fainting-like episode    Postural transition and responsiveness    Safety check; cause unknown
Possible low blood glucose    Confirmed glucose sensor data or user-reported symptoms    Sensor-specific or user-directed guidance
Serious injury    User/witness report, potentially visible trauma    Emergency assistance when indicated
Acute distress without clear cause    Strong user-requested help signal    Assistance without requiring a diagnosis
An important example: hand-to-chest motion does not establish a heart attack. A hand near the throat does not establish choking. Neither event should be autonomously diagnosed from pose detection.

The American Heart Association identifies unresponsiveness combined with absent or abnormal breathing as a critical cardiac-arrest warning pattern and emphasizes emergency calling, CPR and AED access. That standard concerns actual assessment of a person; it does not make an ordinary webcam a validated cardiac-arrest detector. American Heart Association+1

12. Functional, rehabilitation and long-term monitoring
Not every useful medical application is an emergency detector.

V4's broader scope can include:
Domain    Potential measurements
Physical rehabilitation    Joint range, movement repetition, symmetry, exercise completion
Movement disorders    Tremor characteristics, tapping, movement amplitude and speed
Mobility    Sit-to-stand transitions, gait features when legs are visible
Posture    Sustained configurations and changes over time
Fatigue-related observations    Blink and movement variability, without asserting fatigue as a diagnosis
Recovery tracking    Comparable movement performance across guided sessions
Accessibility adaptation    Cursor stabilization and input tolerance based on observed motor behavior
Assisted living    Movement transitions, check-ins and optional caregiver notifications
Remote clinical assessment    Structured movement records for appropriately supervised evaluation
Personal movement analytics    Long-term changes in observable mobility and coordination
These features could eventually become distinct applications of the same signal system, but their requirements should live in the common scope.
Part IV — Multi-person medical intelligence
13. Monitoring one, two or more people
The system should treat each person as an independent observation subject.

An important limitation: tracking two hands is not the same as tracking two people.

Google's MediaPipe Pose Landmarker supports a configurable maximum number of poses, while its Face Landmarker supports a configurable maximum number of faces. These separate results must still be associated with the correct individual. The legacy Holistic pipeline explicitly targets the most prominent person. Google for Developers+2


Therefore, multiple-person monitoring requires more than increasing a num_poses setting.
Required person-tracking capabilities
Capability    Required behavior
Person detection    Identify separately visible people
Person tracking    Maintain an ephemeral ID as each person moves
Body association    Associate each hand, face, arm and posture with the correct person
Temporal continuity    Maintain individual event histories over frames
Entry / exit    Record when someone enters, exits or becomes unobservable
Occlusion handling    Suspend uncertain measurements rather than inventing them
ID recovery    Reassociate after brief interruptions when justified
Ambiguous identity    Mark attribution uncertain; do not merge people
Monitoring permission    Distinguish enrolled, consenting subjects from other people
Independent check-ins    Direct questions to the correct subject when feasible
Independent alerts    Specify exactly which person and evidence triggered an event
Shared environment    Understand that one person may be assisting another
Example: two-person tracking
Person A
A-001
Upright • Moving normally
Person B
B-002
Low posture • Check context
Event attribution

Person B has a low-body-position observation. Person A remains upright. The event must not be attributed to A or described as a medical emergency without further evidence.
Conceptual illustration; body positions and tracking IDs are synthetic.
14. Multiple-person situations the system must understand
A comprehensive monitoring system needs to distinguish at least the following situations:
- One person experiences a concerning event while another remains unaffected.
- Two people independently exhibit unusual movements.
- One person assists another in standing or recovering.
- Two people cross paths and their tracking IDs become ambiguous.
- One person blocks the camera's view of another.
- A monitored person leaves while an unmonitored visitor remains.
- One person answers Ruby while Ruby is asking about someone else.
- A witness explicitly reports that another person needs help.
- A person appears unresponsive while a nearby individual is trying to assist.
- Two people perform the same intentional exercise.
- A person helps another into a sitting or lying position.
- An event starts in the view of one camera and continues in another.
For safety purposes, voice responses need person attribution where possible. If speaker identity is uncertain, Ruby should ask for clarification, not treat a bystander's “I'm okay” as confirmation that the affected person is okay.

Multiple-person monitoring also creates a major privacy and consent problem. The presence of a visitor should not automatically enroll that person into longitudinal health profiling. Recognition of someone's face for tracking across frames is different from having permission to identify and monitor them medically.
Part V — The complete emergency simulation laboratory
15. Simulation design philosophy
The simulation lab should test three fundamentally different things:
Signal test

Can the system observe and retain a movement correctly?
Reasoning test

Does it interpret combinations and context correctly?
Response test

Does the correct warning or simulated emergency flow execute?
Your existing S0–S19 tests remain valuable as signal and state-machine tests. The larger catalogue needs independent emergency-event simulations and negative controls.
Simulation response vocabulary
I propose five expected outcomes:
Code    Expected result
OBS    Record an observation; no emergency implication
CHECK    Ask a contextual safety question
RECHECK    Request a guided assessment or verify the measurement
URGENT    Present immediate emergency guidance for a credible user/witness-reported red flag; offer SOS
E-SIM    Run the full emergency workflow in a safe, isolated simulation with no real contact dispatch
E-SIM describes what the laboratory should test, not permission to send a real-world emergency alert.

A simulated emergency can demonstrate that the software functions correctly. It does not demonstrate that the medical event could be recognized safely in real-world conditions.
16. Emergency candidate catalogue
Each scenario below defines a distinct event pattern the laboratory should be able to reproduce. All physically dangerous events should be tested using synthetic signal injection, appropriately licensed recordings, mannequins or controlled nonhazardous substitutes—not by deliberately causing an actual fall, choking event, seizure or loss of consciousness.
A. Collapse, falls and responsiveness
ID    Simulated event combination    Expected
F01    Upright → abrupt downward movement → floor-level posture    CHECK + event record
F02    Fall-like transition → continued limited movement → unresolved check-in    E-SIM
F03    Sudden seated slump → sustained head/trunk position → unresolved check-in    E-SIM
F04    Fall-like event → person reports serious injury    URGENT
F05    Fall-like event → witness reports loss of consciousness    URGENT
F06    Repeated loss-of-balance patterns → one fall-like event    E-SIM
F07    Fall-like transition → repeated unsuccessful-looking attempts to rise    E-SIM
F08    Abrupt descent → body no longer visible    CHECK; coverage uncertain
F09    Fall-like event → person reports severe head injury symptoms    URGENT
F10    Fall-like event → person recovers movement but reports severe pain    URGENT
These are different from ordinary posture recognition because they examine transitions and subsequent behavior.

F08 is a deliberate exception: disappearing after a concerning event raises uncertainty, but does not prove that the person collapsed outside the frame.
B. Sudden neurological or motor-function changes
ID    Simulated event combination    Expected
N01    Sudden one-sided arm movement change + user reports weakness    URGENT
N02    New facial asymmetry + user reports difficulty speaking    URGENT
N03    Guided arm hold → one arm drifts + new reported neurological symptoms    URGENT
N04    Sudden balance difficulty + reported speech disturbance    URGENT
N05    Abrupt coordination change + reported confusion    URGENT
N06    User reports sudden visual disturbance    URGENT
N07    Person reports sudden facial weakness that subsequently resolves    URGENT
N08    One-sided movement difference during ordinary activity, without other evidence    RECHECK
N09    New repetitive hand oscillation during a reliable hold test    RECHECK
N10    Sudden unexplained inability to complete a guided movement, reported by user    CHECK; urgent pathway if accompanied by acute neurological symptoms
The most important distinction: N01–N07 do not require GestureLair to diagnose a stroke. A credible report of an acute recognized warning symptom is itself reason to show emergency guidance.

A negative or normal camera reading must never cancel a credible emergency symptom report.
C. Seizure-like events
ID    Simulated combination    Expected
SZ01    Fall-like transition + repeated generalized jerking + limited responsiveness    E-SIM
SZ02    Repetitive jerking + unresolved responsiveness check    E-SIM
SZ03    Witness reports seizure activity continuing beyond five minutes    URGENT
SZ04    Witness reports repeated seizures without recovery    URGENT
SZ05    Suspected seizure-like event followed by reported breathing difficulty    URGENT
SZ06    Witness reports a first seizure    URGENT
SZ07    Witness reports seizure-related injury    URGENT
SZ08    Localized repeated movement only, with no impairment or additional evidence    OBS / RECHECK
SZ09    Repetitive movement → apparent recovery → subsequent similar event    E-SIM
SZ10    Suspected event in water, reported by a witness    URGENT
The CDC's seizure first-aid recommendations distinguish situations that require emergency assistance, including seizures exceeding five minutes, recurrent episodes without recovery, injury and breathing problems. CDC


The duration threshold belongs to a properly identified or reported seizure episode, not any arbitrary repetitive hand movement.
D. Breathing and choking-related distress
ID    Simulated combination    Expected
R01    User says they cannot breathe    URGENT
R02    Witness reports unresponsiveness with absent or abnormal breathing    URGENT
R03    Hand near throat + user confirms inability to speak or breathe    URGENT
R04    Visible labored-breathing pattern + unresolved check-in    E-SIM
R05    Reliable external respiratory monitor reports a critical validated event    E-SIM pending device validation
R06    Repeated gasping-like audio + visible concerning posture    CHECK / E-SIM for detector testing
R07    User reports severe breathing difficulty while camera shows normal movement    URGENT
R08    Hand-to-neck motion without other distress evidence    OBS
A suspected choking event cannot be safely inferred from hand location alone. The Red Cross describes severe choking in terms of airway obstruction and inability to breathe, cough or speak effectively, which requires urgent action. Red Cross

E. Cardiac-related and other acute emergencies
ID    Simulated combination    Expected
C01    User reports severe chest discomfort and requests assistance    URGENT
C02    Witness reports collapse, unresponsiveness and abnormal breathing    URGENT
C03    Validated wearable detects a critical event and triggers its established protocol    E-SIM for integration
C04    User reports severe chest symptoms but camera movements appear normal    URGENT
C05    User reports fainting followed by ongoing concerning symptoms    URGENT
C06    Person explicitly activates emergency SOS    E-SIM in lab; real authorized SOS outside lab
C07    External glucose sensor reports an event under its validated protocol    E-SIM for integration
C08    Witness requests immediate assistance for an observed injury    URGENT
The critical lesson from C04 is that medical concerns are not limited to what a camera can see. User reports, witness reports and suitable devices must take precedence when they describe urgent symptoms.
F. Emergency communication and rescue
ID    Scenario    Expected
E01    User says “Ruby, I need help”    Clarify need if safe to do so; offer immediate SOS
E02    User explicitly says “Call emergency services”    Initiate authorized emergency calling handoff
E03    User activates manual SOS while all movement signals are normal    Start SOS without demanding additional body evidence
E04    User requests help for another person    Person-specific SOS and incident report
E05    Emergency contact cannot be reached    Report failed delivery and use configured alternative
E06    First contact acknowledges the incident    Record acknowledgement; follow the configured response policy
E07    Incident repeats after a dismissed check-in    Record new event; reassess without suppressing it automatically
E08    User reports urgent symptoms after a previous “I'm okay”    Begin a new urgent incident
E09    Internet is unavailable during SOS    Show offline failure, available calling methods and any confirmed local handoff
E10    Location is unavailable    Continue the help workflow without inventing an address
These scenarios deliberately test the response system independently of camera detection.
17. Normal-activity and false-alarm catalogue
This category is as important as the emergency catalogue.

If GestureLair repeatedly alarms during ordinary activities, people will stop trusting it.
ID    Scenario    Correct result
FP01    Looking down at a phone    OBS
FP02    Reading with chin down and hands still    OBS
FP03    Sleeping with head lowered at a desk    No inferred unconsciousness
FP04    Both hands raised during stretching    OBS
FP05    Both hands moving rapidly while gaming    OBS
FP06    Shoulder tilt while reaching for an object    OBS
FP07    One arm raised during a conversation    OBS
FP08    Hand against cheek while thinking    OBS
FP09    Hand near nose or mouth while eating    OBS
FP10    Hand near chest or throat while adjusting clothing    OBS
FP11    Repeated finger motion while playing music    Task-aware OBS
FP12    Voluntary hand shaking during an experiment    Mark intentional movement
FP13    Standing up quickly without losing balance    OBS
FP14    Bending to tie shoes or pick something up    No fall alarm
FP15    Lying down on a sofa voluntarily    No fall alarm
FP16    Leaning out of the camera view    Coverage status, not emergency
FP17    Leaving the room normally    Subject exited; no emergency
FP18    Camera covered or lighting lost    Monitoring unavailable
FP19    Tracking jitter falsely moves landmarks    Reject unreliable measurement
FP20    One hand leaves frame while the other stays    Partial visibility, not hand immobility
FP21    Face asymmetry caused by camera angle    Quality warning
FP22    Blinking frequently or keeping eyes closed briefly    No diagnosis or emergency
FP23    Laughing, crying or coughing without confirmed danger    Observable event only
FP24    Deliberate collapse movement in a workout or performance    Context-aware assessment; no automatic emergency dispatch
The difference between the two catalogues is not simply threshold tuning. The detector must understand which evidence makes one event different from ordinary behavior.

Research on fall detection repeatedly identifies false alarms from activities such as bending, squatting and kneeling as a major deployment challenge. PubMed Central (PMC)+1

18. Multi-person simulation catalogue
The laboratory should support independent person IDs, cross-person interactions, visual overlap, re-identification failures and witnessed emergencies.
ID    Scenario    Correct behavior
MP01    A sits normally; B makes a sudden fall-like movement    Event belongs to B only
MP02    A moves hands rapidly; B lowers chin    Do not combine their signs
MP03    A and B both raise arms    Record independent movements
MP04    A falls; B approaches to help    Track both roles without assuming successful assistance
MP05    A becomes partly hidden behind B    Mark A's measurements as partially unavailable
MP06    A and B cross paths    Preserve identities where reliable; flag uncertainty otherwise
MP07    A answers “I'm okay”; the check-in concerns B    Do not clear B's event without reliable attribution
MP08    B reports that A needs help    Record a witness-reported event concerning A
MP09    A leaves; B enters the same camera position    Do not assign A's medical history to B
MP10    A has an active event while B begins another    Maintain two independent incidents
MP11    A performs an exercise; B imitates it    Do not automatically label both movements abnormal
MP12    A and B overlap, making arm ownership ambiguous    Suspend affected measurements
MP13    A helps B into a chair    Do not automatically classify the assisted descent as a fall
MP14    A points at B and asks Ruby to check B    Resolve the intended target or ask for clarification
MP15    Several people enter; tracking capacity is exceeded    Disclose which subjects are not reliably monitored
MP16    A non-consenting visitor enters    Apply privacy policy; do not silently create a health profile
MP17    A changes rooms and another camera acquires a matching subject    Preserve continuity only under an authorized, reliable identity-association mechanism
MP18    B is in distress but A is blocking visibility    Track limited evidence and preserve B's unresolved status, without inventing measurements
The implementation should explicitly support multiple simultaneous incidents. A single global current_emergency variable would be inadequate.

Each incident must carry its own person ID, timestamps, evidence, state, responses and contact-routing decisions.
19. Time-sequence and compound-event catalogue
Some combinations become meaningful because of their order, not just because two signs are active.
ID    Sequence    What the lab verifies
T01    Chin down → hands still    Preserves the sequence without automatic emergency escalation
T02    Head lowered → returns upright    Clears current pose but retains historical event
T03    Rapid movement → abrupt stillness    Distinguishes stopped motion from loss of tracking
T04    Fall-like descent → low posture → movement recovery    Correct incident lifecycle
T05    Fall-like descent → low posture → unresolved check-in    Simulated escalation logic
T06    Repetitive movement → pause → repetitive movement    Recognizes separate episodes
T07    One arm weak-looking in a guided task → repeat task normal    Reports conflicting observations
T08    Facial asymmetry appears only during head rotation    Identifies angle-related confounding
T09    Concerning event → person leaves frame    Retains last-known observation; current status unknown
T10    Concerning event → user confirms safety → new concerning event    Creates a new incident
T11    Two signs appear simultaneously → one ends    Updates the active set independently
T12    Three signs active → camera loses tracking    Does not treat missing data as persistent active signs
T13    Measurement repeatedly crosses a threshold    Uses hysteresis or validated temporal logic to avoid flickering
T14    One sign remains active for a long period    Prevents repeated duplicate alerts without suppressing a genuinely new incident
T15    Event starts immediately before camera interruption    Marks the episode unresolved and coverage impaired
T16    User reports acute symptoms → camera reports normal landmarks    User report is not overridden by normal pose readings
This establishes an important requirement: the lab must test state transitions, not only whether a final pose was recognized.
20. Camera, software and emergency-delivery failures
A system that monitors people needs failure-mode simulations as part of its core specification.
ID    Failure scenario    Required behavior
SYS01    Camera unplugged or permission revoked    Monitoring unavailable
SYS02    Camera frame freezes    Detect stale timestamps; never present frozen analysis as live
SYS03    Low lighting causes poor face detection    Suppress unsupported facial measurements
SYS04    High CPU usage causes delayed analysis    Surface degraded performance
SYS05    Ruby crashes while gesture control continues    Preserve isolation; show medical safety coverage state
SYS06    Gesture engine crashes while medical engine remains active    Medical engine follows its own safe behavior; no unintended cursor action
SYS07    Analysis agent becomes unavailable    Deterministic safety controls remain independent
SYS08    Network connection fails during notification    Display failed or pending delivery truthfully
SYS09    WhatsApp message is submitted but delivery is not confirmed    Do not report it as delivered
SYS10    Android phone is disconnected    Emergency calling handoff is unavailable
SYS11    Emergency contact refuses or misses a call    Apply the configured alternative notification path
SYS12    Location permission is disabled    Do not fabricate location; offer manual sharing
SYS13    Several people exceed the configured tracking capacity    Coverage warning
SYS14    Model update changes landmark outputs    Regression and calibration validity checks
SYS15    Tracking identity changes unexpectedly    Prevent historical data contamination
SYS16    A test event accidentally enters the live sender    Hard block real contact dispatch in simulation mode
SYS17    Laptop sleeps, lid closes or application terminates    Monitoring visibly stops; no claim of continued protection
SYS18    User cannot hear or speak during a check-in    Offer visual, tactile or caregiver-compatible alternatives
These scenarios belong to the master scope because they determine whether the system is trustworthy in an actual incident.
21. What changes in your existing S0–S19 tests?
I would preserve your original scenario IDs as regression tests and change the medical interpretation, not the underlying measurement tests.
Existing tests    Keep testing    Revised safety interpretation
S0    Hands still    Normal observation
S1–S3    Chin down, still hands, frame exit    Verify combinations and historical state; do not equate them with emergencies
S4–S5    Fast hands with or without chin down    Record signals; require context before warning
S6–S8    Elevated arms and shoulder tilt    Generally ordinary posture observations
S9–S11    One-arm and one-hand differences    Measure bilateral differences; avoid assuming weakness
S12–S13    Hand near face    Record proximity without inferring distress
S14    Arm dropped    Distinguish voluntary lowered arm from sudden loss of function
S15–S16    Repeating wobble    Quantify oscillation; do not infer disease
S17–S18    Head away and hands still    Track orientation and visibility; not an emergency
S19    “Ruby, I am okay”    Test response attribution, incident resolution and contact status
S5 and S7 should still prove that multiple simultaneous signals survive independently.

S19 requires special handling: saying “I'm okay” can resolve a routine check-in, but it cannot undo a message already delivered or establish that someone with reported stroke symptoms no longer needs medical evaluation.

The original scoring system should remain available as a legacy simulation policy, clearly isolated from medical-safety decision logic.
Part VI — The safety and emergency response system
22. A new severity model
I would replace the current sign-count severity logic with a safety state machine that evaluates evidence strength, possible consequences and response urgency separately.
State 0 — Monitoring

Normal observations, personal-baseline tracking and no current safety concern.
State 1 — Anomaly observed

An unusual measurement appears. The system records it, evaluates context and measurement quality, and may suggest a repeat assessment.
State 2 — Safety check-in

A concerning event justifies asking whether the person needs help. The response is associated with the correct person and incident.
State 3 — Urgent assistance recommended

A credible acute symptom report, witness report, or appropriately validated detector indicates that medical attention may be urgently needed. The interface prioritizes emergency guidance and access to help.
State 4 — Emergency workflow activated

Explicit SOS or a separately authorized and validated automatic trigger starts the communication workflow. Delivery, acknowledgement and failures are tracked.
These states are not necessarily traversed in order.

A person explicitly requesting emergency assistance can go directly to State 4. Someone reporting sudden stroke symptoms should be shown urgent help without waiting through a prolonged monitoring or confirmation sequence.

A medical emergency is not determined by counting active landmarks.
23. How Ruby should behave
Ruby needs different conversational policies for different levels of concern.
Situation    Appropriate Ruby behavior
Ordinary movement    Remain unobtrusive
Minor movement variation    Explain the observation if asked or relevant
Uncertain measurement    Explain that the camera cannot measure reliably
Concerning event    Ask one clear, actionable check-in question
Person requests help    Prioritize the request immediately
Credible acute emergency symptom    Offer emergency calling and appropriate guidance promptly
No response after a concerning event    Follow the event-specific tested safety policy; never infer unconsciousness solely from silence
Emergency contact acknowledged    Report actual acknowledgement
Emergency contact not reached    Disclose the failure and offer alternatives
Apparent event resolved    Report what changed without asserting medical safety
Conversation requirements
Ruby should be able to distinguish these statements:
- “Ruby, I'm fine.”
- “Ruby, I need help.”
- “Ruby, my father just collapsed.”
- “Ruby, why did you flag my movement?”
- “Ruby, stop monitoring me.”
- “Ruby, this is a simulation.”
- “Ruby, I have sudden weakness in my arm.”
It should also understand negation, corrections, interruptions and references to other people.

For example, “My father is not responding” is fundamentally different from “I'm not responding to that question.”

In an emergency interface, Ruby should prioritize clarity over conversational personality. Short speech, readable text, accessible controls and reliable interruption are more important than sounding natural.
24. Emergency communication requirements
Your previously defined product direction is appropriate:
- WhatsApp, email or SMS through explicitly configured integrations for personal contacts.
- Google Maps for nearby hospital discovery and routing.
- An Android phone for the intended emergency-calling handoff.
- No Apple Messages, Maps or Continuity dependency.
- No medical-analysis access to Quartz cursor actions.
But each of these needs independent reliability requirements.
Contact notification lifecycle
A message should have states such as:

Created → Queued → Submitted → Delivered (if verifiable) → Acknowledged

Failures should include:

No network, Phone unavailable, Provider rejected, Timeout, and Delivery unknown.

Submitting a WhatsApp message is not the same as proving that an emergency contact received it. Nor does receiving a message mean somebody is responding.

The system should distinguish an alert being sent, delivered, read and explicitly acknowledged whenever the channel actually supports those states.
Emergency calling
India's Ministry of Home Affairs identifies 112 as the national unified emergency number. Ministry of Home Affairs


The Android handoff requires a working, verified integration. The Mac should never display “Emergency services called” merely because it issued a command to the phone.

When urgent assistance is needed, contacting emergency services must not be delayed by looking for hospitals on Google Maps.
25. Emergency assistance cards
The product should contain a controlled library of reviewed guidance rather than allowing a conversational model to improvise instructions.
Reported or verified situation    Information to present
Suspected stroke symptoms    Seek emergency assistance immediately; note symptom onset time
Suspected cardiac arrest    Call emergency services; follow dispatcher guidance for CPR/AED
Seizure witnessed    Protect from injury, time the event, follow recognized seizure first-aid guidance
Serious fall or injury    Seek help; avoid unnecessary movement if significant head, neck or spinal injury is suspected
Severe choking    Immediate emergency assistance and age-appropriate first-aid guidance
Serious breathing difficulty    Emergency calling and assistance while awaiting responders
Unclear emergency    Emergency calling, location sharing and communication with responders
The instruction shown must depend on information actually established by the user, a witness, a qualified sensor or a validated detection workflow.

For example, the CDC advises against restraining a person during a seizure or placing objects in their mouth. The American Heart Association recommends prompt emergency action when someone is unresponsive and not breathing normally. CDC+1


Instructions should come with a source, revision date, applicable age group and constraints. A medical reviewer should approve the content and changes.
Part VII — What GestureLair must never hypothesize
This deserves its own formal requirements section.
26. Prohibited unsupported inferences
Observation    The system must not conclude
Chin down    Unconscious, depressed, fainting
Closed eyes    Unconscious, asleep, medically unresponsive
Hand tremor    Parkinson's disease, essential tremor, anxiety
One arm held lower    Stroke, paralysis
Facial asymmetry    Stroke, nerve damage
Hand on chest    Heart attack
Hand near throat    Choking
Rapid movement    Seizure, agitation, intoxication
Body on floor    Injured, unconscious, fallen
Still body    Cardiac arrest, respiratory arrest
Missed voice response    Incapacitated
Person leaves camera    Collapsed, missing, escaped
High blink rate    Fatigue, deception, stress
Facial expression    Pain severity, emotional state, mental illness
Head wobble    Neurological disease
Abnormal posture    Musculoskeletal disorder
Normal camera-derived pulse    No cardiovascular emergency
Normal pose measurements    Person is medically safe
The rule extends to everything Ruby says or writes.

A hypothesis can be appropriate for a research investigation, but it must be labeled as such. It cannot silently become an established finding or trigger for an emergency response.
Additional non-negotiable safeguards
No fabricated measurements. If a body part is not visible, its measurement is unavailable, not zero.

No diagnosis from a model's explanation. Analysis may explain a detector's measurements but cannot create a new medically authoritative detection result.

No cross-person evidence fusion. A's facial movement and B's arm movement cannot constitute one person's suspected neurological event.

No reliance on negative evidence from absent sensors. A webcam failing to observe respiratory movement does not establish that breathing has stopped.

No automatic escalation from ordinary pose combinations. The current chin-down rule remains a simulation, not a medical emergency rule.

No automatic reassurance from negative camera findings. Many life-threatening medical conditions can occur without camera-visible abnormalities.

No false claims of rescue. The product must never say “help is coming” unless that fact has been reliably established.
Part VIII — Data intelligence and architecture requirements
27. A common observation model
All seven tracking regions should publish measurements to a shared event schema. Independent sensors should be able to extend it.

I would require six data structures.
Record    Purpose
Person    Ephemeral tracking ID, enrollment/consent state, association confidence
Measurement    Sensor, feature, value, unit, timestamp, quality
Observation    Detected movement pattern and evidence interval
Episode    Temporally connected observations concerning one person
Decision    Evaluated rule, inputs, uncertainty and resulting state
Response    Check-in, notification, acknowledgement or failure
An episode should preserve the full evidence set and its history, including which observations were active simultaneously and which had already ended.
Example of an episode record

{
  "episode_id": "LAB-EXAMPLE-001",
  "person_id": "P002",
  "simulation": true,
  "observation": {
    "type": "fall_like_transition",
    "status": "under_review",
    "evidence": [
      "rapid_downward_motion",
      "low_body_position",
      "limited_observed_movement"
    ],
    "quality": "partially_valid"
  },
  "check_in": {
    "status": "unresolved",
    "response_attribution": "unknown"
  },
  "decision": {
    "classification": "possible_safety_event",
    "medical_diagnosis": null,
    "evidence_status": "insufficient_for_diagnosis"
  },
  "safety": {
    "action": "simulate_emergency_workflow",
    "real_contact_dispatch": false
  }
}

This structure provides auditability. When Ruby explains an incident, the explanation must reference observations actually contained in the record.
28. Preserving your three operating modes
Requirement    Gesture Control    Medical    Combined
Cursor movement    Enabled    Disabled    Enabled
Gesture commands    Enabled    Disabled or restricted    Enabled
Medical measurements    Off unless explicitly opted in    Enabled    Enabled
Ruby voice interaction    Enabled    Enabled    Enabled
Movement analytics    Gesture-oriented    Medical-oriented    Both, independently
Manual SOS access    Available    Available    Available
Medical engine can issue Quartz actions    Never    Never    Never
Combined mode requires special consideration.

The gesture-control pipeline should continue using stabilized movement, while the medical measurement pipeline should access minimally processed landmarks with known filtering characteristics.

Otherwise, smoothing may suppress the exact small movements you're trying to analyze.

The safety engine must not move the cursor, issue clicks, interrupt drag state through Quartz, or become dependent on cursor ownership.
29. Privacy, consent and data management
Medical observations are particularly sensitive.

The complete scope should include:
- Explicit opt-in for medical monitoring and separately for recording raw video.
- Independent consent and settings for each enrolled person.
- A visible monitoring indicator.
- Local processing by default.
- Clear storage retention and deletion controls.
- Encrypted local records and protected contact credentials.
- Access controls for medical reports and incident history.
- Separate permission for emergency location sharing.
- No silent enrollment or medical profiling of visitors.
- A defined lawful basis, safeguards and notice process for any multi-person monitoring.
- Incident logs that retain the minimum information necessary for their purpose.
India's Digital Personal Data Protection framework creates obligations relevant to personal-data processing, while CDSCO's July 21, 2026 guidance addresses software intended for medical purposes under the Medical Devices Rules, 2017. Press Information Bureau+1


A product claiming to detect medical emergencies may face substantially different regulatory expectations from a general movement-tracking research tool.
Part IX — How to establish that the system is reliable
30. Evaluation is part of the scope, not an afterthought
I would require separate evaluations for landmark measurements, anomaly recognition, event recognition and emergency communication.
Evaluation area    Metrics
Tracking    Landmark error, tracking continuity, missing-frame rate
Person attribution    ID switches, hand/body association accuracy
Movement measurement    Error versus reference sensor, repeatability, drift
Anomaly recognition    Detection sensitivity, precision, false positives
Event recognition    Event-level sensitivity, missed-event rate, detection latency
Long-term operation    False alerts per person-hour/day, uptime, interrupted sessions
Response handling    Check-in success, response-attribution accuracy
Communication    Delivery rate, acknowledgement rate, delay, failed sends
Safety    Missed emergencies, nuisance alarms, incorrect escalations
Fairness    Performance across different people, lighting, clothing, mobility and skin tones
The product should report performance for individual event types rather than one universal accuracy percentage.

A detector that identifies tremor-related measurements accurately has not thereby validated fall detection or stroke recognition.
Why false alarms matter
Suppose a detector is 99% specific for each independent one-minute observation window. If the system operates throughout a day and sees no actual emergency, the expected number of false-positive windows would be:
\[
1440 \times 0.01 = 14.4
\]
That is roughly fourteen false-positive windows per day, under the simplified assumption that all windows are genuinely negative. Actual event-level alert counts depend on clustering and suppression logic.

This is why apparently impressive classifier accuracy can be operationally unacceptable for continuous monitoring.

The 2026 fall-detection literature explicitly emphasizes event-level sensitivity, detection latency and false alarms per patient-day as meaningful real-world evaluation metrics. Wiley Interdisciplinary Reviews

Clinical risk management
If the medical layer progresses toward a regulated medical-device intended use, the design should be evaluated against relevant medical software safety, risk-management and usability standards, including ISO 14971 and IEC 62366-1 as applicable. ISO+1


The goal is not merely to make the software technically accurate. It is to understand the consequences when it is wrong, unavailable, misunderstood or misused.
31. The laboratory's universal acceptance rules
Every simulation should be checked against these properties:
1. All valid signs remain represented independently.
2. Signs belong to the correct person.
3. Missing measurements are never interpreted as stillness.
4. Historical observations remain distinguishable from currently active signs.
5. Ordinary movement combinations cannot independently generate medical diagnoses.
6. A normal camera result cannot override a credible acute symptom report.
7. A direct SOS request never requires a minimum number of pose signs.
8. An unresolved check-in is not automatically proof of incapacity.
9. New incidents are distinguishable from previous dismissed incidents.
10. Simulations can never send actual emergency messages.
11. Delivery and acknowledgement states reflect what was actually confirmed.
12. Ruby never reports an unsupported diagnosis or invents measurements.
13. Medical analysis never controls the macOS cursor.
14. Tracking failures never appear as healthy measurements.
15. Multi-person events remain independently attributed.
16. Medical monitoring status is visible and truthful, especially during interruptions.
These are product invariants: properties the system should maintain regardless of which detectors or models are used.
Part X — Consolidated master capability register
This is the complete product scope expressed as functional requirements, without choosing what to build first.
Domain    Required scope
Human sensing    Hands, fingers, wrists, arms, shoulders, head, face, eyes, torso, legs and full-body pose where visible
Measurement    Position, orientation, movement, acceleration, rhythm, symmetry, coordination, posture and calibrated physical features
Optional modalities    Microphone, depth cameras, wearables, physiological monitors and environmental sensors
Person intelligence    Multiple-person detection, attribution, continuity, occlusion and consent
Context    Intentional actions, selected activities, environment, measurement geometry and task-specific baselines
Time-series analysis    Real-time windows, longitudinal trends, episode boundaries, recurring events
Anomaly analysis    Deviation detection, artifact rejection, temporal correlation, evidence quality
Clinical research    Motor function, fall-like events, seizure-like events, guided neurological assessments, rehabilitation
Safety intelligence    Event-specific concerns, explicit help requests, witness reports, responsive check-ins
Ruby / Analysis    Conversational explanations, event summaries, baselines, comparisons, uncertainty reporting
Laboratory    Positive, negative, combined, temporal, multi-person, interruption and delivery-failure tests
Emergency interface    Safety questions, manual SOS, appropriate emergency guidance, contact and location workflows
Integrations    Authorized WhatsApp/email/SMS sender, Google Maps, verified Android emergency handoff
Privacy    Consent, local-first processing, encrypted records, minimal retention, monitoring controls
Reliability    Live health indicators, graceful degradation, failure isolation, event traceability
Medical governance    Intended-use boundaries, clinical validation, risk management, appropriate regulatory assessment
The product distinction that matters most
GestureLair should not become a system that sees anything unfamiliar and interprets it as danger.

It needs three distinct types of intelligence:
Movement intelligence

It understands which body regions moved, how, when and with what measurement quality.
Contextual intelligence

It understands intentional movement, individual history, event sequences and competing explanations, without inventing conclusions.
Safety intelligence

It knows when to remain silent, when to ask, when to offer immediate assistance and when an authorized, validated escalation workflow should activate.
Final product definition
GestureLair Medical Intelligence is a local-first, multimodal human-monitoring and safety-assistance platform that observes movement and other authorized sensor inputs, builds explainable personal movement records, identifies meaningful anomalies, and supports timely, evidence-based assistance workflows.

Its intended capabilities include continuous measurement when monitoring is active, multiple-person event attribution, contextual anomaly analysis, guided assessments, consented alerts and emergency-response support.

Its central safety limitation must remain explicit: it cannot guarantee detection of medical emergencies or replace professional medical assessment, emergency services or dedicated validated medical monitoring devices.

This is the comprehensive functional and simulation scope I would carry forward for V4. It defines what the product needs to understand and test without determining implementation order or phase boundaries.

The next product decision is not about how many detectors we can add. It is about establishing the precise boundary between a movement observation, a safety concern, and enough evidence to justify an emergency action. Getting that boundary right is what makes the difference between an experimental motion detector and a credible safety product.
