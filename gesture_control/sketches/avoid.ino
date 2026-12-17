// A robot that drives about and turns away from what is in front of it.
// Motor driver, left wheel: enable 1 on 5, in 1 on 4, in 2 on 3. Right wheel: enable 2 on 6, in 3 on 12, in 4 on 11.
// Distance sensor: trig on pin 7, echo on pin 8.

const int NEAR = 22;  // centimetres

void wheel(int power, int enable, int ahead, int back) {
  digitalWrite(ahead, power > 0);
  digitalWrite(back, power < 0);
  analogWrite(enable, abs(power));
}

void drive(int left, int right) {
  wheel(left, 5, 4, 3);
  wheel(right, 6, 12, 11);
}

int centimetres() {
  digitalWrite(7, HIGH);
  delayMicroseconds(10);
  digitalWrite(7, LOW);
  long echo = pulseIn(8, HIGH, 25000);
  return echo == 0 ? 400 : echo / 58;
}

void setup() {
  const int outputs[] = {3, 4, 5, 6, 7, 11, 12};
  for (int pin : outputs) pinMode(pin, OUTPUT);
  randomSeed(analogRead(A0));
}

void loop() {
  if (centimetres() > NEAR) {
    drive(230, 230);
  } else {
    drive(-200, -200);
    delay(450);
    bool right = random(2);
    drive(right ? 200 : -200, right ? -200 : 200);
    delay(random(350, 900));
  }
  delay(30);
}
