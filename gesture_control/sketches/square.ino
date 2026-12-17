// A robot that drives in a square by time alone. It has no way to see that it is off, so each corner adds to the error.
// Motor driver, left wheel: enable 1 on 5, in 1 on 4, in 2 on 3. Right wheel: enable 2 on 6, in 3 on 12, in 4 on 11.

void wheel(int power, int enable, int ahead, int back) {
  digitalWrite(ahead, power > 0);
  digitalWrite(back, power < 0);
  analogWrite(enable, abs(power));
}

void drive(int left, int right, int milliseconds) {
  wheel(left, 5, 4, 3);
  wheel(right, 6, 12, 11);
  delay(milliseconds);
}

void setup() {
  const int outputs[] = {3, 4, 5, 6, 11, 12};
  for (int pin : outputs) pinMode(pin, OUTPUT);
}

void loop() {
  drive(220, 220, 1800);
  drive(0, 0, 250);
  drive(200, -200, 700);
  drive(0, 0, 250);
}
