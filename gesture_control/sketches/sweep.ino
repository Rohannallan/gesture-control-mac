// Turns a servo on pin 9 from one side to the other and back. Its red lead goes to 5 volts, its brown one to ground.
// A servo is told where to go by how long a pulse is, 50 times a second: the library makes the pulses.

#include <Servo.h>

Servo servo;

void setup() {
  servo.attach(9);
}

void loop() {
  servo.write(0);
  delay(1000);
  servo.write(180);
  delay(1000);
}
