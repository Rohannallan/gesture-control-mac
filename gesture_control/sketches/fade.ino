// Fades an LED on pin 9 up and down. The pin is only ever on or off, 490 times a second:
// how long it is on each time is what the eye sees as brightness. Engineers say PWM.

const int LIGHT = 9;

void setup() {
  pinMode(LIGHT, OUTPUT);
}

void loop() {
  for (int level = 0; level <= 255; level += 5) {
    analogWrite(LIGHT, level);
    delay(20);
  }
  for (int level = 255; level >= 0; level -= 5) {
    analogWrite(LIGHT, level);
    delay(20);
  }
}
