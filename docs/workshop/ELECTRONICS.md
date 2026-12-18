# Electronics and robotics on the workshop bench

Owner, 17 December 2026. The first bench and its parts library are built (step 1 below); he has not tried the library yet. This is the aim, what was found and tried, and the order proposed.

## The aim

He builds real things with his hands and learns from what happens: parts at their real size, every pin and wire with a meaning,
a wrong connection with its real consequence, Ruby beside him to explain it and to suggest another way. From the first LED to
motors, sensors, a chip's inside and a robot; later the same for mechanical engineering. What he designs here for gesture
control and the medical layer he then builds for real. Soldering is learnt by soldering, and is not part of this.

The loop: **say what you expect, connect it, switch it on, see what happens, find out why, try another way.**

## Who decides what is true

A circuit simulator and the maker's data sheet work out what happens. Ruby's conversation model explains it, asks questions and
proposes alternatives; it never makes up a voltage, a pin or a result. An alternative she proposes is built and simulated
before she says that it works. Where the simulation does not know, such as how long a part survives, she says so.

## What exists already (looked up and tried on 17 December 2026)

| For | Package | Licence | Tried here |
|---|---|---|---|
| 3D parts: resistors, LEDs, capacitors, chips, connectors, Raspberry Pi Pico | KiCad `kicad-packages3D` | CC-BY-SA 4.0 with an exception for designs made with it; the collection itself stays under that licence | Pico: 13 pieces, opens |
| 3D parts: boards, sensors, servos, motors, breadboard | `Adafruit_CAD_Parts` | MIT | controller 65 pieces, motion sensor 41, servo 7, all open |
| STEP files to GLB | `cascadio` | MIT | 0.3 s a board or less |
| Circuits | `ngspice`, as a library | mixed, mostly modified BSD; read `COPYING` first | 300 changed circuits, 0.29 ms each, the slowest 0.41 |
| Code on a chip | Wokwi `avr8js` (Arduino Uno), `rp2040js` (Pico) | MIT | not tried; both are JavaScript |
| Robots: joints, motors, loads | `mujoco` | Apache-2.0 | a two-motor arm, 4 s of motion in 0.007 s |
| A real arm to copy | `SO-ARM100` | Apache-2.0 | not tried |

Not to be used in the code: PySpice and InSpice (GPL-3.0); ngspice is called directly.

Three small circuits, ideal parts with typical values chosen by hand, so the size of the numbers counts and not the decimals:

- LED with 220 ohm on 5 V: 15 mA. Without the resistor: about 1 A, some fifty times what a small LED is made for. Backwards: nothing.
- 5 V from a pin with 25 ohm inside into an input of a 3.3 V chip: about 32 mA through the chip's protection, the pin at 4.2 V.
  Through 10 kilohm: 0.1 mA. It may kill the pin at once, later, or not; the data sheet's limit is what to hold it against.
- A 5 V supply with its ends joined: about 16 A, held back only by what is inside it.

The converted boards were drawn by the workshop as it is, in 5 to 8 ms a picture.

## What no package gives

- Which place on a 3D part is which pin, what it may carry and what it does. KiCad's symbols and footprints have the names and
  positions for most parts; limits come from the data sheets, entered part by part, with the source kept.
- Consequences to see and hear: an LED's light by its current, heat, smoke, a pin that is dead until the part is changed.
- The hands. Pins are 2.54 mm apart; a still hand is drawn to about 1.3 mm and a slow one to 3.6. So: zoom to the place, the
  wire's end jumps to the nearest free pin, the pin says its name before he lets go, and a wire can be asked for by voice.

## The order proposed

1. **The first bench.** Battery, breadboard, resistor, LED, button, wires. Switch it on; a missing resistor, a wrong way round and
   a short have their consequences. "What if" and "give me another way", with Ruby. Done when he can wire it in the air without
   fighting the hands, and say why the resistor is there.
2. **The wrist sensor.** Controller and motion sensor, four wires, 3.3 against 5 V, then the program. Bought and built for real, and
   the real one compared with this one.
3. **Things that move.** A transistor switching a motor, a servo, what a motor asks of a battery.
4. **A robot.** Joints, loads and motors that are too weak, in MuJoCo; then an arm.
5. **Inside a chip.** A transistor, gates made of them, an adder, a small processor: seen and wired, level by level. This teaches
   how a chip works. Making one that could be manufactured is another trade.

Each step is used by him before the next is begun.

## The first bench, as built

`circuit.py` (the simulator, and heat), `circuit_parts.py` (what there is and its shape), `circuit_shop.py` (hands and requests),
`circuit_words.py` (sentences) and `circuit_view.py` (the dots, light and smoke).

- **Hands.** The board is drawn 4.7 times as large as life, so holes are 12 mm apart. A leg goes to the hole it is *seen* over, so how
  far the hand is from the screen does not matter. With made-up hands that shake by 3.6 mm, as a slow one was measured to, at least 38 of
  40 wires went into the hole meant. His own hands have not been measured on it.
- **Physics.** Checked against Ohm's law by hand: 470 ohm gives 15.3 mA. 0.09 ms a circuit, 0.5 at worst in 5,000. A bare LED goes in
  under a tenth of a second, a 100 ohm resistor across the battery in about 22 s. The heat figures are typical values, not measured.
- **Ruby.** 16 sentences as a beginner would say them, typed, with the live model: none was misunderstood. What she said of volts and
  amps came from the simulator, which had tried one change at a time for her beforehand (`what_if`). How she sounds was not part of it.
- **Learner and expert** (owner, 17 December 2026). `circuit_lesson.py` is the first lesson, 18 steps. A step is done when the
  simulator's circuit shows it, however he got there, and comes back if it stops being true. He guesses before he switches on, burns
  an LED on purpose, mends it, and then builds alone with no help shown. `circuit_panel.py` is the card: the lesson, or the
  instruments. The whole lesson was done by made-up hands in the tests; no beginner has tried it yet.
- **Every part, a lesson** (owner, 18 December 2026: learner mode is for learning every component, the science behind it and
  what happens when they are joined; expert mode is Ruby as a partner, with all the freedom). `circuit_lesson.py` is now the
  engine and `circuit_courses.py` the 18 lessons: the meter, switches, the dial, diodes, the capacitor, sensors, transistors,
  motors and the mosfet, the buzzer and relay, power, the 555, the op amp, logic, the flip-flop, counting, the Arduino and the
  robot parts. A step lists its joins, checked on the simulator's nets either way round; "do this step for me" makes one join
  at a time. Every number said is the simulator's. Each lesson's parts are laid beside the board (`kit_places`), and the
  lessons done are kept in `projects/lessons.json`. `tests/test_lessons.py` walks all 18 to their end. Not yet proven: his
  hands and voice on them, and one thing the simulator lacks: a transistor's base is not burnt by too much current, so that
  lesson only explains it.
- **The look** (owner, 17 December 2026: "realistic and simple"; it should be like a person really building). Before it, a night
  lab with a photo behind and hands drawn as light were tried, and he turned both down. Now `workshop_view.py` draws a table
  in daylight, with no photo: a cutting mat with real centimetres, a white breadboard, and parts that lie on the mat and stand up
  when they are taken. A hand takes a part where it is seen to lie. What is drawn over it is only what helps him build: the
  card, a ring at the hole, the names of the parts, and the current as small dots in the lesson or when the board is looked into.

## The library, and what can be done with it (17 December 2026)

He asked to "complete the component library, and everything", to export it all as a reference, to keep it ready for an AI that guides and
designs, and to be told what is missing against real electronics and robotics.

- **Parts.** `circuit_library.py`: 53 in five drawers, any resistor or capacitor value, as many of each as the board holds. Each
  works in the simulator, has its real pins by number and a real part's name. The board is a half-size one with 400 holes and rails.
- **Time.** Capacitors, coils, motors and chips go on in steps of 2 ms or less. Checked: an RC charge within 0.1 % of the formula, a 555's
  period within 1 %, a motor's stall and free current, every gate's truth table. A 4000 chip's output gives 10 mA at most, as a
  real one about does. Not followed at normal speed: anything faster than about a hundredth of a second.
- **Hands.** The table lies still. It moved for 34 to 52% of the time in replays of five takes: a pinch that missed held
  the whole board, the board came nearer to a part that was brought, the head moved the view and a quick hand turned it.
  None of that is on the bench any more (`table_view.py`). Thumb and middle finger together, up or down, zoom at that
  hand whatever is under it; both hands pinched together zoom too, and put back what they took; zoomed in, a pinch on
  nothing slides the table. A hand goes by its direction alone, not its distance, so one camera does as well as two:
  a slow hand is then within 2.5 mm at 95% of the time (3.5 with distance), and 79 of 80 wires find their hole.
  More steadying on top found 78, so there is none.
- **Reach.** Each place of a hand is a place on the screen, the same for both hands, twice as far from the middle
  (`reach.py`). The first try went further the quicker the hand moved, with no place of its own: in five takes the two
  cursors were then on each other's side for 58% of the time, and the tracker had mixed the hands up 0 times. Now 0%.
  Each cursor has its hand's letter, L or R.
- **Ruby designs.** Typed, with the live model: "I want an LED that blinks about once a second" became a 555 circuit she worked out, wired
  and switched on, and "twice as fast" the right smaller capacitor. First tries found two faults of ours: only four things were
  taken in one sentence, and "47k resistor 2" was taken for the first one. She is now told how often an LED really blinks, as
  the simulator counts it, so she need not guess. Two runs after the repair worked; that is not a measured success rate.
- **Speed.** 15 ms a picture with a running 555 and the box; 101 pictures a second in the whole program on his recorded hands,
  with the lesson and the engine.
- **Not tried:** his own hands or voice on any of this; a build made for real from an export; KiCad opening `circuit.net`.

## Storage, modules and projects (17 December 2026)

He asked for "a layer where I am not just making one component work": build a thing, store it, take it out again, plug several
together into one piece of equipment, and combine projects "just like how Iron Man does".

- **Component, module, project.** `circuit_module.py`: a module is what he built, as one small board with named pins. What was joined
  to the battery becomes plus and minus; a *connector* with a label becomes a pin; some parts can be stored alone, with a pin
  wherever they were cut off. A module can have modules in it.
- **Nothing is faked.** The simulator is given every part inside every module (`expand`). A lamp stored and used again takes
  the same current as the loose one, to five places; two blinkers each keep their own time; what burns inside is named.
- **One of each in storage, linked.** Opened, changed and stored again, it is changed in every project that has it. The version
  before is kept (`projects/storage/NAME/before`). A pin that another project may need cannot be lost by that.
- **Projects** (`circuit_desk.py`) can lie in spaces, `projects/robots/arm`, and an open one is kept by itself. A whole project goes into
  another as a module; parts are taken out of one by name. The Projects button shows them, each with the modules it has.
- **Export** writes the circuit with everything in the modules as one, so the KiCad netlist is of one board.
- **Checked** with typed sentences and made-up hands, and 80 random sessions without a stop. Not by him yet.
- **Not there:** motors stay outside a module, as their body does, and get pins; 16 pins at most; only a module's first button or switch
  is worked by hand, the rest by name; no way yet to delete from the bench (the folders can be).

## The programmable board (17 December 2026)

Number 1 of the list below, the first half of it: an Arduino Nano.

- **The program is real.** `arduino-cli` makes it with the compiler that a real Arduino uses (0.3 s each, some seconds the first time),
  and `avr8js` runs the machine code on a simulated ATmega328P, five times faster than real time here. Both are on this Mac.
- **The circuit is real to it.** Each step of 2 ms, the volts at its pins go in, and how the pins are goes back to ngspice. Its pins
  have 25 ohms, its pull-ups 35k, its regulator needs about 6 volts. Below 2.7 volts it stops, and starts again from the beginning.
- **Measured:** a dial at 75 percent dims an LED to 25 percent of its current, within 3; a light sensor and a 10k resistor read 512
  of 1023, as they should; about 4 ms of a picture.
- **PWM** is followed as whole steps that are on as often as the pin is. Right for lamps, motors and averages; not for
  the ripple after a filter. An edge can come 2 ms late to the circuit. Inside the chip times are exact.
- **What breaks:** 9 V on a pin destroys it. More than 40 mA is said and not burnt: how long a real one lasts is not known.
- **Programs** are kept with the project, in a module, and exported as `.ino`. A program is refused when it names a file of the Mac:
  the compiler would read it.
- **Ruby writes programs** too. Her code goes only on the simulated chip. For that, the program that is on the board and the last lines
  it wrote go to OpenAI with the rest of the circuit.
- **Not there:** libraries other than Servo, I2C and SPI parts, the Pico, two boards that talk by serial.

**Licences** of what was looked at (17 December 2026):

| For | Use | Not inside ours |
|---|---|---|
| Chips that run code | `avr8js` (MIT, in `third_party/`), `rp2040js` (MIT) for the Pico | simavr (GPL), Velxio (AGPL) |
| Making programs | `arduino-cli`, as a program of its own (GPL) | |
| Chips from gates, up to a processor | `amaranth` (BSD), `yosys` (ISC), `digitaljs` (BSD) | hneemann/Digital, Icarus Verilog (GPL) |
| The robot's body | MuJoCo (Apache), SO-ARM100 arm (Apache) | |
| Boards to have made | `atopile`, `tscircuit`, `skidl` (MIT), KiCad beside us | |
| A chip of his own, made for real | Tiny Tapeout's tools (Apache) | |

**The way on**, each a thing that can be built and tried:

1. *Moves and sees*: servo, distance sensor, motor driver, AA and USB power. **Done, see below.**
2. *A robot*: two wheels in MuJoCo, run by the same program, that avoids a wall. **Done, see "The robot".**
3. *Into the chip*: an adder from his own gates, a memory, then a small processor, opened up from a module down to one transistor.
4. *For real*: a schematic, a circuit board, and the first one built from the export.

## Moves and sees (17 December 2026)

Servo (SG90), distance sensor (HC-SR04), motor driver (L293D), four AA cells and 5 V USB power. All numbers are typical ones from what
such parts are known to do, not measured on his own parts.

- **Short pulses.** A servo's pulse and a sensor's echo are millionths of a second, and the circuit goes on in steps of 2 ms. So the
  simulated chip times them itself, and they are heard only where wires really join the pins. A long wire or a weak pulse does not spoil
  them, as it could on a real bench.
- **Servo:** 100 degrees a second for each volt, 10 mA standing, about 0.3 A turning, 0.7 A held still. Over 6.5 V destroys it. It has no
  load on its arm yet.
- **Distance sensor:** sees a wall at 100 cm, what he says is there, or an open hand in front of it: then it is the hand's distance over
  his table on the screen, up to 30 cm. Its beam is straight and has no false echoes.
- **Motor driver:** keeps about two volts for itself, so 6 V give a motor 3.6. Over 1.2 A it is said, and a good deal more destroys it.
- **More than one supply:** volts are counted from the first one that is plugged in. If their minuses are not joined, it says so.
- **Room on the board:** when a strip has one hole left, Ruby's wiring leads it on to an empty one.
- **Tried with her real model:** "build me a barrier that lifts when something comes closer than fifteen centimetres" was wired, programmed
  and worked, in one answer.

## The robot

Built on 18 December 2026. `robot_body.py` is the robot and its room in MuJoCo (`mujoco-core`, Apache-2.0: the physics without
its viewer, and it needs only numpy). `robot_floor.py` is how the room is seen and worked by hand. `builds/robot/` is the one that
comes ready, wired by the same sentences he would say.

- **One loop.** The simulator says how much current is in each motor. That, times the motor's constant and its gears (48 to 1, a
  quarter lost in them), turns the wheels. How fast the wheels turn goes back as the motor's own voltage. A robot that
  pushes against a wall therefore draws more, with no rule that says so.
- **It stops as they do**, within 4 cm of the current being cut: the motor has a rotor's inertia here, and not that of the fan it has
  on the table.
- **What it sees.** Nine rays over 24 degrees; the nearest hit is the echo that the program on the chip times.
- **Measured here**, simulated: about 20 cm a second on four AA cells through the L293D; five minutes with "avoid" in the empty room without
  touching a wall; "keep away" stays at 24 to 27 cm; "square" turns its corners to within about 10 degrees of 90. In the maze it gets about, with about ten bumps
  in two minutes: one sensor ahead does not see what is beside or behind it.
- **Not like a real one:** weights, friction and gear losses are typical values, not measured on one. Both motors are exactly alike, so it
  drives straighter than a real one does. The echo always comes back, also off a wall at a slant, where a real sensor misses it.
  The batteries do not run down. It carries one board, whatever is on it weighs the same, and there is one body.

## Against real electronics and robotics: what is missing

In the order in which it holds him back. The first four are what stands between this bench and a robot.

| | Missing | Why it matters | With |
|---|---|---|---|
| 1 | **A programmable board** (Arduino, then Pico), its code and its serial monitor | Nearly every robot is sensors, a program and motors. Today's bench has no program | `avr8js`, `rp2040js` (MIT) |
| 2 | **Real power**: 5 V USB, AA and lithium packs with their inner resistance and charge, a bench supply with a current limit | Most first robots fail here: motors pull the supply down and the board restarts. There is only one 9 V battery now | ngspice |
| 3 | **Motors as robots use them**: driver (H-bridge), gear motor, servo, stepper, encoder | One plain motor that turns one way cannot steer, hold a place or know where it is | ngspice and MuJoCo |
| 4 | **The body**: wheels, frame, joints, gears, weight, friction, and a motor too weak for them | This is the robot. The circuit and the body must run in the same time | MuJoCo (tried) |
| 5 | **Sensors that talk in data**: distance, motion (IMU), line, I2C, SPI, 3.3 against 5 V | Robots sense with these. A wrong level here damages real boards | with 1 |
| 6 | **Control**: PID, filtering, states | What makes a robot balance, follow a line and stop in the right place | with 1, 3, 4 |
| 7 | **An oscilloscope and a logic analyser** | The meter's line is too slow for motor drive signals and data | ngspice |
| 8 | **Faults to find**: loose wires, a bad part, tolerance, noise | Real work is mostly finding out why it does not work. Everything here is perfect until it burns | ours |
| 9 | **The way to a real product**: a schematic drawing, a circuit board layout, soldering points, limits from data sheets | A breadboard is where a design starts. The export to KiCad begins this | KiCad |
| 10 | **Making the body**: our own parts, 3D printing files | The bench exports how it looks, not parts to make | later |

Also not here: radio (Wi-Fi, Bluetooth), mains voltage, high frequencies, cameras on the robot. Mains is better left out than half right.

**Proposed next:** 1 and 2 together with a servo and a distance sensor. That is the smallest thing that behaves like a robot: it
sees something and moves. Then 3 and 4 as a two-wheeled robot that avoids a wall, with the same program on the bench
and on the real one. The export must then also hold the program, and it is done when the real one, built from it, does the same.

**For the AI:** Ruby is told the whole circuit, what each part does and what the simulator says, and can do all that he can.
What she lacks is trying several designs by herself and comparing them before she proposes one, and data sheets to look things up in.
