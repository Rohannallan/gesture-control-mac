"""What a sentence asks of the electronics bench: "connect the battery's plus to the resistor", "flip the LED",
"switch it on".

Plain requests only, worked out on the Mac. The view of the board ("make it bigger", "undo") is asked for as with any
model, in workshop_words.py, and what neither knows goes to Ruby's conversation model.
"""

import re

from gesture_control.circuit_library import DRAWERS, KINDS, WIRES, kind_of, resistor
from gesture_control.circuit_parts import BOARD

_NUMBER = r"\d+(?:\.\d+)?"
_SAME = (  # what is heard -> what it is called here
    (r"\bl\.? ?e\.? ?d\.?\b|\blead light\b", "led"),
    (r"(?<!let)['’]s\b", ""),
    (r"(\d),(?=\d{3}\b)", r"\1"),
    (r"\b(?:four seventy|four hundred (?:and )?seventy|470)(?: ohms?)?\b", "470 ohm"),
    (r"\b(?:a hundred|one hundred|100) ohms?\b|\b(?:a hundred|one hundred|100)(?= (?:one|resistor)\b|$)", "100 ohm"),
    (r"\b(?:arduino(?: (?:nano|uno|board|chip))?|nano|micro ?controller|programmable (?:board|chip|computer))\b",
     "arduino nano"),
    (r"\b(?:(?:4|four) ?(?:x )?)?(?:aa|a a|double a)(?: batter(?:y|ies)| cells?)?(?: (?:pack|holder|box|case))?\b"
     r"|\bbattery (?:pack|holder|box)\b", "aa pack"),
    (r"\b(?:5 ?v(?:olts?)? )?usb(?: (?:power|supply|charger|port|plug|cable|lead))*\b|\bphone charger\b", "usb power"),
    (r"\b(?:micro )?servo(?: ?motor)?\b", "servo"),
    (r"\b(?:ultra ?sonic|sonar|ultrasound)(?: (?:distance )?(?:sensor|module))?\b|\bh ?c ?s ?r ?0?4\b|"
     r"\b(?:range|proximity) ?(?:sensor|finder)\b", "distance sensor"),
    (r"\b(?:h ?bridge|l ?293 ?d?|(?:motor )?driver)(?: (?:chip|board))?\b", "motor driver"),
    (r"\b(in|out)put (\d)\b", r"\1 \2"),
    (r"\b(in|out|enable)(?:put)? (one|two|three|four)\b", lambda found: f"{found[1]} {_COUNT[found[2]]}"),
    (r"\btrigger\b", "trig"),
    (r"\banalog(?: pin| input)? (\d)\b|\ba (?:zero|oh)\b", lambda found: f"a{found[1] or 0}"),
    (r"\bdigital(?: pin)? (\d+)\b", r"d\1"),
    (r"\bpin ([ad]\d+|\dv\d?|vin)\b|\b([ad]\d+|\dv\d?|vin) pin\b", lambda found: found[1] or found[2]),
    (r"\b(?:5|five) ?v(?:olts?)?(?: pin)?\b", "5v"),
    (r"\b(?:ten k|ten kilo|ten thousand)\b", "10k"),
    (rf"\b({_NUMBER}) ?(?:k|kilo)(?: ?ohms?)?\b", r"\1k"),
    (r"\b(\d+)k(\d)\b", r"\1.\2k"),
    (rf"\b({_NUMBER}) ?(?:m|meg|mega)(?: ?ohms?)?\b", r"\1m"),
    (rf"\b({_NUMBER}) ?(?:micro ?farads?|microfarads?|uf|mike)\b", r"\1 uf"),
    (rf"\b({_NUMBER}) ?(?:nano ?farads?|nanofarads?|nf)\b", r"\1 nf"),
    (r"\b(?:plus|positive|red) (?:rail|line)\b", "plus rail"),
    (r"\b(?:minus|negative|ground|black|blue) (?:rail|line)\b", "minus rail"),
    (r"\b(?:positive|plus side|plus lead|red lead)\b", "plus"),
    (r"\b(?:negative|minus side|minus lead|black lead)\b", "minus"),
    (rf"\b({_NUMBER}(?: ohm|k|m)) one\b", r"\1"),
    (rf"\b({_NUMBER}(?: ohm|k|m))\b(?! resistor)", r"\1 resistor"),
    (rf"\b({_NUMBER} (?:uf|nf))\b(?! capacitor)(?: cap\b)?", r"\1 capacitor"),
    (r"\bphoto ?(?:resistor|cell)\b|\bl ?d ?r\b|\blight dependent resistor\b", "light sensor"),
    (r"\bthermistor\b|\b(?:heat|warmth|temp) sensor\b", "temperature sensor"),
    (r"\blight\b(?! sensor)", "led"),
    (r"\b(?:potentiometer|pot|knob)\b", "dial"),
    (r"\b(?:push ?)button\b", "button"),
    (r"\b(?:multi ?meter|volt ?meter)\b", "meter"),
    (r"\bvoltage regulator\b", "regulator"),
    (r"\b(?:ne ?)?(?:555|triple five|five five five|five fifty five)(?: (?:timer|chip))*\b|\btimer(?! chip)\b",
     "timer chip"),
    (r"\b(?:operational amplifier|opamp|amplifier)\b", "op amp"),
    (r"\bn ?p ?n\b(?: transistor)?", "npn transistor"),
    (r"\bp ?n ?p\b(?: transistor)?", "pnp transistor"),
    (r"\bmos ?fet(?: transistor)?\b", "mosfet"),
    (r"\b(nand|nor|xor|and|or|not) (?:gate|gates)\b", r"\1 chip"),
    (r"\binverter\b", "not chip"),
    (r"\bflip ?flop\b(?! chip)", "flip flop chip"),
    (r"\b(?:decade )?counter\b(?! chip)", "counter chip"),
    (r"\b(?:seven|7) segment(?: display)?\b|\b(?<!number )display\b", "number display"),
    (r"\binductor\b", "coil"),
    (r"\blong (?:side|lead|pin)\b", "long leg"),
    (r"\bshort (?:side|lead|pin)\b", "short leg"),
    (r"\b(?:bread ?)?board\b", BOARD),
    (r"\b(?:robot (?:car|rover|buggy)|rover|buggy|toy car|car)\b", "robot"),
)
_FILLER = re.compile(
    r"\b(?:the|a|an|please|can you|could you|would you|now|just|my|me|one of|okay|ok|so|then|first|up)\b"
)
_FIXED = "|".join(sorted((re.escape(name) for name in KINDS if not name.endswith((" led", " wire"))),
                         key=len, reverse=True))
_KIND = (rf"(?:(?:red|green|yellow|blue|white) )?led|(?:{_NUMBER}(?: ohm|k|m) )?resistor|"
         rf"(?:{_NUMBER} (?:uf|nf) )?capacitor|"
         rf"(?:(?:{'|'.join(WIRES)}) )?wire|{_FIXED}|diode|transistor|module\d+")  # module0: see _known
# The ends that a sentence can name without doubt. Any pin has its number too.
_ENDS = {end for kind in KINDS.values() for end in kind.device.ends
         if len(end) > 2 and end not in ("out", "dot", "common", "supply", "ground")}
_END = "|".join(["left leg", "right leg", r"pin \d+", r"[ad]\d+", "5v", "ground", "supply", "common",
                 *sorted(map(re.escape, _ENDS), key=len, reverse=True)])
_COPY = r"(?: \d+\b(?! (?:ohm|uf|nf)\b))?"  # "red led 2", and not "timer chip, 47 ohm resistor"
_ONE = rf"(?:{_KIND}){_COPY}(?: (?:in|inside) module\d+{_COPY})?"
_THING = (rf"(?:plus rail|minus rail|(?:{_END}) (?:end )?(?:of |on |from )?(?:{_ONE})|(?:{_ONE})(?: (?:{_END}))?|"
          rf"plus|minus|ground|{BOARD})")
_THESE = rf"({_THING}(?: (?:and )?{_THING})*)"
_IT = r"(?:it|this|that|this one|that one)"
_ORDER = {"second": "2", "third": "3", "fourth": "4", "fifth": "5", "other": "2"}
_COUNT = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
          "ten": "10", "fifteen": "15", "twenty": "20"}
_SHARES = {"all way": "100", "full": "100", "maximum": "100", "max": "100", "all way down": "0", "zero": "0",
           "minimum": "0", "all way to zero": "0", "halfway": "50", "half "
           "way": "50", "half": "50", "middle": "50", "down": "down", "": "up"}
_DRAWER_WORDS = (r"basics|leds?|wires?", r"resistors?", r"capacitors?|sensors?|diodes?|store|stores|sense",
                 r"switch(?:es|ing)?|power|transistors?|timers?|switch and power", r"logic|gates?|chips?|displays?",
                 r"robots?|robotics|robot parts?|moving parts?|supplies")
_SECONDS = r"(\d+|one|two|three|four|five|six|seven|eight|ten|fifteen|twenty)"
_NANO = r"(arduino nano(?: \d+)?)"
_PROGRAM = r"(?:program|code|sketch)"
_SERIAL = r"(?:serial(?: monitor| port| output)?)"
_ON_ROBOT = r"(?:it|robot|everything|circuit|all|breadboard)"
_WAYS = [
    (re.compile(way), command)
    for way, command in (
        (r"(?:build|make|give|get|bring|i want|i need|show|open|load)(?: (?:ready|ready made|whole|complete|working"
         r"|finished|wired|example|two wheeled|2 wheeled|wheeled))+ robot|(?:build|make|give|get|bring|i want) robot",
         "ready robot"),
        (rf"(?:put|set|place|mount) {_ON_ROBOT} (?:on|onto) (?:wheels|robot|floor|its wheels|ground)(?: down)?"
         rf"|(?:(?:show|see|look at|go to|open)(?: to)? )?(?:robot|floor|room|robot room)"
         rf"|let {_ON_ROBOT} (?:drive|go|run)|drive {_ON_ROBOT}|(?:put|set) {_ON_ROBOT} down", "floor"),
        (rf"(?:(?:go|take {_ON_ROBOT}|bring {_ON_ROBOT}|put {_ON_ROBOT}) )?back (?:to|on|onto) (?:table|bench)"
         rf"|(?:show|go to|see|open) (?:table|bench)|put {_ON_ROBOT} (?:on|onto) (?:table|bench)"
         rf"|pick {_ON_ROBOT}", "table"),
        (r"(?:follow|ride|chase|stay with|stay behind|go with|go along with|ride with|ride along with|ride on)"
         r"(?: (?:robot|it|along))?|follow along", "follow"),
        (r"(?:show |see )?whole (?:room|floor)|stop following(?: (?:robot|it))?", "everything"),
        (r"(?:put|add|place|set|drop|give|bring)(?: (?:in|down))?(?: (?:another|new|one more|cardboard))*"
         r" (?:box|wall|obstacle)(?: down)?(?: (?:in room|on floor|in|there|in (?:its|robot s?|his) way"
         r"|in front of (?:it|robot)|before (?:it|robot)))?|another (?:box|obstacle)", "box"),
        (r"(?:clear|empty|tidy) (?:room|floor|boxes)|(?:take|put|clear|remove)(?: all)? (?:boxes|maze|obstacles)"
         r"(?: (?:away|out|off))?|remove (?:box|boxes|maze|obstacles)|no boxes", "no boxes"),
        (r"(?:(?:make|build|set|give|show|put in|lay out|lay) )?(?:another )?(?:maze|obstacle course)", "maze"),
        (r"(?:put|take|send|bring|move) robot(?: back)?(?: (?:to|at|on))?(?: its)? (?:start|beginning|start line|home)"
         r"|robot (?:back )?(?:to )?(?:its )?(?:start|home)", "start line"),
        (rf"(?:load|upload|flash|install|send|put|run) (?:.+ )?{_PROGRAM}(?: .+)? (?:on|onto|into|to|in) {_NANO}"
         rf"|(?:load|upload|flash|install) .+ (?:on|onto|into|to|in) {_NANO}|program {_NANO}(?: (?:with|to|as) .+)?",
         "program"),
        (rf"(?:edit|change|write|open)(?: own| new)? {_PROGRAM}(?: (?:of|on|for|in) {_NANO})?|(?:edit|change) {_NANO}"
         rf" {_PROGRAM}", "edit program"),
        (rf"(?:(?:what|which|list|show)(?: other)? )?(?:{_PROGRAM}s|examples)(?: (?:are there|do i have|are in here))?",
         "programs"),
        (rf"(?:(?:show|see|look at|read) )?(?:{_PROGRAM}|{_SERIAL}|{_PROGRAM} and {_SERIAL})"
         rf"(?: (?:of|on|for|from|in) {_NANO})?|(?:show|see) {_NANO} (?:{_PROGRAM}|{_SERIAL})", "code"),
        (rf"(?:reset|restart|reboot|start) (?:program (?:on|of) )?{_NANO}(?: (?:again|over))?"
         rf"|(?:reset|restart) {_PROGRAM}",
         "restart"),
        (rf"(?:close|hide|put away) (?:{_PROGRAM}|{_SERIAL})", "no code"),
        (r"(?:slow motion|slow (?:time|it|everything)(?: down)?|slow down(?: time)?|slower)", "slow"),
        (r"(?:pause|freeze|stop)(?: time)|pause|freeze(?: it)?", "pause"),
        (r"(?:normal|full|real) (?:speed|time)|resume|play|unfreeze|unpause|speed(?: it)?|real time", "normal speed"),
        (rf"rewind(?: (?:by |last )?{_SECONDS} seconds?)?|(?:go )?back {_SECONDS} seconds?|go back in time", "rewind"),
        (r"(?:store|shelve)(?: (?:it|this|that|everything|all|circuit|build|project))*(?: (?:in|into|to) storage)?"
         r"(?: (?:as|called|named) .+)?|(?:pack|keep|put)(?: (?:it|this|that|everything|all|circuit|build))+"
         r"(?: (?:in|into|to) storage(?: (?:as|called|named) .+)?| (?:as|called|named) .+)"
         r"|(?:make|turn)(?: (?:it|this|circuit|everything))*(?: into)? (?:module|block|building block|component)"
         r"(?: (?:as|called|named) .+)?", "store"),
        (rf"(?:store|shelve|pack|put|make) {_THESE}(?: (?:in|into) (?:storage|module))? (?:as|called|named) .+",
         "store"),
        (r"(?:(?:open|show|go to|look in|look into|list)(?: to)? )?(?:what is in )?(?:storage|storage drawer|modules)"
         r"(?: do i have)?|what(?: modules)? do i have(?: in storage)?|what(?: is)? in storage",
         f"drawer {len(DRAWERS)}"),
        (r"(?:open|edit|change|work on|improve|fix) (module\d+)(?: up)?", "edit module"),
        (r"(?:what|which|where)(?: projects?)?(?: is| are| do i)? uses? (module\d+)(?: used)?"
         r"|where is (module\d+) used",
         "used in"),
        (r"(?:(?:start|create|make|begin|open) )?new project(?: .+)?|(?:start|create|begin) project .+", "new project"),
        (r"(?:move|put) (?:it |this )?project (?:to|into|in) .+|(?:move) (?:it|this) (?:to|into) .+ space",
         "move project"),
        (r"(?:add|bring in|bring|combine(?: (?:it|this))? with|merge(?: (?:it|this))? with|plug in|import)"
         r"(?: whole)? project .+", "add project"),
        (rf"(?:take|get|grab|import|copy|bring|borrow|use) {_THESE} (?:from|out of) .+", "take from"),
        (r"(?:label|name|call|mark) (connector(?: \d+)?) .+", "label"),
        (rf"bring out ({_THING}) .+|bring ({_THING}) out .+", "bring out"),
        (r"save(?: (?:it|this|project|build|circuit|this project|this build))*(?: (?:as|called|under) (.+))?", "save"),
        (r"(?:open|load|bring back|go to|switch to|go back to) (?:project|build|saved project) (?:called )?(.+)"
         r"|(?:open|load) (last build)",
         "open project"),
        (r"(?:show|list|what are|which)?(?: saved)? ?(?:projects|builds)(?: do i have| have i saved| are there)?"
         r"|what have i (?:saved|built)", "projects"),
        (r"export(?: (?:it|this|everything|project|build|circuit|this project|as reference|for real))*"
         r"|(?:make|give|write|get)(?: (?:parts list|shopping list|build guide|reference))+", "export"),
        *((rf"(?:(?:open|show|go to|pull|get)(?: (?:out|to))? )?(?:drawer (?:with|of|for) )?(?:{words})(?: drawer)?"
           if i != 0 else rf"(?:open|show|go to)(?: to)? (?:{words})(?: drawer)", f"drawer {i}")
          for i, words in enumerate(_DRAWER_WORDS)),
        (rf"(?:measure|read|check)(?: (?:volts?|voltage))?(?: (?:across|on|over|of|between|at|from))? ({_THING})"
         rf"(?: (?:and|to) ({_THING}))?", "measure"),
        (rf"(?:set|switch|change|put|turn)?(?: ?(?:{_ONE}))? ?(?:to )?(?:measure "
        rf")?(volts|voltage|amps|current|ohms|resistance)",
         "meter"),
        (rf"(?:turn|set|put|move)(?: ({_THING}))?(?: ?to)? (\d+) ?percent", "dial"),
        (rf"(?:turn|set|put) (dial(?: \d+)?)(?: ?to)? ?({'|'.join(filter(None, _SHARES))}|)(?: way)?", "dial"),
        (r"(?:hold|keep)(?: down)? ((?:button|motor|servo)(?: \d+)?(?: in module\d+(?: \d+)?)?)"
         r"(?: (?:down|still|pressed))?",
         "hold"),
        (rf"(?:let go of|release|free) ({_THING})", "let go"),
        (rf"(?:put|hold|place|move|set|is)(?: (?:something|hand|hands|object|wall|box|it|thing|obstacle|distance))*"
         rf"(?: to| at)? {_SECONDS} ?(?:cm|centimet(?:er|re)s?)(?: away)?"
         rf"(?: (?:from|before|in front of|of|on) (distance sensor(?: \d+)?))?", "far"),
        (r"(?:take|move|pull)(?: (?:something|hand|object|wall|box|thing|obstacle))"
         r" away"
         r"(?: from (distance sensor(?: \d+)?))?|(?:put )?nothing (?:before|in front of) (distance sensor(?: \d+)?)",
         "clear"),
        (rf"(?:uncover|light) ({_THING})|(?:take|lift) hand off (light sensor(?: \d+)?)|make it light|lights "
        rf"on", "uncover"),
        (rf"(?:cover|shade|darken|block) ({_THING})|make it dark|lights off", "cover"),
        (rf"(?:warm|heat) ({_THING})|make it (?:warm|hot)|warm it|heat it", "warm"),
        (rf"cool(?: down)? ({_THING})(?: down)?|cool it(?: down)?|make it cool", "cool"),
        (rf"(?:put away|throw away|bin|delete) ({_THING}|{_IT})|(?:put|throw) ({_THING}|{_IT}) (?:away|back in "
        rf"box)", "away"),
        (r"next(?: step)?|go on|continue|carry on|got it|i understand|i am ready|i m ready|ready", "next"),
        (r"go back(?: a step| to last step)?|step back|previous(?: step)?|last step", "back"),
        (r"do (?:it|this|that|this one|this step|this bit|that one)(?: for)?|show how(?: to do it)?", "help"),
        (r"say (?:that|it) again|repeat(?: that| it)?|again|why|why is that|why do i need (?:it|that|this)", "again"),
        (r"(?:(?:show|list|see|open)(?: all)? )?lessons(?: list)?"
         r"|(?:choose|pick|change)(?: (?:another|other|different))? lesson|(?:another|other|different) lesson"
         r"|what lessons(?: are there| do you have| do i have| are)?"
         r"|which lessons(?: are there)?", "lessons"),
        (
            r"(?:(?:go to|switch to|turn on|open) )?(?:expert|expertise|free|pro) ?mode"
            r"|(?:skip|end|stop|close|leave) lesson",
            "expert",
        ),
        (
            r"(?:(?:start|begin|open|go to|switch to|back to|turn on|restart|do) )?"
            r"(?:(?:learner|learning|lesson|guided|beginner) ?mode|lesson)|(?:next|new|first) lesson|teach|guide",
            "lesson",
        ),
        (r"(?:(?:start|begin|open|go to|switch to|back to|do|take|try|play) )?lesson (?:number )?(.+)"
         r"|(?:(?:start|begin|open|go to|do|take|try) )?(.+?) lesson"
         r"|(?:teach|i want to learn|learn|show how to use|show how)(?: about| how| to use| how to use)? (.+)",
         "lesson"),
        (
            rf"(?:turn on |turn off |show )?x ?ray(?: (?:on|off|vision|mode|{BOARD}))?"
            rf"|(?:look|show|see)(?: what is)? inside(?: of)?(?: {BOARD}| it)?|(?:open|close) {BOARD}",
            "inside",
        ),
        (
            r"(?:(?:answer|option|number|i think|i say|i think it is|it is|choose|pick) )?"
            r"(1|2|3|one|two|three|second|third)(?: one)?",
            "answer",
        ),
        (
            rf"(?:connect|join|wire|hook|link|attach|plug|put|run|take)(?: (?:it|from))? ({_THING}) (?:to"
            rf"|and|with|into|in|onto|on"
            rf"|next to) ({_THING})(?: together)?",
            "connect",
        ),
        (rf"({_THING}) (?:goes )?(?:to|into) ({_THING})", "connect"),
        (rf"(?:swap|replace|change|switch|exchange) ({_THING}) (?:for|with|to|by|and) ({_THING})", "swap"),
        (rf"(?:use|try|put in) ({_THING}) instead of ({_THING})", "swap"),
        (
            rf"(?:flip|reverse|turn round|turn around|rotate|swap round)(?: ({_THING})| {_IT})?(?: (?:round"
            rf"|around|over|the other"
            rf" way|other way)(?: round| around)?)?",
            "flip",
        ),
        (rf"turn ({_THING}) (?:round|around|the other way|other way)(?: round| around)?", "flip"),
        (rf"put ({_THING}) (?:in )?(?:the other way|other way|backwards|the wrong way)(?: round| around)?", "flip"),
        (rf"(?:replace|renew|fix) ({_THING})", "on"),
        (rf"(?:give|get|bring|i need|i want|grab|fetch)(?: (?:new|another|fresh|more))? ({_ONE})", "new"),
        (
            rf"(?:take|pull|lift|get) (?:(?:out|off|away) ({_THING})|({_THING}|{_IT}) (?:out|off|away))(?: of {BOARD})?"
            rf"|(?:remove|unplug|disconnect) ({_THING}|{_IT})",
            "off",
        ),
        (
            rf"(?:put|plug|place|add|push|stick|insert) (?:in )?(?:(?:another|new) )?({_THING}|{_IT})(?: "
            rf"(?:in|on|there|back"
            rf"|back in|in {BOARD}"
            rf"|on {BOARD}|into {BOARD}))?",
            "put",
        ),
        (
            r"(?:switch|turn|power) (?:(?:it|this|battery|power|circuit|everything) )?on|power on|(?:give"
            r"|apply) (?:it )?power"
            r"|switch on|turn on (?:battery|power|circuit)|switch on (?:battery|power|circuit|it)|run it|try it",
            "run",
        ),
        (
            r"(?:switch|turn|power|shut) (?:(?:it|this|battery|power|circuit|everything) )?(?:off|down)"
            r"|power off|cut power"
            r"|(?:switch|turn) off (?:battery|power|circuit|it)",
            "stop",
        ),
        (r"(?:flick|press|throw|push|slide|toggle|use|hit) ((?:switch|button|relay)(?: \d+)?(?: in module\d+(?: \d+)?)?"
         r"|module\d+(?: \d+)?)"
         r"|(?:close|open) (switch(?: \d+)?)", "throw"),
        (rf"(?:where is|find|which is|which one is|show me where) ({_THING})(?: is)?", "find"),
        (rf"(?:what is|what does|explain|describe|tell about|what are) ({_THING})s?(?: (?:do|for))?", "what"),
        (
            rf"(?:zoom|zoom in|zoom into|zoom in on|zoom in to|look at|show|go) (?:to |on |into "
            rf"|closer to )?({_THING})",
            "zoom",
        ),
        (
            r"(?:check|look at) (?:it|this|circuit|my circuit)|what next|what is next"
            r"|what do i do(?: next)?|what is wrong"
            r"|why does not it work|hint|give hint",
            "hint",
        ),
    )
]
_NUMBERS = {"one": "1", "two": "2", "second": "2", "three": "3", "third": "3"}
BENCH = "electronics bench"
_OPEN = re.compile(
    r"(?:open|show|start|load|bring|go to|let us do|let s do|lets do|let do|switch to|get)(?: me)? "
    r"(?:electronics|electronic bench|electronics bench|circuits?|breadboard|electronics workshop|circuit bench)"
)


def opens(text):
    """Whether a sentence asks for the electronics bench."""
    return _OPEN.fullmatch(_plain(text)) is not None


def named(modules):
    """{module: its pins} as names to pass on with those of the parts, for Ruby, who reads sentences elsewhere."""
    return tuple(f"{name}: {', '.join(pins)}" for name, pins in modules.items())


def stored(names):
    """The {module: its pins} that are among some names."""
    return {name: tuple(pins.split(", ")) for name, _, pins in (one.partition(": ") for one in names) if pins}


def _known(text, modules):
    """(the sentence with "module0" and "pin 2" for a module of his and its pin, {that: what it is called})."""
    said, names = text.lower(), {}
    for name in sorted(modules, key=len, reverse=True):
        stand_in = f"module{len(names)}"
        said, count = re.subn(rf"\b{r'[ -]'.join(name.split())}(?:s\b|\b)", stand_in, said)
        if not count:
            continue
        names[stand_in] = name
        pins = modules[name]
        for i in sorted(range(len(pins)), key=lambda i: -len(pins[i])):
            pin, what = re.escape(pins[i]), r"(?:pin|leg|lead|side|end|output|input)"
            said = re.sub(rf"\b{pin}(?: {what})? (?:of|on|from) (?:the |my )?({stand_in}(?: \d+)?)\b",
                          rf"pin {i + 1} of \1", said)
            said = re.sub(rf"\b({stand_in}(?: \d+)?)(?:['\u2019]s)? {pin}\b(?: {what}\b)?", rf"\1 pin {i + 1}", said)
    return said, names


def understood(text, modules):
    """(command, what or None) for a sentence that asks for one thing on the bench, or None: see _understood.
    `modules`: {the name of each that he has in storage: its pins}."""
    said, names = _known(text, modules)

    def by_name(found):
        name, pin = names.get(found[1], found[1]), int(found[3] or 0)
        pins = modules.get(name, ())
        return name + found[2] + ("" if not pin else f" {pins[pin - 1]}" if pin <= len(pins) else f" pin {pin}")

    def back(what):
        if isinstance(what, str):
            return re.sub(r"\b(module\d+)((?: \d+)?)(?: pin (\d+))?\b", by_name, what)
        return what if what is None else [back(one) for one in what]

    found = _understood(said)
    return found and (found[0], back(found[1]))


def _understood(text):
    """(command, what or None) for a sentence that asks for one thing on the bench, or None. `what`: a name, "red led
    long leg" for an end of one, a list of two, or for what can be set the thing and how."""
    said = _plain(text)
    for way, command in _WAYS:
        if (found := way.fullmatch(said)) is not None:
            groups = [group for group in found.groups() if group is not None]
            if command.startswith("drawer"):
                return "drawer", command.split()[1]
            if command in ("slow", "pause", "normal speed", "projects", "export", "lessons"):
                return command, None
            if command == "lesson":
                return command, _COUNT.get(groups[0], groups[0]) if groups else None
            if command == "rewind":
                return command, _COUNT.get(groups[0], groups[0]) if groups else None
            if command in _IN_HIS_WORDS:
                return _in_his_words(command, text, groups)
            if command in ("save", "open project"):
                called = way.fullmatch(_bare(text))  # what he calls it, in his own words
                return command, next(filter(None, called.groups()), None) if called else None
            if command == "answer":
                return command, _NUMBERS.get(groups[0], groups[0])
            if command == "meter":
                how = {"voltage": "volts", "current": "amps", "resistance": "ohms"}.get(groups[0], groups[0])
                return command, ["meter", how]
            if command in ("far", "clear"):
                cm = "away" if command == "clear" else _COUNT.get(groups[0], groups[0])
                return "far", [*(one for one in groups if one.startswith("distance")), cm]
            if command == "dial":
                name = _name(groups[0]) if len(groups) > 1 else "dial"
                return command, [name, _SHARES.get(groups[-1], groups[-1])]
            what = [_name(thing) for thing in groups if thing and not re.fullmatch(_IT, thing)]
            if not what and command in _OF_ONE_KIND:
                return command, _OF_ONE_KIND[command]
            if command == "connect" and BOARD == what[1]:
                return "put", what[0]
            if command in ("connect", "swap") or command == "measure" and len(what) > 1:
                return command, what
            return command, what[0] if what else None
    return None


# What he calls a thing is taken from the sentence as he said it: command -> where in it that is.
_IN_HIS_WORDS = {
    "store": r"(?:as|called|named) (.+?)(?: (?:in|into|to) storage)?",
    "new project": r"project(?: called| named)? (.+?)(?: (?:in|inside|under)(?: space)? (.+?)(?: space)?)?",
    "move project": r"(?:to|into|in)(?: space)? (.+?)(?: space)?",
    "add project": r"project(?: called)? (.+?)(?: (?:to|into|in|with) (?:it|this|this one|this project|here))?",
    "take from": r"(?:from|out of)(?: project)?(?: called)? (.+?)(?: project)?(?: as (.+))?",
    "program": r"(?:program .+ (?:with|to|as)|load|upload|flash|install|send|put|run)(?: (?:program|sketch))? (.+?)"
               r"(?: (?:program|sketch|code))?(?: (?:on|onto|into|to|in) (?:arduino|nano|micro ?controller)\b.*)?",
    "label": r"connector(?: \d+)?(?: as)? (.+)",
    "bring out": r"(?:as|called|named) (.+)",
}


def _in_his_words(command, text, groups):
    """(command, [the things named, what he calls it, and what else there is])."""
    said = re.sub(r"\b(?:ruby|the|a|an|my|please|now)\b", " ", re.sub(r"[^a-z0-9]+", " ", text.lower()))
    found = re.search(rf"\b{_IN_HIS_WORDS[command]}$", " ".join(said.split()))
    called = [None, None] if found is None else [*found.groups(), None][:2]
    if command == "program":
        return command, [groups[0], None if found is None else found[1]]
    things = [_name(one[0]) for one in re.finditer(_THING, groups[0])] if groups else []
    if command in ("label", "bring out"):
        return command, [things[0], called[0]]
    return command, {"store": [things, called[0]], "take from": [things, *called]}.get(command, called)


_OF_ONE_KIND = {"cover": "light sensor", "uncover": "light sensor", "warm": "temperature sensor",
                "cool": "temperature sensor"}


def _bare(text):
    said = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    return " ".join(_FILLER.sub(" ", re.sub(r"^\W*ruby\b", " ", said)).split())


def _plain(text):
    said = re.sub(r"[^a-z0-9'’., ]+", " ", text.lower())
    said = re.sub(r"^\W*ruby\b", " ", said)
    for heard, name in _SAME:
        said = re.sub(heard, name, said)
    said = re.sub(r"\.(?!\d)|[,']", " ", said)
    said = " ".join(_FILLER.sub(" ", said).split())
    said = re.sub(rf"\b({'|'.join(_ORDER)}) ({_KIND})\b", lambda m: f"{m[2]} {_ORDER[m[1]]}", said)
    return re.sub(rf"\b({_KIND}) (two|three|four|five)\b", lambda m: f"{m[1]} {_COUNT[m[2]]}", said)


def _name(thing):
    """ "long leg of red led" -> "red led long leg"; "plus" -> "battery plus"; "led" -> "led", for the bench to
    choose."""
    if thing in ("plus rail", "minus rail", BOARD):
        return thing
    if thing in ("plus", "minus", "ground"):
        return f"battery {'plus' if thing == 'plus' else 'minus'}"
    thing = thing.replace(" inside module", " in module")
    kind = re.search(rf"^(?:{_ONE})(?!\S)", thing) or re.search(rf"(?:{_ONE})$", thing)
    rest = thing.replace(kind[0], "", 1)
    end = re.search(rf"\b(?:{_END})\b", rest)
    name = kind[0]
    if (ohms := re.match(rf"({_NUMBER})( ohm|k|m) resistor", name)) is not None and kind_of(name) is None:
        size = float(ohms[1]) * {" ohm": 1, "k": 1e3, "m": 1e6}[ohms[2]]
        name = resistor(size) + name[ohms.end():]  # "1000 ohm" is "1k"
    return name if end is None else f"{name} {end[0]}"
