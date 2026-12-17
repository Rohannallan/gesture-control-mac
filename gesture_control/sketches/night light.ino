// Lights an LED on pin 9 when it gets dark. The light sensor goes from 5V to A0,
// and a 10k resistor from A0 to ground. Two limits, not one, keep it from flickering at dusk.

const int SENSOR = A0;
const int LIGHT = 9;
const int DARK = 300;
const int BRIGHT = 400;

void setup() {
  pinMode(LIGHT, OUTPUT);
  Serial.begin(9600);
}

void loop() {
  int reading = analogRead(SENSOR);
  if (reading < DARK) {
    digitalWrite(LIGHT, HIGH);
  } else if (reading > BRIGHT) {
    digitalWrite(LIGHT, LOW);
  }
  Serial.println(reading);
  delay(100);
}
