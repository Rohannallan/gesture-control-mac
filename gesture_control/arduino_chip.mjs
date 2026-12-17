// Runs programs on simulated ATmega328P chips, the one on an Arduino Nano, for arduino.py. The chip itself is avr8js.
//
// One JSON line in. {name, hex}: a chip with that program, just reset. {name, cycles, volts, supply, sonars}: so many
// clock cycles on, with these volts at its pins. That one is answered with a line: for each pin how it is now, for what
// share of the time it was high and how long its last pulse was, and what the program wrote to its serial port.
// Distance sensors are played here, because they answer a chip in millionths of a second.

import { createInterface } from "node:readline";
import avr8js from "../third_party/avr8js/index.js";

const {
  AVRADC, AVREEPROM, AVRIOPort, AVRSPI, AVRTWI, AVRTimer, AVRUSART, CPU, EEPROMMemoryBackend, PinState, adcConfig,
  avrInstruction, portBConfig, portCConfig, portDConfig, spiConfig, timer0Config, timer1Config, timer2Config, twiConfig,
  usart0Config,
} = avr8js;
const HZ = 16e6;
const LOW_SHARE = 0.3, HIGH_SHARE = 0.6; // of the supply: between these an input stays as it was
const US = HZ / 1e6;
const ECHO_AFTER = 460 * US, ECHO_EACH_CM = 58.3 * US, ECHO_OF_NOTHING = 38000 * US, TRIGGER_LEAST = 9 * US;
const STATES = { [PinState.Low]: "low", [PinState.High]: "high", [PinState.Input]: "in", [PinState.InputPullUp]: "pull" };
const PINS = [["d", 8], ["b", 6], ["c", 6]].flatMap(([port, n]) => [...Array(n).keys()].map((bit) => [port, bit]));
// d0 to d13, then a0 to a5

function flash(hex) {
  const words = new Uint16Array(0x4000), bytes = new Uint8Array(words.buffer);
  for (const line of hex.split("\n")) {
    if (line.slice(7, 9) !== "00") continue;
    const at = parseInt(line.slice(3, 7), 16), many = parseInt(line.slice(1, 3), 16);
    for (let i = 0; i < many; i++) bytes[at + i] = parseInt(line.slice(9 + 2 * i, 11 + 2 * i), 16);
  }
  return words;
}

class Chip {
  constructor(hex) {
    const cpu = (this.cpu = new CPU(flash(hex)));
    const ports = { b: new AVRIOPort(cpu, portBConfig), c: new AVRIOPort(cpu, portCConfig), d: new AVRIOPort(cpu, portDConfig) };
    for (const config of [timer0Config, timer1Config, timer2Config]) new AVRTimer(cpu, config);
    this.adc = new AVRADC(cpu, adcConfig);
    new AVREEPROM(cpu, new EEPROMMemoryBackend(1024));
    new AVRSPI(cpu, spiConfig, HZ);
    new AVRTWI(cpu, twiConfig, HZ);
    this.serial = "";
    new AVRUSART(cpu, usart0Config, HZ).onByteTransmit = (byte) => (this.serial += String.fromCharCode(byte));
    this.until = 0; // in cycles: when the last run was to end
    this.pins = PINS.map(([port, bit]) => ({ port: ports[port], bit, state: "in", since: 0, high: 0, pulse: null, rose: 0 }));
    this.sonars = [];
    for (const port of Object.values(ports)) port.addListener(() => this.look());
  }

  look() {
    for (const pin of this.pins) {
      const state = STATES[pin.port.pinState(pin.bit)];
      if (state === pin.state) continue;
      const now = this.cpu.cycles;
      if (state === "high") pin.rose = now;
      else if (pin.state === "high") {
        pin.pulse = (now - pin.rose) / US;
        if (now - pin.rose >= TRIGGER_LEAST) this.ping(this.pins.indexOf(pin));
      }
      this.turn(pin, state, now);
    }
  }

  ping(pin) {
    for (const [trigger, echo, cm] of this.sonars) {
      if (trigger !== pin) continue;
      const { port, bit } = this.pins[echo], long = cm === null ? ECHO_OF_NOTHING : cm * ECHO_EACH_CM;
      this.cpu.addClockEvent(() => {
        port.setPin(bit, true);
        this.cpu.addClockEvent(() => port.setPin(bit, false), long);
      }, ECHO_AFTER);
    }
  }

  turn(pin, state, now) {
    if (pin.state === "high") pin.high += now - pin.since;
    pin.state = state;
    pin.since = now;
  }

  run({ cycles, volts, supply, sonars }) {
    const cpu = this.cpu, began = cpu.cycles, echoes = sonars.map(([, echo]) => echo);
    this.sonars = sonars;
    this.pins.forEach((pin, i) => {
      const share = volts[i] / supply;
      if (!echoes.includes(i) && (share < LOW_SHARE || share > HIGH_SHARE)) pin.port.setPin(pin.bit, share > HIGH_SHARE);
      pin.high = 0;
      pin.pulse = null;
    });
    this.adc.avcc = supply;
    for (let i = 0; i < 8; i++) this.adc.channelValues[i] = volts[14 + i];
    this.until += cycles;
    while (cpu.cycles < this.until) {
      avrInstruction(cpu);
      cpu.tick();
    }
    const pins = this.pins.map((pin) => {
      this.turn(pin, pin.state, cpu.cycles);
      return [pin.state, cpu.cycles > began ? pin.high / (cpu.cycles - began) : pin.state === "high" ? 1 : 0,
        pin.pulse];
    });
    const serial = this.serial;
    this.serial = "";
    return { pins, serial };
  }
}

const chips = {};
for await (const line of createInterface({ input: process.stdin })) {
  const asked = JSON.parse(line);
  if (asked.hex !== undefined) chips[asked.name] = new Chip(asked.hex);
  else process.stdout.write(JSON.stringify(chips[asked.name].run(asked)) + "\n");
}
