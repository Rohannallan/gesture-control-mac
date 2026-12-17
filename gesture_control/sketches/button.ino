// A button from pin 2 to ground lights an LED on pin 9.
// The pin's own pull-up holds it high, so a pressed button reads LOW.

const int BUTTON = 2;
const int LIGHT = 9;

void setup() {
  pinMode(BUTTON, INPUT_PULLUP);
  pinMode(LIGHT, OUTPUT);
}

void loop() {
  digitalWrite(LIGHT, digitalRead(BUTTON) == LOW ? HIGH : LOW);
}
