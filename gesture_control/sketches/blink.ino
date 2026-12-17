// Blinks the small light on the board, which is on pin 13. A new board comes with this one.

const int LIGHT = 13;

void setup() {
  pinMode(LIGHT, OUTPUT);
}

void loop() {
  digitalWrite(LIGHT, HIGH);
  delay(1000);
  digitalWrite(LIGHT, LOW);
  delay(1000);
}
