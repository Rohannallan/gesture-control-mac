// Runs a motor one way, stops it, runs it the other way at half power, and stops it again.
// Motor driver: enable 1 on pin 5, in 1 on pin 4, in 2 on pin 3. The motor goes between out 1 and out 2.

const int POWER = 5;
const int ONE_WAY = 4;
const int OTHER_WAY = 3;

void setup() {
  pinMode(POWER, OUTPUT);
  pinMode(ONE_WAY, OUTPUT);
  pinMode(OTHER_WAY, OUTPUT);
}

void turn(int power) {
  digitalWrite(ONE_WAY, power > 0);
  digitalWrite(OTHER_WAY, power < 0);
  analogWrite(POWER, abs(power));
}

void loop() {
  turn(255);
  delay(1500);
  turn(0);
  delay(700);
  turn(-128);
  delay(1500);
  turn(0);
  delay(700);
}
