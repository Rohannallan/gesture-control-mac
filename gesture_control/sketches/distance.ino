// Writes how far away something is, in centimetres. Distance sensor: trig on pin 7, echo on pin 8.
// It sends a click too high to hear. Sound goes there and back at 58 millionths of a second for each centimetre.

const int TRIG = 7;
const int ECHO = 8;

void setup() {
  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);
  Serial.begin(9600);
}

long centimetres() {
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  return pulseIn(ECHO, HIGH, 30000) / 58;
}

void loop() {
  Serial.println(centimetres());
  delay(100);
}
