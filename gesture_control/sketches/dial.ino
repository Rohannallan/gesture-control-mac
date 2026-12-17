// A dial sets how bright an LED on pin 9 is. The dial's outer legs go to 5V and ground, its middle to A0.
// What it reads, 0 to 1023, is written to the serial monitor.

const int DIAL = A0;
const int LIGHT = 9;

void setup() {
  pinMode(LIGHT, OUTPUT);
  Serial.begin(9600);
}

void loop() {
  int reading = analogRead(DIAL);
  analogWrite(LIGHT, reading / 4);
  Serial.println(reading);
  delay(100);
}
