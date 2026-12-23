// ESP32 sobre esp-emu, el emulador de Espressif en WebAssembly. Se habla con él por su bus de cosimulación:
// tramas [largo del tema u16][tema][mensaje protobuf], según proto/esp_cosim.proto de su repositorio.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const HEARTBEAT_US = 1000;
const NAME = "agent3d";
const text = new TextDecoder();

/** Carga el emulador una vez por proceso. `folder` es la carpeta que prepara `firmware/tools.py`. */
export async function loadEspEmu(folder) {
  const at = (file) => path.join(folder, file);
  const emulator = await import(pathToFileURL(at("esp_emu.mjs")));
  const { default: proto } = await import(pathToFileURL(at("esp_cosim_pb.mjs")));
  emulator.initSync({ module: fs.readFileSync(at("esp_emu_bg.wasm")) });
  return { WasmEmulator: emulator.WasmEmulator, Message: proto.esp_cosim.v1.EmulatorMessage };
}

const mask = (pins) => {
  const bits = pins.reduce((a, p) => a | (1n << BigInt(gpio(p))), 0n);
  return { low: Number(BigInt.asIntN(32, bits)), high: Number(BigInt.asIntN(32, bits >> 32n)), unsigned: true };
};
const gpio = (pin) => Number(pin.replace("GPIO", ""));

/** Misma interfaz que AvrBoard. `wiring` dice qué pines se miran o se mueven: el emulador lo pide al empezar. */
export class EspBoard {
  constructor(lib, chip, { watch = [], drive = [], analog = [], sda, scl }, { onPin = () => {}, onSerial = () => {}, i2c = new Map() } = {}) {
    Object.assign(this, { lib, chip, onPin, onSerial, i2c });
    this.watch = new Set(watch.map(gpio));
    this.claims = [
      { gpio: { watchPins: mask(watch), drivePins: mask(drive) } },
      ...analog.map((pin) => ({ analog: { pin: gpio(pin) } })),
      ...[...i2c.keys()].map((addr) => ({ i2c: { addr, sdaPin: gpio(sda), sclPin: gpio(scl) } })),
    ];
  }

  load(image) {
    this.emu?.free();
    const emu = (this.emu = new this.lib.WasmEmulator(this.chip));
    emu.load_default_rom();
    emu.load_firmware(image);
    emu.cosim_attach(HEARTBEAT_US);
    this.before = 0; // Lo emulado antes del último reinicio: el reloj del chip vuelve a cero y el nuestro no.
    this.#send({ register: { protoVersion: 1, name: NAME, claims: this.claims } });
    this.#pump();
    if (!this.ready) throw new Error("El emulador no aceptó las conexiones.");
  }

  reset() {
    this.before = this.now();
    this.emu.restart();
    this.#pump();
  }

  now() {
    return this.before + this.emu.emulated_us();
  }

  runUntil(us) {
    const { emu } = this;
    let stuck = 0;
    for (let left = us - this.now(); left > 0; left = us - this.now()) {
      const out = emu.run_until(Math.max(1, Math.ceil(left * emu.cycles_per_us())));
      if (out) this.onSerial(out, this.now());
      const answered = this.#pump();
      if (emu.faulted()) throw new Error(emu.fault_report());
      if (emu.needs_restart()) this.reset();
      // Se para antes de tiempo cuando espera a un aparato del bus. Si nadie avanza ni contesta, es un fallo nuestro.
      stuck = us - this.now() < left || answered ? 0 : stuck + 1;
      if (stuck > 100) throw new Error(`El emulador no avanza: ${emu.cosim_awaited() ?? "sin motivo"}`);
    }
  }

  setPin(pin, level) {
    this.#send({ gpioDrive: { pin: gpio(pin), level: Boolean(level) } });
    this.#pump();
  }

  setAnalog(pin, millivolts) {
    this.#send({ analogDrive: { pin: gpio(pin), millivolts } });
    this.#pump();
  }

  close() {
    this.emu?.free();
    this.emu = null;
  }

  #send(message) {
    const { Message } = this.lib;
    this.emu.cosim_push_inbound(NAME, Message.encode(message).finish());
  }

  /** Entrega lo pendiente en los dos sentidos. Dice si se contestó algo. */
  #pump() {
    let answered = false;
    for (;;) {
      this.emu.cosim_service();
      let replies = 0;
      for (let frame; (frame = this.emu.cosim_take_outbound())?.length; ) {
        const start = 2 + (frame[0] | (frame[1] << 8));
        const topic = text.decode(frame.subarray(2, start));
        if (topic === "SIM/CLOCK") continue;
        replies += this.#receive(this.lib.Message.decode(frame.subarray(start)));
      }
      if (!replies) return answered;
      answered = true;
    }
  }

  #receive(message) {
    const { gpioLevel, registerAck, busRequest } = message;
    if (registerAck) {
      if (!registerAck.accepted) throw new Error(`El emulador rechazó las conexiones: ${registerAck.rejectReason}`);
      this.ready = true;
    } else if (gpioLevel && this.watch.has(gpioLevel.pin)) {
      this.onPin(`GPIO${gpioLevel.pin}`, Number(gpioLevel.level), this.before + Number(message.simTimeNs) / 1000);
    } else if (busRequest?.i2c) {
      const { addr, write, readLen } = busRequest.i2c;
      const device = this.i2c.get(addr);
      let ack = Boolean(device);
      for (const byte of write) ack &&= device.write(byte);
      const data = ack ? Uint8Array.from({ length: readLen }, () => device.read()) : new Uint8Array();
      device?.stop?.();
      this.#send({ busReply: { correlationId: busRequest.correlationId, ack, data, op: 1 } });
      return 1;
    }
    return 0;
  }
}
