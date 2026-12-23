// Una placa emulada al servicio de Agent3D: una orden JSON por línea en la entrada, una respuesta por línea en la salida.
//   load  {program}                        programa en base64; arranca la placa desde cero
//   run   {until, watch, i2c, serial}      corre hasta ese instante (µs) y cuenta lo que pasó
//   reset                                  botón de reinicio
// Se cierra cuando se cierra la entrada: si Agent3D desaparece, esto también.
import readline from "node:readline";

for (const name of ["fetch", "WebSocket", "EventSource"]) delete globalThis[name];
const answer = (data) => process.stdout.write(JSON.stringify(data) + "\n");
console.log = console.error;

const MAX_EVENTS = 5000; // por tramo: un programa que mueva pines sin parar no puede llenar la memoria
let watch = new Set();
let out;
let lastPins = "";
const fresh = () => (out = { edges: [], i2c: [], serial: "", lost: false });
const note = (list, item) => (list.length < MAX_EVENTS ? list.push(item) : (out.lost = true));
fresh();

const i2c = new Map();
/** Un PCF8574 siempre contesta y, al leerlo, devuelve lo último que se le escribió. Qué significa lo decide Agent3D. */
const expander = (address) => {
  let last = 0xff;
  return { write: (byte) => (note(out.i2c, [address, board.now(), (last = byte)]), true), read: () => last };
};

const { AvrBoard } = await import("./avr.mjs");
const board = new AvrBoard({
  i2c,
  onPin: (pin, level, at) => watch.has(pin) && note(out.edges, [pin, level, at]),
  onSerial: (chunk) => (out.serial += chunk),
});

const orders = {
  load: ({ program }) => (board.load(Buffer.from(program, "base64")), {}),
  reset: () => (board.reset(), fresh(), (lastPins = ""), {}),
  run: (order) => {
    if (order.watch) watch = new Set(order.watch);
    if (order.i2c) {
      for (const old of [...i2c.keys()]) if (!order.i2c.includes(old)) i2c.delete(old);
      for (const address of order.i2c) if (!i2c.has(address)) i2c.set(address, expander(address));
    }
    if (order.serial) board.sendSerial(order.serial);
    board.runUntil(order.until);
    const pins = board.pins();
    const text = JSON.stringify(pins);
    const reply = { t: board.now(), ...out };
    if (text !== lastPins) reply.pins = pins;
    lastPins = text;
    fresh();
    return reply;
  },
};

answer({ ready: true });
for await (const line of readline.createInterface({ input: process.stdin })) {
  try {
    const order = JSON.parse(line);
    answer(orders[order.op](order));
  } catch (error) {
    answer({ error: String(error?.message ?? error) });
  }
}
