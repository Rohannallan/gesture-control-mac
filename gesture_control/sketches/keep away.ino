// A robot that keeps 25 centimetres from what is in front of it: move that nearer and it backs off, away and it comes.
// Motor driver, left wheel: enable 1 on 5, in 1 on 4, in 2 on 3. Right wheel: enable 2 on 6, in 3 on 12, in 4 on 11.
// Distance sensor: trig on pin 7, echo on pin 8.

const int WANTED = 25;  // centimetres
const int STRENGTH = 14;  // of the push for each centimetre that it is off

void wheel(int power, int enable, int ahead, int back) {
  digitalWrite(ahead, power > 0);
  digitalWrite(back, power < 0);
  analogWrite(enable, abs(power));
}

int centimetres() {
  digitalWrite(7, HIGH);
  delayMicroseconds(10);
  digitalWrite(7, LOW);
  return pulseIn(8, HIGH, 25000) / 58;
}

void setup() {
  const int outputs[] = {3, 4, 5, 6, 7, 11, 12};
  for (int pin : outputs) pinMode(pin, OUTPUT);
}

void loop() {
  int seen = centimetres();
  int power = 0;
  if (seen > 0 && seen < 80 && abs(seen - WANTED) > 1) {
    power = constrain((seen - WANTED) * STRENGTH, -170, 170);
    power += power > 0 ? 85 : -85;  // less than this does not turn the wheels
  }
  wheel(power, 5, 4, 3);
  wheel(power, 6, 12, 11);
  delay(30);
}
