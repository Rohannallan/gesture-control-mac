import random, json, csv

random.seed(42)

# Canonical actions (phrased like Rohan's column C) + intent IDs
ACTIONS = {
    "GESTURE_ON":   "It needs to start the gesture control",
    "GESTURE_OFF":  "It needs to turn off the gesture control",
    "MOUSE_ON":     "It needs to turn on the mouse control",
    "MOUSE_OFF":    "It needs to turn off the mouse control",
    "DRAG_ON":      "It needs to turn on the drag mode",
    "DRAG_OFF":     "It needs to turn off the drag mode",
    "MEDICAL_OPEN": "It needs to open the labs or medical layer",
    "MEDICAL_CLOSE":"It needs to close the labs or medical layer",
    "EXIT":         "It needs to exit",
    "CHAT":         "No system action - answer the question conversationally",
    "CLARIFY":      "No system action - ask which feature to turn on/off",
    "IGNORE":       "No system action - not a command, ignore",
}

# What-I-said templates. {W} = wake word slot
T = {
 "GESTURE_ON": ["{W} start the gesture control","{W} can you start the gesture control","{W} turn on the gesture control",
   "{W} switch on gesture control","{W} enable gesture control","{W} please start gesture control","{W} i want you to start the gesture control",
   "start the gesture control","turn on gesture control","{W} launch the gesture control","{W} activate gesture control","{W} gesture control on",
   "{W} could you turn on the gesture control","{W} start gestures"],
 "GESTURE_OFF": ["{W} kill the gesture control","{W} turn off the gesture control","{W} stop the gesture control","{W} can you stop the gesture control",
   "{W} switch off gesture control","{W} disable gesture control","{W} close the gesture control","stop the gesture control","turn off gesture control",
   "{W} gesture control off","{W} shut down the gesture control","{W} can you kill the gesture control","{W} end gesture control"],
 "MOUSE_ON": ["{W} turn on the mouse control","{W} can you turn on the mouse control","{W} start the mouse control","{W} enable mouse control",
   "{W} switch on the mouse control","turn on the mouse control","{W} i want the mouse control on","{W} mouse control on","{W} please turn on mouse control",
   "{W} give me the mouse control","{W} activate the mouse control","{W} could you start mouse control"],
 "MOUSE_OFF": ["{W} turn off the mouse control","{W} can you turn off mouse control","{W} kill the mouse control","{W} stop the mouse control",
   "{W} disable mouse control","{W} switch off the mouse control","turn off the mouse control","{W} mouse control off","{W} please turn off mouse control",
   "{W} shut the mouse control","{W} can you stop mouse control"],
 "DRAG_ON": ["{W} turn on the drag","{W} can you turn on the drag","{W} turn the drag on","{W} start drag mode","{W} enable drag",
   "{W} drag mode on","turn on the drag","{W} switch on drag","{W} activate drag mode","{W} i want drag on","{W} can you start the drag"],
 "DRAG_OFF": ["{W} turn off the drag","{W} can you turn off the drag","{W} turn the drag off","{W} stop drag mode","{W} disable drag",
   "{W} drag mode off","turn off the drag","{W} kill the drag","{W} switch off drag","{W} release the drag"],
 "MEDICAL_OPEN": ["{W} open the labs","{W} open the medical layer","{W} start the medical layer","{W} i want you to start the medical layer",
   "medical layer","open the labs","{W} can you open the labs","{W} show me the medical layer","{W} take me to the labs","{W} launch the medical layer",
   "{W} go to the labs","{W} open medical"],
 "MEDICAL_CLOSE": ["{W} close the labs","{W} close the medical layer","{W} exit the medical layer","{W} shut the labs","{W} can you close the medical layer",
   "close the labs","{W} leave the labs","{W} get out of the medical layer"],
 "EXIT": ["goodbye {W}","{W} goodbye","bye {W}","{W} exit","{W} shut down","{W} that's all","{W} you can go now","{W} close everything",
   "goodbye","{W} quit","see you {W}"],
 "CHAT": ["{W} what time is it","{W} how are you","{W} what can you do","{W} what's the weather today","{W} tell me a joke",
   "{W} who made you","{W} what is the gesture control","{W} explain the medical layer","{W} are you listening","{W} what features do you have"],
 "CLARIFY": ["{W} turn it off","{W} turn it on","{W} start it","{W} stop it","{W} turn that on","{W} can you switch it off","{W} enable it","{W} kill it"],
 "IGNORE": ["i was talking to my mom","yeah that sounds good","okay let me check","no i meant the other one","hmm","what did he say",
   "i'll call you later","that's a nice drive","the dog is barking","i'm going to the lab tomorrow","the mouse is broken","we should order food",
   "turn left at the signal","the control room is closed"],
}

WAKE_SAID = ["Ruby", "Ruby", "Ruby", "hey Ruby", "Ruby"]

# Vosk-style mishearings -- always real dictionary words (Vosk can't emit non-words).
# Observed in Rohan's data marked (*); rest are plausible acoustic neighbours.
WAKE_HEARD = ["ruby","ruby","ruby","who","we","oh we","they","where we","huh ruby","the","who the",
              "ruby s","robbie","movie","rule be","to be","really","ooh we","you be","",""]
SUBS = {
 "mouse": ["mouse","mouse","last","mouth","most","house","mouse's"],
 "control": ["control","control","controls","can draw","patrol","console","can troll"],
 "drag": ["drag","drag","drive","dog","drug","track","draw","dried"],
 "gesture": ["gesture","gesture","just your","gestures","jester","just sure"],
 "gestures": ["gestures","just yours","jesters"],
 "medical": ["medical","medical","media","metal","medic","medicaid"],
 "layer": ["layer","layer","later","near","lair","player","lay"],
 "labs": ["labs","labs","laps","lab","apps","lamps","lads"],
 "goodbye": ["goodbye","good bye","good by","goodbye to"],
 "kill": ["kill","kill","killed","cool","keel"],
 "open": ["open","open","opened","oven","hoping"],
 "start": ["start","start","star","started","stuck"],
 "turn": ["turn","turn","return","turned","tour"],
 "on": ["on","on","out","an","one"],
 "off": ["off","off","of","oft"],
 "enable": ["enable","unable","in able"],
 "disable": ["disable","this able","the stable"],
 "can": ["can","can","come","cam"],
 "you": ["you","you","yo","ya"],
 "close": ["close","close","clothes","clause"],
 "exit": ["exit","exit","exits","egg sit"],
}
FILLERS = ["", "", "", "", "huh ", "uh ", "oh ", "um "]

def said_text(tpl):
    w = random.choice(WAKE_SAID)
    s = tpl.replace("{W}", w).strip()
    return s[0].upper() + s[1:]

def hear(said, rate):
    words = said.lower().replace("'", "'").split()
    out, i = [], 0
    while i < len(words):
        if words[i] == "ruby":
            out.append(random.choice(WAKE_HEARD)); i += 1; continue
        if words[i] == "hey" and i+1 < len(words) and words[i+1] == "ruby":
            out.append(random.choice(["hey ruby","hey who","a ruby","hey we","hay"])); i += 2; continue
        wd = words[i]
        if wd in SUBS and random.random() < rate:
            out.append(random.choice(SUBS[wd]))
        else:
            out.append(wd)
        i += 1
    h = " ".join(x for x in out if x).strip()
    if random.random() < 0.15:
        h = random.choice(FILLERS) + h
    # occasional dropped function word (Vosk swallows short words)
    if random.random() < 0.15:
        toks = h.split()
        drop = [k for k,t in enumerate(toks) if t in ("the","can","you","to","i")]
        if drop:
            del toks[random.choice(drop)]
            h = " ".join(toks)
    return h.strip()

rows, seen = [], set()
PER = {"GESTURE_ON":55,"GESTURE_OFF":55,"MOUSE_ON":60,"MOUSE_OFF":60,"DRAG_ON":55,"DRAG_OFF":45,
       "MEDICAL_OPEN":55,"MEDICAL_CLOSE":35,"EXIT":35,"CHAT":30,"CLARIFY":25,"IGNORE":30}
for intent, n in PER.items():
    tries = 0
    count = 0
    while count < n and tries < n*40:
        tries += 1
        said = said_text(random.choice(T[intent]))
        rate = random.choice([0.0, 0.25, 0.4, 0.6])
        heard = hear(said, rate)
        if not heard: continue
        key = (heard, intent)
        if key in seen: continue
        seen.add(key)
        rows.append([heard, said, ACTIONS[intent], intent, "synthetic"])
        count += 1

random.shuffle(rows)

# Rohan's originals, with labels normalised + the mislabel fixed
orig = [
 ["start the gesture control","start the gesture control","GESTURE_ON"],
 ["can you turn out the mouse can draw","can you turn on the mouse control","MOUSE_ON"],
 ["ruby can you turn off mouse control","Ruby can you turn off mouse control","MOUSE_OFF"],
 ["return on the mouse control","Ruby return the mouse control","MOUSE_ON"],
 ["who we turn on the mouse controls","Ruby turn on the mouse control","MOUSE_ON"],
 ["we can you turn on the mouse control","Ruby can you turn on the mouse control","MOUSE_ON"],
 ["oh we can you turn on that drive","Ruby can you turn on the drag","DRAG_ON"],
 ["ruby can you turn on the drag","Ruby can you turn on the drag","DRAG_ON"],
 ["ruby kill the gesture control","Ruby kill the gesture control","GESTURE_OFF"],
 ["who the open the labs","Ruby open the labs","MEDICAL_OPEN"],
 ["ruby open the labs","Ruby open the labs","MEDICAL_OPEN"],
 ["the media","medical layer","MEDICAL_OPEN"],
 ["we i want you to start the medical near","Ruby i want you to start the Medical layer","MEDICAL_OPEN"],
 ["medical later","Medical Layer","MEDICAL_OPEN"],  # was mislabelled as drag
 ["ruby s dog the","Ruby turn the Drag on","DRAG_ON"],
 ["goodbye to be","Goodbye Ruby","EXIT"],
 ["ruby can you start the gesture control","Ruby can you start the gesture control","GESTURE_ON"],
 ["they can you turn off the mouse control","Ruby can you turn off mouse control","MOUSE_OFF"],
 ["where we turn off the last control","Ruby can you turn off mouse control","MOUSE_OFF"],
 ["huh ruby can you turn off the mouse control","Ruby can you turn off mouse control","MOUSE_OFF"],
]
orig_rows = [[h,s,ACTIONS[i],i,"original (cleaned)"] for h,s,i in orig]

header = ["What Vosk heard","What I said","The action model has to carry out","Intent ID","Source"]
allrows = orig_rows + rows
json.dump([header]+allrows, open("rows.json","w"))
with open("ruby_training_data.csv","w",newline="") as f:
    csv.writer(f).writerows([header]+allrows)
# Qwen fine-tune format (chat JSONL)
with open("ruby_training_data.jsonl","w") as f:
    for h,s,a,i,_ in allrows:
        f.write(json.dumps({"messages":[
            {"role":"system","content":"You are Ruby's intent parser. Input is noisy Vosk speech-to-text. Reply with JSON only."},
            {"role":"user","content":h},
            {"role":"assistant","content":json.dumps({"intent":i,"interpreted":s})}]})+"\n")
from collections import Counter
print(len(allrows), Counter(r[3] for r in allrows))
for r in rows[:25]: print(r[3].ljust(14), "|", r[0], "|", r[1])
