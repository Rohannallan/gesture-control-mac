"""What a sentence asks of the workshop: "take the flywheel off and show me the back", "what does this do", "undo".

It need not be said one way. The words that carry nothing are left out, the parts are found by their names, and what
is left has to be one of the ways people ask for a thing (`_WAYS_TO_ASK`). Any word beyond that makes it talk, so
talking near the workshop does nothing. Where the hearing wrote down something that only sounds like a request, such
as "rio order" for "real order", the nearest one is taken, if it is near enough and no other is.

"Ruby" may go before it. Questions, and single words, need the "Ruby", as "fine" is said for other reasons.
"""

import re
from difflib import SequenceMatcher

from gesture_control import circuit_words
from gesture_control.circuit_parts import BOARD
from gesture_control.config import (
    HEARD_APART, HEARD_LIKE, HEARD_LIKE_UNNAMED, HEARD_PART, WORKSHOP_SAID_DEG, WORKSHOP_SAID_SIZE,
)

_PHRASES = {
    "undo": ("undo", "undo that", "go back"),
    "reset": ("reset", "start over", "restore everything", "restore it", "restore", "reset everything"),
    "apart": ("take it apart", "pull it apart", "explode", "explode it", "exploded view", "explore view",
              "expand view", "expanded view", "open it up"),
    "together": ("put it together", "put it back together", "put everything back together", "close it",
                 "close it up", "assemble it", "normal view"),
    "fine": ("fine", "fine mode"),
    "exact": ("exact", "exact turn", "exact mode", "lock it", "lock the axis"),
    "free": ("normal", "normal mode", "free", "unlock", "unlock it"),
    "straighten": ("straighten", "straighten it", "make it straight"),
    "stop": ("stop", "stop it", "stop turning", "stop rotating", "stop spinning", "stop the engine", "stop running",
             "stop the motor", "switch off the engine"),
    "run": ("run", "run it", "run the engine", "start the engine", "start it up", "start the motor", "run the motor",
            "start engine", "run engine", "show me how it works", "show me how it runs"),
    "faster": ("faster", "go faster", "run it faster", "speed up", "speed it up", "run faster"),
    "slower": ("slower", "go slower", "go slow", "run it slower", "slow down", "slow it down", "run slower"),
    "zoom": ("zoom", "zoom in", "zoom in here", "zoom into this", "zoom into that", "zoom in on this",
             "zoom in on that"),
    "zoom out": ("zoom out", "zoom back", "zoom back out"),
    "isolate": ("isolate", "isolate this", "isolate it", "only this", "show only this", "hide everything else",
                "hide the rest", "hide the others", "hide all the others"),
    "what": ("what am i holding", "what is in my hand", "what am i looking at", "what am i pointing at"),
    "hide": ("hide this", "hide it", "hide that"),
    "ordered": ("real order", "in real order", "use the real order", "real order on", "use real order",
                "work in real order", "reorder"),
    "any order": ("any order", "in any order", "real order off", "turn off real order", "stop the real order"),
    "cut": ("cut", "cut it", "cut it open", "cutaway", "cut away", "cut this open", "slice", "slice it",
            "slice through",
            "slice through it", "show me the inside", "look inside", "let me see inside", "cut the engine open",
            "cut the engine", "slice the engine", "move the cut"),
    "close cut": ("close the cut", "close the cart", "close the cuff", "no cut", "stop cutting", "cut off",
                  "take the cut away", "make it whole"),
    "hint": ("hint", "a hint", "give me a hint", "i need a hint", "what is next", "what s next", "what comes next",
             "what goes next", "which one is next"),
    "end build": ("end the build", "stop the build", "end the challenge", "stop the challenge", "i give up", "give up",
                  "end build"),
    "next model": ("next model", "another model", "the next model", "change the model", "show me another model"),
    "sound off": ("sound off", "turn off the sound", "turn the sound off", "no sound", "engine sound off"),
    "sound on": ("sound on", "turn on the sound", "turn the sound on", "engine sound on"),
    "everything": ("show everything", "show all", "bring everything back", "bring it all back"),
}
_MEANS = {phrase: command for command, phrases in _PHRASES.items() for phrase in phrases}
_NUMBERS = {"one": "1", "two": "2", "to": "2", "too": "2", "three": "3", "four": "4", "for": "4"}
_EMPTY = re.compile(r"\b(?:please|can you|could you|would you|i want you to|for me|now|just|give me (?:an|the|a)"
                    r"|show me (?:an|the|a) (?=explo|expan))\b")
_THING = r"(?:everything|it|this|that|all|the engine|the whole engine|the whole thing|the model)"
_BUILD = re.compile(r"(?:start |begin |do |play )?(?:the |a |an )?(?:(easy|medium|hard) )?(?:build|building|engine"
     r" build)"
                    r"(?: (?:challenge|game))?")
_OPEN = re.compile(r"(?:open|load|show|bring up|switch to|go to|get)(?: me)?(?: up)?(?: (?:the|my|a|an))? (.+?)(?:"
     r" model)?")
_WHAT = re.compile(r"(?:what (?:is|s|does|are)|tell me about|explain|describe)(?: (?:the|a|an))? (.+?)"
                   r"(?: (?:do|for|called))?")
_THIS = ("this", "that", "it", "this part", "that part", "this one", "this thing", "this part here")
_ONE_PART = re.compile(r"(?:(isolate|show only|only|show me|hide)"
                       r"|(?:zoom|focus)(?: in)?(?: into| on to| onto| on| to)?) (?:the )?(.+)")
# The side that faces him goes the way he says, as if he had pushed it. Axes: x right, y up, z to him.
WAYS = {"right": (0, 1, 0), "left": (0, -1, 0), "up": (-1, 0, 0), "down": (1, 0, 0),
         "clockwise": (0, 0, -1), "anticlockwise": (0, 0, 1), "counterclockwise": (0, 0, 1)}
_TENS = {"ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50,
         "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "one eighty": 180, "three sixty": 360,
         "a hundred and eighty": 180, "one hundred and eighty": 180, "a little": 15, "a little bit": 15, "a bit": 15,
         "slightly": 15, "a quarter": 90, "a quarter turn": 90, "half way": 180, "halfway": 180, "a half turn": 180,
         "all the way": 360, "all the way around": 360, "all the way round": 360, "a full turn": 360, "around": 180}


def _turn(said):
    """("turn" or "keep turning", (axis, degrees or None, the way in words)), or None."""
    begun = re.fullmatch(rf"(keep )?(?:rotat|turn|spinn?)(?:e|ed|ing)?(?: {_THING})?(?: (.+))?", said)
    if begun is None:
        return None
    rest = re.sub(r"\bcounter clockwise\b", "counterclockwise", begun[2] or "")
    rest = re.sub(r"\banti clockwise\b", "anticlockwise", rest)
    ways = [word for word in rest.split() if word in WAYS]
    if len(ways) > 1:
        return None
    way = ways[0] if ways else "right"
    rest = re.sub(rf"\b(?:(?:to|towards) (?:the |my )?)?{way}(?: side| wards)?\b", " ", rest)
    rest = " ".join(word for word in rest.split() if word not in ("by", "degrees", "degree", "some"))
    if begun[1]:
        return None if rest else ("keep turning", (WAYS[way], None, way))
    degrees = float(rest) if re.fullmatch(r"\d{1,3}", rest) else _TENS.get(rest) if rest else WORKSHOP_SAID_DEG
    return None if not degrees else ("turn", (WAYS[way], float(degrees), way))


# What carries nothing in a request. Not "help", which is never the workshop's, and not "off", "back" and the like.
_ORDER = {"first": "1", "second": "2", "third": "3", "fourth": "4"}
_FILLER = set("""a an the please can could would will you i we us me my let s ll d m want wanna need to like just now
then ok okay so um uh hey alright well actually maybe quickly ahead of for have get gonna try lets
quick sir mate exactly precisely thanks thank enough thing things one ones
part parts piece component bit there here yeah yes and some kind sort second
moment again also""".split())
_IT = r"(?:it|this|that|everything|all|whole|engine|motor|model|machine|them|these|those)"
_OFF = r"(?:off|out|away|aside)"
_A = r"(?:#|it|this|that|these|those|them)"  # a part: named, or the one pointed at, held or spoken of last
# "#": the parts named in it. The first that fits the whole of what is left is meant.
_WAYS_TO_ASK = [(re.compile(way), command) for way, command in (
    (r"(?:turn|spin|rotate|swing|bring|face) # (?:side|end|face|round|around|towards|toward|facing|front)"
     r"(?: (?:towards|toward))?"
     r"|(?:show|see|look|look at|view|face|turn|spin|rotate)(?: it)?(?: (?:from|at|towards|toward))? # (?:side|end)"
     r"|face #", "face"),
    (rf"(?:take|pull|lift|pop|slide|bring|move|strip|put|set) {_A} {_OFF}(?: {_IT})?", "off"),
    (rf"(?:put|place|set|move|lay) {_A} (?:on |down )?(?:side|table|bench|down)", "off"),
    (rf"(?:get|take|move|bring)? ?{_A} (?:out way|out of way|away from {_IT})", "off"),
    (rf"(?:take|pull|lift|pop|slide|strip) {_OFF} {_A}(?: from {_IT})?", "off"),
    (rf"(?:remove|detach|unbolt|unscrew|disconnect|unmount|extract) {_A}(?: from {_IT})?", "off"),
    (rf"(?:put|place|slide|pop|fit|bolt|screw|bring|set|move) {_A} (?:back )?"
     r"(?:on|in|into place|in place|where it (?:belongs|goes|was)|back|back where it (?:belongs|goes|was|came"
          r" from))", "on"),
    (rf"(?:put|place|slide|pop|fit|bolt|screw|bring) back (?:on |in )?#", "on"),
    (rf"(?:attach|reattach|refit|install|reinstall|replace|mount|return) {_A}", "on"),
    (r"(?:where is|where are|where|which is|which are|which|find|locate|point at|point out|point|highlight|light"
     r" up) #", "find"),
    (rf"(?:show|see|look|look at) where # (?:is|are|goes|sits)", "find"),
    (r"(?:hide|lose|drop) (?:#|this|that)|rid (?:#|this|that)|make # (?:disappear|invisible|vanish)", "hide"),
    (r"(?:have |take |give |get )?(?:zoom|focus|zoom in|close up|closer|closer look|close look|good look)(?: in| on|"
     r" into| onto| at)*(?: #| this| that| it)",
     "zoom"),
    (r"(?:look|look at|see|show|view) # (?:up close|closely|closer|close up|close|in detail|larger|bigger)", "zoom"),
    (r"(?:look closely|look closer|come closer|closer|move in|look)(?: at| on| into) #", "zoom"),
    (r"(?:only|isolate|show only|see only|show|see|look at|view|bring up) #(?: only| alone| by itself| on its own)?",
     "isolate"),
    (r"(?:hide|remove|take away|clear) (?:everything|all|others|rest|other)(?: else| others)?(?: (?:except|but)"
     r" #)?", "isolate"),
    (r"(?:take|pull|break|blow|spread|split|rip|tear) (?:%s )?(?:whole )?(?:apart|into pieces|pieces|open)" % _IT,
     "apart"),
    (rf"(?:disassemble|dismantle|separate|explode|unpack)(?: {_IT})?", "apart"),
    (rf"open up {_IT}|open {_IT} up", "apart"),
    (r"(?:show|see) (?:all|everything|every)(?: pieces)? (?:apart|spread out|laid out|separately)", "apart"),
    (rf"(?:put|bring|fit|join|get) (?:{_IT} )?(?:back )?(?:all )?(?:together|in one)(?: {_IT})?", "together"),
    (rf"(?:assemble|reassemble|rebuild|fix)(?: {_IT})?", "together"),
    (r"(?:put|set|bring|place) (?:everything|all|them all|it all|all of them) back"
     r"(?: in| on| in place| into place| where (?:they|it|everything) (?:belongs?|goe?s?|was|were))?", "together"),
    (rf"(?:restore|reset)(?: {_IT})?(?: (?:back|normal|start|position|view))?", "reset"),
    (rf"(?:start|begin) (?:over|fresh|from (?:scratch|beginning|start))|back (?:start|beginning|normal)", "reset"),
    (rf"(?:put|bring|make) (?:{_IT} )?(?:back )?(?:normal|how it was|way it was|as it was)", "reset"),
    (r"(?:go )?back (?:how|way) (?:it|everything) was(?: before)?", "reset"),
    (r"(?:run|start|start up|fire up|switch on|turn on|power up|boot up) (?:it|this|engine|motor|machine|jet|jet"
     r" engine|drone)"
     r"(?: up| running)?", "run"),
    (r"(?:fire|start|switch|turn|power|crank) (?:it|this|engine|motor) (?:up|on)", "run"),
    (r"(?:make|see|show|watch) (?:it|this|engine|motor)(?: in)? (?:run|running|work|working|move|moving|action"
     r"|spin)", "run"),
    (r"(?:show |see |watch )?how (?:does |do )?(?:this |that )?(?:engine|motor|#) (?:works?|runs?|moves?)(?:"
     r" together| inside)?", "run"),
    (r"(?:crank|run|start) (?:engine|motor)|(?:it|engine) (?:run|running)|(?:have|get) (?:it|engine) (?:run|running"
     r"|going)", "run"),
    (r"(?:show|see|watch) (?:#|it|engine) (?:move|moving|run|running|work|working|fire|firing)", "run"),
    (r"(?:show|see|watch) how (?:it|this|engine|motor) (?:works|runs|moves)|bring it to life", "run"),
    (r"(?:stop|kill|shut down|shut off|switch off|turn off) (?:engine|motor|jet engine)", "stop"),
    (r"stop (?:everything|all|there|moving|right there)|hold still|freeze|shut (?:down|off) it", "stop"),
    (r"turn (?:engine|motor) off", "stop"),
    (r"(?:stop|kill|shut|switch) (?:it|this|engine|motor) (?:down|off|moving|running|turning|spinning)", "stop"),
    (r"(?:faster|speed up|speed (?:it|this|engine|motor) up|more speed|more power|rev it|rev it up|rev up engine|rev"
     r" engine|more gas)(?: little| lot| more)?"
     r"|(?:make|run|spin|turn) (?:it|engine|motor) (?:go |run |spin )?(?:much |even |little |lot )?faster", "faster"),
    (r"(?:slower|slow|less speed|slow engine down|bring speed down)"
     r"|(?:make|run|spin|turn) (?:it|engine|motor) (?:go |run |spin )?(?:much |even |little |lot )?slower"
     r"|slow (?:it|this|engine|motor|down engine)(?: down)?(?: little)?", "slower"),
    (r"(?:show|see|look|look at)(?: what is| what)?(?: goes)?(?: going on| happening)? inside(?: of)?(?: is)?(?:"
     r" this| that)?(?: it| this| that| engine| motor| model| jet engine| drone)?",
     "cut"),
    (r"(?:cut|slice|split|saw|chop)(?: (?:it|this|that|engine|motor|model|jet engine|drone))?"
     r"(?: (?:open|in half|in two|down middle|through|through it|through middle))?(?: (?:it|this|engine|jet engine"
          r"|drone))?", "cut"),
    (r"(?:show |see )?(?:cross section|section|cutaway|cut away)(?: view)?(?: (?:it|this|engine))?", "cut"),
    (r"(?:done|finished) with (?:cut|cutting|cutaway)", "close cut"),
    (r"(?:close|stop|remove|end|undo|take away|turn off) (?:cut|cutting|cutaway|slice|section|cross section)(?: up|"
     r" view)?",
     "close cut"),
    (r"(?:build|assemble|put together) (?:it|this|engine|motor) (?:myself|from scratch|from nothing)", "build"),
    (r"(?:test|quiz|challenge)(?: (?:challenge|on it|on this))?|(?:do|play|start) (?:build )?(?:challenge"
     r"|game)", "build"),
    (r"(?:end|stop|quit|leave|finish) (?:build|building|challenge|game)", "end build"),
    (r"(?:hint|clue)|(?:give|show) (?:hint|clue|another hint)|what(?: (?:do|does|should|goes|is|comes|go|put|take|in"
     r"|on|off|out))* next", "hint"),
    (r"(?:where|how) (?:does|do) (?:it|this|that) (?:go|fit|belong)(?: in)?", "hint"),
    (r"(?:undo|take|step) (?:it|this|that|one step|step)? ?back|undo (?:last|last step|that|it)|(?:go |take |step"
     r" )?back (?:one |1 )?step|(?:go )?one step back", "undo"),
    (r"(?:work |do it |do this )?(?:in )?(?:use |follow |keep to )?(?:real|proper|right|correct|true|actual"
     r"|realistic) order(?: from on)?", "ordered"),
    (r"(?:show|see|bring back|bring) (?:everything|all|whole|whole engine|whole model|hidden|others|rest)(?: back)?",
     "everything"),
    (r"(?:straighten|level|square|line)(?: (?:it|this|engine|model))?(?: (?:out|up))?", "straighten"),
    (r"pull back|back (?:out|up)(?: little)?", "zoom out"),
    (r"(?:done|finished) with (?:build|challenge|game)", "end build"),
    (r"(?:zoom|move|step) (?:back )?(?:out|back)(?: (?:little|more))?", "zoom out"),
    (r"(?:precise|careful|fine|precision|slow)(?: (?:mode|movement|movements|control))", "fine"),
)]
_ASK_WHAT = re.compile(
    r"(?:(?:tell )?what(?: (?:is|are|does|do))?|explain|describe|tell about|tell|how (?:does|do)|why (?:is|are|does"
         r"|do)|"
    r"know (?:about|what)|talk about|purpose|what is purpose)"
    rf" {_A}(?: (?:do|does|for|work|works|called|is|are|doing|used|used for|exist|matter|about))?")
_ASK_WORDS = re.compile(r"what (?:do|else )?(?:say|ask)|what are commands|(?:show|list) commands|what (?:else )?say")
_SIZES = {"bigger": 1, "larger": 1, "huge": 2, "enlarge": 1, "grow": 1, "closer": 1, "nearer": 1, "smaller": -1,
          "tiny": -2, "shrink": -1, "further": -1, "farther": -1}
_SIZE = re.compile(rf"(?:(?:make|bring|move|pull|come) )?(?:{_IT} )?(little |lot |much |even |way )?"
     rf"({'|'.join(_SIZES)})"
                   rf"(?: (little|lot|more|much))?(?: {_IT})?(?: away)?")
_BY = re.compile(rf"(?:make )?(?:{_IT} )?(?:(twice|double|three times|half)(?: (?:as )?(?:big|large|size))?|too (big"
     rf"|large|small|far|close)|scale (?:{_IT} )?(up|down))")
_BY_HOW = {"twice": 2.0, "double": 2.0, "three times": 3.0, "half": 0.5, "big": 1 / WORKSHOP_SAID_SIZE,
           "large": 1 / WORKSHOP_SAID_SIZE, "close": 1 / WORKSHOP_SAID_SIZE, "small": WORKSHOP_SAID_SIZE,
           "far": WORKSHOP_SAID_SIZE, "up": WORKSHOP_SAID_SIZE, "down": 1 / WORKSHOP_SAID_SIZE}
_KEEP = re.compile(rf"(?:keep|leave|set|make) (?:{_IT} )?(?:turning|spinning|rotating|spin|turn|rotate)(?: slowly)?"
                   rf"|(?:turn|spin|rotate)(?: {_IT})? (?:slowly|continuously|forever|round and round|on its own|by"
                        rf" itself)")
_TILT = re.compile(rf"(?:tilt|tip|lean|pitch)(?: {_IT})?(?: (little|more|lot))?(?: (?:to|towards|toward))?"
                   r"(?: (forward|forwards|down|up|back|backward|backwards|away|left|right))?(?: (?:little|more))?")
_TILTS = {"up": "up", "back": "up", "backward": "up", "backwards": "up", "away": "up", "left": "left", "right": "right"}
_VIEW = re.compile(
    rf"(?:(?:show|see|look at|look|view|turn|turn to|flip|flip to|spin|rotate)(?: {_IT})?(?: (?:to|from|at|around"
         rf"|round|on|over))*"
    r" |from )?(front|back|rear|behind|top|above|bottom|below|under|underneath|underside|left|right|side|other"
         r"|upside down|over)"
    rf"(?: (?:side|view))?(?: (?:of )?{_IT})?")
_UP, _ASIDE = (0, 1, 0), (0, -1, 0)
_VIEWS = {**dict.fromkeys(("top", "above"), ("view", "top")), "front": ("view", "front"),
          **dict.fromkeys(("bottom", "below", "under", "underneath", "underside"), ("view", "bottom")),
          **dict.fromkeys(("back", "rear", "behind", "other"), ("turn", (_UP, 180.0, "round to the other side"))),
          "left": ("turn", (_UP, 90.0, "to its left side")), "right": ("turn", (_ASIDE, 90.0, "to its right side")),
          "side": ("turn", (_UP, 90.0, "to its side")),
          **dict.fromkeys(("upside down", "over"), ("turn", ((1, 0, 0), 180.0, "over")))}
# Talk about it, not a request: what is not to be done, what was done or will be, and any call for help.
_NEVER = (r"not|never|don|dont|didn|won|wont|shouldn|couldn|can t|cannot|help|hurt|hurts|pain|ambulance|breathe|chest"
          r"|dizzy|bleeding|faint|emergency")
_TALK = {True: re.compile(rf"\b(?:{_NEVER})\b"), False: re.compile(  # said to Ruby by name, or not
    rf"\b(?:{_NEVER}|yesterday|tomorrow|later|if|said|says|told|was|were|did|had|he|she|they|because|when)\b")}
# Why he asks, after it, and how he comes to it, before it.
_REASON = re.compile(r"\b(?:so (?:that )?(?:i|we|you|it)\b|because\b|to see (?:if|how|what)\b).*$")
_LEAD = re.compile(r"^(?:i (?:do not|don.?t) know|i am not sure|i.?m not sure|do you know|do you think|is it"
     r" possible to"
                   r"|i would like you to|why don.?t (?:you|we)|how about (?:we|you)|i think)\b")
_ASIDES = re.compile(r"^\s*(?:i|that|this|we|oh|oops|no|sorry|wait|great|nice|perfect|cool|good)\b")
_SPLIT = re.compile(r"\b(?:and then|after that|and after that|and also|then|and)\b|[,;.!?]+")
# "This and that" may be two parts of one thing, so it is first tried whole.
_THEN = re.compile(r"\b(?:and then|after that|and after that|then)\b|[;.!?]+")
_STEPS, _HER_STEPS = 8, 24  # so many things in one sentence of his, and of hers


def steps(text, parts, models=(), alone=True):
    """What a sentence asks for, one after another: ((command, what or None), ...), or None. See `understood`.
    `alone`: no conversation model stands behind it, so it guesses from the words that tell."""
    words = re.sub(r"^\W*ruby\b\W*", "", text.lower())
    named = "ruby " if words != text.lower() else ""
    whole = understood(text, parts, models)
    if whole is None and named and alone:  # it is for the workshop or for her: what is round the request can go
        words = _REASON.sub("", _LEAD.sub("", words)).strip()
        whole = understood(named + words, parts, models)
    if whole is not None:
        return (whole,)
    if _TALK[bool(named)].search(" ".join(re.findall(r"[a-z0-9]+", words))):
        return None
    for loosely in (False, True) if named and alone else (False,):
        for between in (_THEN, _SPLIT):
            said = [clause for clause in between.split(words)
                    if clause and set(re.findall(r"[a-z0-9]+", clause)) - _FILLER]
            found = _in_turn(said, named, parts, models, loosely, alone) if (
                2 <= len(said) <= (_STEPS if alone else _HER_STEPS)) else None
            if found is not None:
                return found
    whole = understood(named + words, parts, models, True) if named and alone else None
    return None if whole is None else (whole,)


def _in_turn(said, named, parts, models, loosely, asides):
    """What each clause asks for, or None where one is not understood. With `asides`, such as
    "I made a mistake" may go."""
    found = []
    for clause in said:
        step = understood(named + clause, parts, models, loosely)
        only, those = _with_parts(re.findall(r"[a-z0-9]+", clause), parts)
        if only == "#" and found:  # "take off the cover, then the head"
            step = found[-1][0], those if len(those) > 1 else those[0]
        if step is None and not (named and asides and _ASIDES.match(clause)):
            return None
        if step is not None and not (found and step in (found[-1], (found[-1][0], None))):  # "off, and down"
            found.append(step)
    return tuple(found) or None


def understood(text, parts, models=(), loosely=False):
    """(command, what or None) for a sentence that asks for one thing, or None. `parts`: the names of the model's
    parts, `models`: of the models there are. `what` is a part, or a list of several; a model; for a build how hard;
    for a turn its (axis, degrees, the way in words); for a view its side; for a size the factor.
    `loosely`: said to Ruby, it may also be anything whose words tell what it is about."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    named = words[:1] == ["ruby"]
    if circuit_words.BENCH in models and circuit_words.opens(text):
        return "open", circuit_words.BENCH
    if BOARD in parts:
        found = circuit_words.understood(text, circuit_words.stored(parts))
        if found is not None and not _TALK[named].search(" ".join(words)):
            return found
        parts = ()  # the rest is for the view: its parts are not taken off or run
    found, words = _plainly(text, parts, models), words[named:]
    said, meant = _with_parts(words, parts)
    if found is not None and found[0] in ("hide", "isolate") and found[1] and len(meant) > 1:
        return found[0], meant  # "the pistons" are all of them
    if found is not None or not words:
        return found
    if _TALK[named].search(" ".join(words)):  # "I don't want to see the block"
        unwanted = named and meant and _UNWANTED.search(said)
        return ("hide", meant if len(meant) > 1 else meant[0]) if unwanted else None
    return (_freely(said, meant, named, models) or _by_sound(words, named, models)
            or (_loosely(words, said, meant, models) if named and loosely else None))


def _with_parts(words, parts):
    """(the words that count, each run of part names in them as "#", the parts named)."""
    named = {}
    for part in parts:
        named.setdefault(part.replace(" ", ""), [part])
        kind = re.sub(r" \d+$", "", part)
        if kind != part:  # "the pistons", "the valves"
            for name in {kind, kind.split()[-1]}:
                named.setdefault(name.replace(" ", "").removesuffix("s") + "s", []).append(part)
                if name == kind and part.endswith(" 1"):
                    named.setdefault(name.replace(" ", ""), [part])
    tails = {}  # "the legs", "the props", "the camshafts"; and "the pulley", where there is only one
    for part in parts:
        if " " in part and not part[-1].isdigit():
            tails.setdefault(part.split()[-1].removesuffix("s"), []).append(part)
    for tail, those in tails.items():
        named.setdefault(tail + "s" * (len(those) > 1), those)
    words = re.sub(r"\b(first|second|third|fourth) (\w+)\b", lambda both: (
        f"{both[2]} {_ORDER[both[1]]}" if f"{both[2]}{_ORDER[both[1]]}" in named else both[0]), " ".join(words)).split()
    said, meant, i = [], [], 0
    while i < len(words):
        for length in range(min(4, len(words) - i), 0, -1):
            span = words[i:i + length]
            heard = "".join([*span[:-1], _NUMBERS.get(span[-1], span[-1]) if length > 1 else span[-1]])
            those = named.get(heard)
            if those is None and heard not in _KNOWN and not any(word in _KNOWN for word in span):
                near = [(_alike(heard, name), name) for name in named if abs(len(name) - len(heard)) <= 3]
                best = max(near, default=(0, None))
                those = named[best[1]] if len(heard) >= 5 and best[0] >= HEARD_PART else None
            if those:
                said.append("#")
                meant += [part for part in those if part not in meant]
                i += length
                break
        else:
            said.append(words[i])
            i += 1
    said = re.sub(r"\b(?:all|both|every|whole) (?:(?:of )?(?:the |my |these |those )?)#", "#", " ".join(said)).split()
    said = re.sub(r"\ball the way (?=in|out|up|down)", "", " ".join(said)).split()
    said = re.sub(r"# (?:(?:and |the |a )*# ?)+", "# ", " ".join(said)).replace("go ahead", "").split()
    return " ".join(word for word in said if word not in _FILLER), meant


def _freely(said, parts, named, models):
    """The thing that `said` asks for in one of the ways people do, or None."""
    long = len(said.split()) > 1
    if not said or not (named or long):
        return None
    what = None if not parts else parts[0] if len(parts) == 1 else parts
    if named and _ASK_WORDS.fullmatch(said):
        return "commands", None
    if named and _ASK_WHAT.fullmatch(said):
        return "what", parts[0] if parts else None
    for model in sorted(models, key=len, reverse=True):
        if not parts and re.fullmatch(rf"(?:open|load|show|see|bring|bring up|bring out|switch|change|work on|do"
             rf"|give|use|"
                                      rf"put|look at)(?: up| on| out| it)? {re.escape(model)}(?: instead| model| up|"
                                           rf" on)?", said):
            return "open", model
    for way, command in _WAYS_TO_ASK:
        if way.fullmatch(said):
            return command, "easy" if command == "build" else what
    if (size := _SIZE.fullmatch(said)) is not None:
        how = {(word or "").strip() for word in size.groups()}
        much = 0.5 if "little" in how else 2 if {"lot", "much", "way"} & how else 1
        return "size", round(WORKSHOP_SAID_SIZE ** (_SIZES[size[2]] * much), 2)
    if not parts and (by := _BY.fullmatch(said)) is not None:
        return "size", round(_BY_HOW[by[1] or by[2] or by[3]], 2)
    if not parts and _KEEP.fullmatch(said):
        return "keep turning", (WAYS["right"], None, "right")
    if not parts and (tilt := _TILT.fullmatch(said)) is not None:
        way = _TILTS.get(tilt[2], "down")
        return "turn", (WAYS[way], 15.0 if tilt[1] == "little" else 30.0, way)
    said = re.sub(r"\bwhat (?:is )?(?=under|below|behind|above|on top)|\bon (?=top)", "", said)
    if (view := _VIEW.fullmatch(said)) is not None and not parts and (
            named or re.match(r"(?:show|see|look|view|turn|flip|spin|rotate)\b", said)):
        return _VIEWS[view[1]]
    return None


def _loosely(words, said, parts, models):
    """What a sentence said to Ruby is about, from the words in it that tell, in any order, or None: there are too many
    it does not know, or none that tells. A part that is named may have more said about it."""
    found = {meaning for meaning, those in _TELLING.items() if those & {*words}}
    strange = [word for word in said.split() if word not in _KNOWN and word != "#" and not any(
        word in those for those in _TELLING.values())]
    if not found or len(strange) > (2 if parts else 1):
        return None
    if parts:
        what = parts if len(parts) > 1 else parts[0]
        for needs, command in (
                (("inside",), "cut"), (("where",), "find"), (("asks",), "what"), (("only",), "isolate"),
                (("hide",), "hide"),
                (("near",), "zoom"), (("remove",), "off"), (("handle", "off"), "off"), (("back",), "on"),
                (("handle", "on"), "on"), (("see",), "isolate")):
            if found.issuperset(needs):
                return command, parts[0] if command in ("what", "find", "zoom") else what
        return None
    if strange and not {*words} & _ABOUT_IT:
        return None
    said = f" {' '.join(words)} "
    model = next((name for name in sorted(models, key=len, reverse=True) if f" {name} " in said), None)
    if model is not None and "go" in found and not found & {"pieces", "inside", "start", "halt", "turns"}:
        return "open", model
    if "turns" in found:
        ways = [word for word in words if word in WAYS]
        if len(ways) == 1 and not strange:
            return "turn", (WAYS[ways[0]], WORKSHOP_SAID_DEG, ways[0])
        if not ways and {"slowly", "slow"} & {*words}:
            return "keep turning", (WAYS["right"], None, "right")
        return _VIEWS["back"] if not ways and {"round", "around", "over"} & {*words} else None
    for needs, command in (
            (("halt",), "stop"), (("quicker",), "faster"), (("slower",), "slower"), (("inside",), "cut"),
            (("pieces",), "apart"), (("all", "back"), "together"), (("clue",), "hint"), (("start",), "run"),
            (("handle", "was"), "reset"), (("go", "was"), "reset")):
        if found.issuperset(needs):
            return command, None
    return None


def _by_sound(words, named, models):
    """The request that sounds most like these words, or None when none is near or two are as near."""
    heard = "".join(word for word in words if word not in _FILLER)
    if len(words) < (2 if named else 3) or len(heard) < (6 if named else 8):
        return None
    best = {}
    opening = ((f"open {model}", ("open", model)) for model in models)
    for phrase, command in [*_MEANS.items(), ("start the build challenge", "build"), *opening]:
        like = "".join(word for word in phrase.split() if word not in _FILLER)
        if (" " in phrase or named) and len(like) >= 6 and like[0] == heard[0] and abs(len(like) - len(heard)) <= 4:
            best[command] = max(best.get(command, 0.0), _alike(heard, like))
    (first, command), (second, _) = sorted([(n, i) for i, n in enumerate(best.values())] + [(0.0, -1)] * 2,
                                           reverse=True)[:2]
    if first < (HEARD_LIKE if named else HEARD_LIKE_UNNAMED) or first - second < HEARD_APART:
        return None
    found = list(best)[command]
    return found if isinstance(found, tuple) else (found, "easy" if found == "build" else None)


def _alike(heard, meant):
    """0 to 1: how alike two runs of letters sound. The consonants count as much as all the letters, as it is mostly
    the vowels that the hearing gets wrong."""
    bare = [re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyhw]", "", text.replace("ck", "k").replace("c", "k")))
            for text in (heard, meant)]
    return (SequenceMatcher(None, heard, meant).ratio() + SequenceMatcher(None, *bare).ratio()) / 2


def _plainly(text, parts, models):
    """The same, for a sentence that is wholly one of the set ones."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    named = words[:1] == ["ruby"]
    if named:
        words = words[1:]
    if len(words) > 1 and " ".join(words) in _MEANS:
        return _MEANS[" ".join(words)], None
    said = " ".join(_EMPTY.sub(" ", " ".join(words)).split())
    if said in _MEANS and (named or len(said.split()) > 1):
        return _MEANS[said], None
    if (turn := _turn(said)) is not None:
        return turn if named or len(said.split()) > 1 else None
    if (asked := _BUILD.fullmatch(said)) is not None and (named or len(said.split()) > 1):
        return "build", asked[1] or "easy"
    if (asked := _OPEN.fullmatch(said)) is not None:
        model = next((name for name in models if name.replace(" ", "") == asked[1].replace(" ", "")), None)
        if model is not None:
            return "open", model
    if named and (asked := _WHAT.fullmatch(said)) is not None:
        part = None if asked[1] in _THIS else _part(asked[1], parts)
        return ("what", part) if part or asked[1] in _THIS else None
    asked = _ONE_PART.fullmatch(said)
    part = asked and _part(asked[2], parts)
    if part is None:
        return None
    return "hide" if asked[1] == "hide" else "isolate" if asked[1] else "zoom", part


def _part(said, parts):
    """The part that is meant, or None. Of several alike, such as the pistons, the first when no number is said."""
    words = said.split()
    meant = "".join([*words[:-1], _NUMBERS.get(words[-1], words[-1])])  # "crank shaft" is the crankshaft
    return next((name for number in ("", "1") for name in sorted(parts)
                 if name.replace(" ", "") in (meant + number, meant.removesuffix("s") + number)), None)


# What a word tells of a sentence said to Ruby, whatever else is in it.
_TELLING = {meaning: frozenset(words.split()) for meaning, words in {
    "asks": "what why explain describe purpose about",
    "where": "where which find locate highlight spot",
    "only": "only just alone except nothing isolate",
    "hide": "hide rid disappear invisible vanish gone",
    "near": "zoom closer close closely near nearer detail",
    "remove": "remove detach unbolt unscrew yank pluck rip strip extract dismount disconnect",
    "back": "back return replace reattach refit reinstall install attach mount",
    "handle": "take pull get lift pop slide bring put stick place fit set push drop bolt screw snap slip throw give",
    "on": "on in", "off": "off out away aside", "see": "show see look view display",
    "go": "go open switch change load bring work get see show see use try take have",
    "turns": "turn rotate spin swing flip twist roll swivel revolve",
    "halt": "stop halt freeze pause", "quicker": "faster quicker", "slower": "slower fast",
    "inside": "inside section slice",
    "pieces": "apart pieces separate separately explode exploded dismantle disassemble",
    "all": "everything all whole together", "clue": "hint clue", "start": "running going fire start ignite",
    "was": "was were before original originally normal start beginning",
}.items()}
_ABOUT_IT = frozenset("it this that engine motor model machine everything all whole jet drone".split())
_UNWANTED = re.compile(r"^don t(?: see)?(?: (?:this|that|these|those|any))* #$")


# Words that are what they are: never a part's name misheard.
_KNOWN = _FILLER | set(re.findall(r"[a-z]{2,}", " ".join((
    *(way.pattern for way, _ in _WAYS_TO_ASK), _ASK_WHAT.pattern, _VIEW.pattern, *_SIZES, *_MEANS, *WAYS, *_TENS))))
