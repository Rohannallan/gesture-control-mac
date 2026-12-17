// Lifts a barrier when something comes near, and lowers it when it has gone.
// Distance sensor: trig on pin 7, echo on pin 8. Servo: signal on pin 9.

#include <Servo.h>

const int TRIG = 7;
const int ECHO = 8;
const int NEAR = 20;
const int GONE = 30;

Servo barrier;

void setup() {
  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);
  barrier.attach(9);
  barrier.write(0);
}

long centimetres() {
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  return pulseIn(ECHO, HIGH, 30000) / 58;
}

void loop() {
  long away = centimetres();
  if (away > 0 && away < NEAR) {
    barrier.write(90);
  } else if (away == 0 || away > GONE) {
    barrier.write(0);
  }
  delay(60);
}
